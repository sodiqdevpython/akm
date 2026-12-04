import { beforeEach, describe, expect, it, vi } from 'vitest';

// Node'ning o'rnatilgan localStorage'i (--localstorage-file'siz) ishlamaydi — do'kon uchun xotiradagi nusxa
vi.hoisted(() => {
  const mem = new Map<string, string>();
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (k: string) => mem.get(k) ?? null,
      setItem: (k: string, v: string) => void mem.set(k, v),
      removeItem: (k: string) => void mem.delete(k),
      clear: () => mem.clear(),
      key: (i: number) => [...mem.keys()][i] ?? null,
      get length() {
        return mem.size;
      },
    },
  });
});
import type { ReportTemplate } from '@/types';
import { familyDraft, newVersionState, suggestTemplateCode, templateCodeProblem, templatesApi } from './api';
import { buildWorld } from './mock/world';
import { useDb } from './store';
import { DEFAULT_TEMPLATE_WEIGHT, nonNegative, settingsProblems, templateWeight } from './scoringConfig';

beforeEach(() => {
  const w = buildWorld();
  useDb.setState({
    now: w.now,
    regions: w.regions,
    users: w.users,
    notifications: w.notifications,
    moderation: w.moderation,
    templates: Object.fromEntries(w.templates.map((t) => [t.id, t])),
    campaigns: Object.fromEntries(w.campaigns.map((c) => [c.id, c])),
    submissions: Object.fromEntries(w.submissions.map((s) => [s.id, s])),
    orgs: Object.fromEntries(w.orgs.map((o) => [o.id, o])),
    genOrgs: w.genOrgs,
    settings: w.settings,
    hydrated: true,
  });
});

const all = () => Object.values(useDb.getState().templates);
const byCode = (code: string, status: ReportTemplate['status'] = 'published') => all().find((t) => t.code === code && t.status === status)!;
const tpl = (id: string) => useDb.getState().templates[id];

