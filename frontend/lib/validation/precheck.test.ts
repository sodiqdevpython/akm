import { describe, expect, it } from 'vitest';
import { seedSamples, seedScoringSettings, seedTemplates } from '@/lib/seed';
import type { ReportTemplate } from '@/types';
import { validate } from './engine';
import { issuesByRule, newIssues, precheckErrors, templatePrecheck } from './precheck';

const templates = seedTemplates();
const settings = seedScoringSettings();
const samples = seedSamples(templates);

function base(): ReportTemplate {
  return {
    id: 'tpl-x',
    familyId: 'fam-x',
    code: 'X1',
    title: 'Sinov shakli',
    kind: 'matrix',
    periodicity: 'quarter',
    version: 1,
    status: 'draft',
    columns: [
      { key: 'a', label: 'A' },
      { key: 'b', label: 'B' },
    ],
    rows: [
      { code: '1', label: 'Jami', childrenRelation: 'sum', children: [{ code: '1.1', label: 'Birinchi' }, { code: '1.2', label: 'Ikkinchi' }] },
      { code: '2', label: 'Boshqa' },
    ],
    rules: [],
    scoring: { maxScore: 100, weight: 10 },
    appliesTo: ['region'],
    createdAt: '2026-01-01T00:00:00+05:00',
    updatedAt: '2026-01-01T00:00:00+05:00',
  };
}

describe("e'lon oldi tekshiruvi (Y15)", () => {
  it("seed'dagi e'lon qilingan shakllarda xato yo'q", () => {
    for (const t of templates.filter((x) => x.status === 'published')) {
      const s = samples.find((x) => x.code === t.code && x.period === '2026-H1');
      const errors = precheckErrors(templatePrecheck(t, { templates, settings, values: s?.values, dynamicRows: s?.dynamicRows }));
      expect(errors, `${t.code}: ${errors.map((e) => e.message).join('; ')}`).toEqual([]);
    }
  });

  it("to'g'ri shablon — muammo yo'q", () => {
    expect(templatePrecheck(base(), { settings })).toEqual([]);
  });

  it("bo'sh «kimlar to'ldiradi» — xato, «Umumiy» bo'limiga havola", () => {
    const issues = templatePrecheck({ ...base(), appliesTo: [] });
    expect(issues).toHaveLength(1);
    expect(issues[0]).toMatchObject({ level: 'error', target: { tab: 'scoring' } });
  });

  it('takroriy qator kodi, bo\'sh nom, takroriy ustun kaliti', () => {
    const t = base();
    t.rows = [...t.rows, { code: '2', label: '' }];
    t.columns = [...t.columns, { key: 'a', label: 'A2' }];
    const msgs = templatePrecheck(t).map((i) => i.message);
    expect(msgs).toContain('Qator kodi takrorlangan: «2»');
    expect(msgs).toContain("Qator 2 nomi bo'sh");
    expect(msgs).toContain('Ustun kaliti takrorlangan: «a»');
  });

  it('formulalar: tahlil qilinmaydigan ustun formulasi va yo\'q qatorga havola', () => {
    const t = base();
    t.columns = [...t.columns, { key: 'c', label: 'C', computed: 'a + (b' }, { key: 'd', label: 'D', computed: 'a + zz' }];
    t.rows = [...t.rows, { code: '3', label: 'Formula', computed: '1 + 9' }];
    const issues = precheckErrors(templatePrecheck(t));
    expect(issues.find((i) => i.key === 'col-f:c')?.message).toMatch(/formulasi xato/);
    expect(issues.find((i) => i.key === 'col-f:d')?.message).toMatch(/zz/);
    expect(issues.find((i) => i.key === 'row-f:3')).toMatchObject({ target: { tab: 'structure', kind: 'row', id: '3' } });
  });

  it("qoidalar: yo'q qator/ustunga havola, boshqa shablon, yoqilmagan qoida — ogohlantirish", () => {
    const t = base();
    t.rules = [
      { id: 'X1-R01', type: 'row_equals', left: '1', right: '9', columns: '*', severity: 'error', message: 'm' },
      { id: 'X1-R02', type: 'col_compare', left: 'a', right: 'b * 2 + q', rows: '*', op: '<=', severity: 'error', message: 'm' },
      { id: 'X1-R03', type: 'cross_table', left: 'X1:1/a', right: 'J1:999/kitob.nomda', op: '==', severity: 'error', message: 'm' },
      { id: 'X1-R04', type: 'cross_table', left: 'X1:1/a', right: 'NOPE:1/a', op: '==', severity: 'error', message: 'm' },
      { id: 'X1-R05', type: 'row_equals', left: '1', right: '8', columns: '*', severity: 'error', message: 'm', enabled: false },
      { id: 'X1-R06', type: 'row_equals', left: '1', right: '2', columns: ['a', 'nope'], severity: 'error', message: '' },
    ];
    const issues = templatePrecheck(t, { templates });
    const by = issuesByRule(issues);
    expect(by.get('X1-R01')?.[0].message).toMatch(/9-qator mavjud emas/);
    expect(by.get('X1-R02')?.[0].message).toMatch(/q/);
    expect(by.get('X1-R03')?.[0].message).toMatch(/J1:999-qator/);
    expect(by.get('X1-R04')?.[0].message).toMatch(/NOPE/);
    expect(by.get('X1-R05')?.every((i) => i.level === 'warning')).toBe(true);
    expect(by.get('X1-R06')?.map((i) => i.level).sort()).toEqual(['error', 'warning']);
    expect(issues.find((i) => i.ruleId === 'X1-R01')?.target).toEqual({ tab: 'rules', ruleId: 'X1-R01' });
  });

  it("qator o'chirilsa unga bog'langan qoida yangi muammo sifatida aniqlanadi", () => {
    const t = base();
    t.rules = [{ id: 'X1-R01', type: 'row_equals', left: '2', right: '1', columns: '*', severity: 'error', message: 'm' }];
    const before = templatePrecheck(t);
    const after = templatePrecheck({ ...t, rows: t.rows.filter((r) => r.code !== '2') });
    const added = newIssues(before, after);
    expect(added.map((i) => i.ruleId)).toEqual(['X1-R01']);
  });
});

describe('dvigatel qoida xatolarini yashirmaydi', () => {
  it("bajarilmagan qoida ruleErrors'da qaytadi va tekshiruvda xato bo'ladi", () => {
    const t = base();
    // tahlil qilinmaydigan ifoda — baholovchi istisno otadi
    t.rules = [{ id: 'X1-R01', type: 'col_compare', left: 'a', right: 'b +', rows: '*', op: '<=', severity: 'error', message: 'm' }];
    const values = { '1.1': { a: 1, b: 2 }, '2': { a: 1, b: 2 } };
    const { ruleErrors } = validate({ current: { template: t, values }, settings });
    expect(ruleErrors.map((e) => e.ruleId)).toEqual(['X1-R01']);
    const issues = templatePrecheck(t, { settings, values });
    expect(issues.some((i) => i.key === 'rule:X1-R01:run' && i.level === 'error')).toBe(true);
  });
});