describe('shablon kodi yagona (Y12)', () => {
  it("band kod bilan yaratib/nusxa olib bo'lmaydi", () => {
    expect(templateCodeProblem('J1')).toMatch(/band/);
    expect(() => templatesApi.create({ code: 'J1', title: 'x' })).toThrow(/band/);
    expect(() => templatesApi.duplicate(byCode('J1').id, 'J2', 'x')).toThrow(/band/);
    expect(templateCodeProblem('1A')).toMatch(/harfi bilan/);
    expect(templateCodeProblem('J77')).toBeNull();
  });

  it("nusxa yangi kod oladi va o'z havolalari / qoida kalitlari yangi kodga ko'chadi", () => {
    const src = byCode('J1');
    const code = suggestTemplateCode('J1');
    expect(code).toBe('J1X');
    const t = tpl(templatesApi.duplicate(src.id, code, 'Nusxa'));
    expect(t.code).toBe('J1X');
    expect(t.familyId).not.toBe(src.familyId);
    expect(t.version).toBe(1);
    expect(t.status).toBe('draft');
    const text = JSON.stringify({ rules: t.rules, ov: t.autoRuleOverrides ?? {} });
    expect(text).not.toMatch(/(^|[^A-Za-z0-9_])J1[:-]/);
    // boshqa shablonlarga (J9:…) havolalar saqlanadi
    const foreign = src.rules.flatMap((r) => [r.left, r.right]).filter((v) => v && /^(?!J1:)[A-Z]+\d*:/.test(v));
    for (const f of foreign) expect(text).toContain(f!);
    // endi J1X ham band
    expect(templateCodeProblem('J1X')).toMatch(/band/);
  });

  it("e'lon qilingan oilada kodni o'zgartirib bo'lmaydi; qoralama oilasida — faqat bo'sh kodga", () => {
    const id = templatesApi.newVersion(byCode('J1').id);
    expect(() => templatesApi.save({ ...tpl(id), code: 'J1Z' })).toThrow(/o'zgarmaydi/);
    const fresh = templatesApi.create({ code: 'Q1', title: 'Yangi' });
    expect(() => templatesApi.save({ ...tpl(fresh), code: 'J2' })).toThrow(/band/);
    templatesApi.save({ ...tpl(fresh), code: 'Q2' });
    expect(tpl(fresh).code).toBe('Q2');
  });

  it('arxivlangan oilaning kodi qayta ishlatilishi mumkin', () => {
    const j10 = byCode('J10');
    templatesApi.archive(j10.id);
    expect(templateCodeProblem('J10')).toBeNull();
  });
});

describe('versiyalash (O16)', () => {
  it('oilada qoralama bor bo\'lsa — yangi versiya o\'rniga o\'sha qoralama ochiladi', () => {
    const j1 = byCode('J1');
    const a = templatesApi.newVersion(j1.id);
    const b = templatesApi.newVersion(j1.id);
    expect(b).toBe(a);
    expect(all().filter((t) => t.familyId === j1.familyId && t.status === 'draft')).toHaveLength(1);
    expect(newVersionState(j1)).toEqual({ kind: 'open-draft', draftId: a });
    expect(familyDraft(j1.familyId)?.id).toBe(a);
  });

  it("eski arxiv versiyadan yangi versiya yaratilmaydi; eski qoralama e'lon qilinmaydi", async () => {
    const v1 = byCode('J2');
    const v2id = templatesApi.newVersion(v1.id);
    await templatesApi.publish(v2id);
    expect(tpl(v1.id).status).toBe('archived');
    expect(tpl(v2id).status).toBe('published');
    expect(newVersionState(tpl(v1.id)).kind).toBe('disabled');
    expect(() => templatesApi.newVersion(v1.id)).toThrow(/so'nggi/);

    // sun'iy holat: oilada v2 e'lon qilingan, v1 raqamli qoralama — e'lon qilinmasin, v2 arxivlanmasin
    const stale: ReportTemplate = { ...structuredClone(tpl(v1.id)), id: 'tpl-stale', status: 'draft' };
    useDb.setState((s) => ({ templates: { ...s.templates, [stale.id]: stale } }));
    await expect(templatesApi.publish(stale.id)).rejects.toThrow(/eski/);
    expect(tpl(v2id).status).toBe('published');
  }, 10_000);
});

describe("buzuq shablon e'lon qilinmaydi (Y15)", () => {
  it("bo'sh «kimlar to'ldiradi» yoki yo'q qatorga havola — rad etiladi", async () => {
    const id = templatesApi.newVersion(byCode('J1').id);
    templatesApi.save({ ...tpl(id), appliesTo: [] });
    await expect(templatesApi.publish(id)).rejects.toThrow(/Kimlar to'ldiradi/);
    templatesApi.save({ ...tpl(id), appliesTo: ['region'], rules: [...tpl(id).rules, { id: 'J1-R99', type: 'row_equals', left: '1', right: '404', columns: '*', severity: 'error', message: 'x' }] });
    await expect(templatesApi.publish(id)).rejects.toThrow(/404/);
    expect(tpl(id).status).toBe('draft');
  }, 10_000);
});

describe('ball sozlamalari — yagona manba (O17)', () => {
  it('shakl vazni faqat global sozlamadan', () => {
    const s = useDb.getState().settings;
    expect(templateWeight(s, 'J1')).toBe(s.templateWeights.J1);
    expect(templateWeight(s, 'YANGI')).toBe(DEFAULT_TEMPLATE_WEIGHT);
  });

  it("saqlashdan oldingi tekshiruv: sifat indeksi yig'indisi 1, manfiy qiymat yo'q", () => {
    const s = structuredClone(useDb.getState().settings);
    expect(settingsProblems(s)).toEqual([]);
    expect(settingsProblems({ ...s, qualityIndex: { completeness: 0.5, consistency: 0.4, timeliness: 0.05 } })[0].field).toBe('quality');
    expect(settingsProblems({ ...s, qualityIndex: { completeness: 0.3334, consistency: 0.3333, timeliness: 0.3333 } })).toEqual([]);
    expect(settingsProblems({ ...s, templateWeights: { ...s.templateWeights, J1: -5 } })[0].field).toBe('weights');
    expect(settingsProblems({ ...s, perRuleCap: -1 })[0].field).toBe('limits');
    expect(nonNegative('-3')).toBe(0);
    expect(nonNegative('')).toBe(0);
    expect(nonNegative('2.5')).toBe(2.5);
  });
});
