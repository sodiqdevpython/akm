import { beforeAll, describe, expect, it, vi } from 'vitest';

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
import type { Campaign, Justification, ReportTemplate } from '@/types';
import { justificationState } from '@/lib/scoring';
import { campaignsApi, closePreview, isCleanForBulkAccept, reportsApi, reviewApi, type CampaignDraft } from './api';
import { queueNeighbor, reviewQueue } from './campaignStats';
import { evaluate, fillRatio } from './evaluation';
import { buildWorld, CURRENT_CAMPAIGN_ID, KOSONSOY_ID, SAMPLE_ORG_ID, type SubmissionRecord } from './mock/world';
import { buildIndexes, type SourceState } from './source';
import { campaignsByPeriod } from './stats';
import { getSource, useDb } from './store';

const J5 = `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J5`;
const J2 = `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J2`;

beforeAll(() => {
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

const sub = (id: string) => useDb.getState().submissions[id];
const patchSub = (id: string, patch: Partial<SubmissionRecord>) => useDb.setState((s) => ({ submissions: { ...s.submissions, [id]: { ...s.submissions[id], ...patch } } }));
const J9 = `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J9`;

describe('qaytarilgan hisobot tuzatish davomida "qaytarilgan" holatida qoladi (Y9)', () => {
  it('saqlash holatni o\'zgartirmaydi, qiymatlar saqlanadi', async () => {
    expect(sub(J5).status).toBe('returned');
    const before = sub(J5).history.length;
    const values = structuredClone(getSource().materialize(sub(J5)).values);
    values['1'] = { ...(values['1'] ?? {}), posts: 7 };
    await reportsApi.saveValues(J5, values);
    expect(sub(J5).status).toBe('returned');
    expect(sub(J5).values['1']?.posts).toBe(7);
    expect(sub(J5).history).toHaveLength(before);
    // ikkinchi saqlash ham
    await reportsApi.saveValues(J5, values);
    expect(sub(J5).status).toBe('returned');
  });
});

describe('asoslash izohi qiymatga bog\'lanadi (Y11)', () => {
  it("izoh muhr bilan saqlanadi; qiymat o'zgarsa eskiradi va qabul qilib bo'lmaydi", async () => {
    const ev = evaluate(getSource(), J5)!;
    const w = ev.findings.find((f) => f.severity === 'warning' && f.where.includes('/'))!;
    expect(w).toBeDefined();
    await reportsApi.justify(J5, w, "Rasmiy sahifa hali ishga tushmagan, havola keyin qo'shiladi");
    const j = sub(J5).justifications.find((x) => x.findingKey === w.key)!;
    expect(j.valueStamp).toBe(w.stamp);
    expect(justificationState(j, w)).toBe('pending');

    // qiymatni o'zgartiramiz — topilma qoladi, lekin izoh eskiradi
    const [row, col] = w.where.split('/');
    const values = structuredClone(sub(J5).values);
    values[row] = { ...(values[row] ?? {}), [col]: 'boshqa-notogri-havola' };
    await reportsApi.saveValues(J5, values);
    const after = evaluate(getSource(), J5)!.findings.find((f) => f.key === w.key);
    expect(after).toBeDefined();
    expect(justificationState(sub(J5).justifications.find((x) => x.findingKey === w.key), after!)).toBe('stale');

    // qayta yuborish: returned → submitted (oraliq "draft" hodisasisiz)
    await reportsApi.submit([J5]);
    expect(sub(J5).status).toBe('submitted');
    const last = sub(J5).history.at(-1)!;
    expect(last.from).toBe('returned');
    expect(last.to).toBe('submitted');

    // boshqaruvchi eskirgan izohni qabul qila olmaydi, rad etishi mumkin
    const jid = sub(J5).justifications.find((x) => x.findingKey === w.key)!.id;
    await expect(reviewApi.decideJustification(J5, jid, true)).rejects.toThrow(/eski qiymat/);
    await reviewApi.decideJustification(J5, jid, false, 'Qayta asoslang');
    expect(sub(J5).justifications.find((x) => x.id === jid)!.status).toBe('rejected');
  }, 10_000);
});

describe("bo'sh shaklni yuborib bo'lmaydi (K1)", () => {
  it("boshlanmagan bo'sh shakl — yuborish rad etiladi, ball 0, to'ldirilganlik 0", async () => {
    expect(sub(J2).status).toBe('not_started');
    await expect(reportsApi.submit([J2])).rejects.toThrow(/bo'sh/);
    expect(sub(J2).status).toBe('not_started');
    const ev = evaluate(getSource(), J2)!;
    expect(ev.score.total).toBe(0);
    expect(fillRatio(getSource(), sub(J2))).toBe(0);
  }, 10_000);

  it("yuborilgan shaklning to'ldirilganligi haqiqiy qiymatlardan (100% emas, agar bo'sh bo'lsa)", () => {
    const src = getSource();
    const accepted = Object.values(useDb.getState().submissions).filter((s) => s.campaignId === CURRENT_CAMPAIGN_ID && s.status === 'accepted').slice(0, 40);
    const ratios = accepted.map((s) => fillRatio(src, s));
    expect(ratios.every((r) => r > 0 && r <= 1)).toBe(true);
    const empty = { ...accepted[0], values: {}, gen: undefined, dynamicRows: undefined, updatedAt: 'x' };
    expect(fillRatio(src, empty)).toBe(0);
  });
});

describe("ko'rib chiqish holat mashinasi", () => {
  it("P3: ochish holatni o'zgartirmaydi — birinchi katak izohi 'yuborilgan' → 'ko'rib chiqilmoqda'", async () => {
    expect(sub(J9).status).toBe('submitted');
    await reviewApi.commentCell(J9, '1/posts', 'Manbani tekshiring');
    expect(sub(J9).status).toBe('in_review');
    expect(sub(J9).history.at(-1)).toMatchObject({ from: 'submitted', to: 'in_review' });
    // ikkinchi izoh qo'shimcha hodisa yaratmaydi
    const n = sub(J9).history.length;
    await reviewApi.commentCell(J9, '1/posts', 'Yana bir izoh');
    expect(sub(J9).history).toHaveLength(n);
  });

  it('Y16: kutilayotgan izoh bor — qabul rad etiladi; qabuldan keyin izoh qarori muzlatilgan', async () => {
    const src = getSource();
    const cand = Object.values(useDb.getState().submissions).find(
      (s) => s.campaignId === CURRENT_CAMPAIGN_ID && s.status === 'in_review' && evaluate(src, s.id)?.findings.some((f) => f.severity === 'warning'),
    )!;
    expect(cand).toBeDefined();
    const f = evaluate(src, cand.id)!.findings.find((x) => x.severity === 'warning')!;
    const j = (id: string): Justification => ({ id, findingKey: f.key, ruleId: f.ruleId, text: 'Asoslash matni', author: 'AKM', createdAt: '2026-01-01T00:00:00+05:00', status: 'pending', valueStamp: f.stamp });
    patchSub(cand.id, { justifications: [j('j-t1')] });

    await expect(reviewApi.accept(cand.id)).rejects.toThrow(/izohlarga qaror bering/);
    expect(sub(cand.id).status).toBe('in_review');

    await reviewApi.decideJustification(cand.id, 'j-t1', true);
    await expect(reviewApi.decideJustification(cand.id, 'j-t1', false)).rejects.toThrow(/allaqachon/);
    await reviewApi.accept(cand.id);
    expect(sub(cand.id).status).toBe('accepted');
    const frozen = sub(cand.id).frozenScore;

    // qabuldan keyin kelgan izohga qaror berib bo'lmaydi — ball o'zgarmaydi
    patchSub(cand.id, { justifications: [...sub(cand.id).justifications, { ...j('j-t2'), findingKey: f.key }] });
    await expect(reviewApi.decideJustification(cand.id, 'j-t2', false)).rejects.toThrow(/yakunlangan/);
    expect(sub(cand.id).frozenScore).toBe(frozen);
  }, 10_000);

  it("Y17: yopilgan e'londagi hisobotni qaytarib bo'lmaydi (qabul mumkin)", async () => {
    const s = Object.values(useDb.getState().submissions).find((x) => x.campaignId === 'cmp-2026-q2' && x.status === 'accepted')!;
    patchSub(s.id, { status: 'submitted' });
    await expect(reviewApi.return(s.id, 'Tuzatib qayta yuboring', [])).rejects.toThrow(/yopilgan/);
    expect(sub(s.id).status).toBe('submitted');
    await reviewApi.accept(s.id);
    expect(sub(s.id).status).toBe('accepted');
  });

  it('Y18: navbat eng eskisidan; keyingi/oldingi aylanma', () => {
    const q = reviewQueue(getSource(), Object.values(useDb.getState().campaigns));
    expect(q.length).toBeGreaterThan(2);
    expect(q.every((s) => s.status === 'submitted' || s.status === 'in_review')).toBe(true);
    expect(q.every((s, i) => i === 0 || (q[i - 1].submittedAt ?? '') <= (s.submittedAt ?? ''))).toBe(true);
    expect(queueNeighbor(q, q[0].id, 1)?.id).toBe(q[1].id);
    expect(queueNeighbor(q, q[0].id, -1)?.id).toBe(q.at(-1)!.id);
    expect(queueNeighbor(q, 'navbatda-yoq', 1)?.id).toBe(q[0].id);
  });

  it('Y18: ommaviy qabul faqat toza hisobotlarni qabul qiladi', async () => {
    const queue = reviewQueue(getSource(), Object.values(useDb.getState().campaigns)).slice(0, 60);
    const clean = queue.filter(isCleanForBulkAccept).slice(0, 3);
    const dirty = queue.filter((s) => !isCleanForBulkAccept(s)).slice(0, 2);
    expect(clean.length).toBeGreaterThan(0);
    expect(dirty.length).toBeGreaterThan(0);
    const r = await reviewApi.bulkAccept([...clean, ...dirty].map((s) => s.id));
    expect(r.accepted).toEqual(clean.map((s) => s.id));
    expect(r.skipped).toEqual(dirty.map((s) => s.id));
    for (const s of clean) expect(sub(s.id).status).toBe('accepted');
    for (const s of dirty) expect(sub(s.id).status).toBe(s.status);
  }, 15_000);
});

describe("e'lonlar holat mashinasi (Y13, O10, O12, O18)", () => {
  const j1 = () => Object.values(useDb.getState().templates).find((t: ReportTemplate) => t.code === 'J1' && t.status === 'published')!;
  const other = () => Object.values(useDb.getState().orgs).find((o) => o.level === 'district' && o.status === 'active' && o.id !== KOSONSOY_ID)!.id;
  const draft = (period: CampaignDraft['period'], opensAt = '2026-01-01T09:00:00+05:00'): CampaignDraft => ({
    title: `Test ${period}`,
    period,
    templateIds: [{ templateId: j1().id, version: j1().version }],
    audience: { levels: ['region', 'district'], orgIds: [KOSONSOY_ID, SAMPLE_ORG_ID, other()] },
    opensAt,
    deadline: '2030-01-10T18:00:00+05:00',
    reminders: [3, 1],
    latePolicy: { perDay: 1, cap: 10, graceDays: 0 },
  });
  const camp = (id: string) => useDb.getState().campaigns[id];
  const subsOf = (id: string) => Object.values(useDb.getState().submissions).filter((s) => s.campaignId === id);
  let id = '';

  it("bir shaklning ikki versiyasi bitta e'londa bo'lmaydi (hisobot id'lari to'qnashadi)", async () => {
    const t = j1();
    const twin: ReportTemplate = { ...t, id: `${t.id}-twin`, version: t.version + 1 };
    useDb.setState((s) => ({ templates: { ...s.templates, [twin.id]: twin } }));
    try {
      const dup = { ...draft('2031-Q1'), templateIds: [{ templateId: t.id, version: t.version }, { templateId: twin.id, version: twin.version }] };
      await expect(campaignsApi.create(dup, false)).rejects.toThrow(/bir nechta versiyasi/);
      expect(Object.values(useDb.getState().campaigns).some((c) => c.period === '2031-Q1')).toBe(false);
    } finally {
      useDb.setState((s) => {
        const templates = { ...s.templates };
        delete templates[twin.id];
        return { templates };
      });
    }
  });

  it("Y13: bir davrga bir nechta hisobot yuborish mumkin (2026-12-04 qarori — davr band bo'lmaydi)", async () => {
    for (const period of ['2026-H1', '2026-Q2'] as const) {
      const extra = await campaignsApi.create(draft(period), false);
      expect(camp(extra).period).toBe(period);
      await campaignsApi.remove(extra);
    }
  });

  it("O18: qoralama tahrirlanadi, bir marta e'lon qilinadi, e'lon qilingani o'chirilmaydi", async () => {
    id = await campaignsApi.create(draft('2027-Q1'), false);
    expect(camp(id).status).toBe('draft');
    expect(subsOf(id)).toHaveLength(0);
    await campaignsApi.update(id, { ...draft('2027-Q1'), title: 'Yangi nom' });
    expect(camp(id).title).toBe('Yangi nom');

    await campaignsApi.publish(id);
    expect(camp(id).status).toBe('published');
    const subs = subsOf(id);
    expect(subs).toHaveLength(3);
    // qayta e'lon qilish yuborilgan hisobotlarni tiklamaydi
    patchSub(subs[0].id, { status: 'submitted' });
    await expect(campaignsApi.publish(id)).rejects.toThrow(/allaqachon/);
    expect(sub(subs[0].id).status).toBe('submitted');
    await expect(campaignsApi.remove(id)).rejects.toThrow(/qoralama/);
    await expect(campaignsApi.update(id, draft('2027-Q1'))).rejects.toThrow(/qoralama/);
    // davr band bo'lmaydi — shu davr uchun yana so'rov yaratish mumkin (2026-12-04 qarori)
    const again = await campaignsApi.create(draft('2027-Q1'), false);
    expect(camp(again).period).toBe('2027-Q1');
    await campaignsApi.remove(again);

    const d2 = await campaignsApi.create(draft('2027-Q2'), false);
    await campaignsApi.remove(d2);
    expect(camp(d2)).toBeUndefined();
  }, 10_000);

  it("O18: e'lon qilingan zahoti ochiq — kelajakdagi ochilish sanasi e'lon qilish paytiga tushadi (2026-12-04 qarori)", async () => {
    const fid = await campaignsApi.create(draft('2027-Q2', '2099-01-01T09:00:00+05:00'), true);
    expect(new Date(camp(fid).opensAt).getTime()).toBeLessThanOrEqual(Date.now());
  }, 10_000);

  it("O18: ochilish sanasigacha AKM yubora olmaydi (eski, oldin rejalashtirilgan e'lon)", async () => {
    const fid = await campaignsApi.create(draft('2027-Q3', '2099-01-01T09:00:00+05:00'), true);
    // API endi darhol ochadi — «hali ochilmagan» holat faqat eski yozuvlarda qoladi; himoya shu holat uchun
    useDb.setState((st) => ({ campaigns: { ...st.campaigns, [fid]: { ...st.campaigns[fid], opensAt: '2099-01-01T09:00:00+05:00' } } }));
    const s = subsOf(fid).find((x) => x.orgId === KOSONSOY_ID)!;
    await expect(reportsApi.submit([s.id])).rejects.toThrow(/hali ochilmagan/);
  }, 10_000);

  it("O12: eslatma faqat ishi qolganlarga, uzaytirilgan muddat bilan", async () => {
    const subs = subsOf(id);
    const done = subs.find((s) => s.orgId === SAMPLE_ORG_ID)!;
    patchSub(done.id, { status: 'accepted' });
    await campaignsApi.extend(id, KOSONSOY_ID, '2099-01-01T18:00:00+05:00', 'Hudud murojaati');
    const before = useDb.getState().notifications.length;
    const n = await campaignsApi.remind(id, [SAMPLE_ORG_ID, KOSONSOY_ID]);
    expect(n).toBe(1);
    const sent = useDb.getState().notifications.slice(0, useDb.getState().notifications.length - before);
    expect(sent.map((x) => x.orgId)).toEqual([KOSONSOY_ID]);
    expect(sent[0].body).toContain('01.01.2099 18:00');
  });

  it("O10: yopish — uzaytirilgan muddatli tashkilot alohida tasdiq talab qiladi; qaytarilgan → muddati o'tgan; faqat faol e'lon", async () => {
    const subs = subsOf(id);
    const kos = subs.find((s) => s.orgId === KOSONSOY_ID)!;
    const ret = subs.find((s) => s.orgId === other())!;
    patchSub(ret.id, { status: 'returned' });
    const p = closePreview(camp(id));
    expect(p.extendedOrgs).toEqual([KOSONSOY_ID]);
    expect(p.returned).toBe(1);
    expect(p.unsent).toBe(1);

    await expect(campaignsApi.close(id)).rejects.toThrow(/uzaytirilgan/);
    expect(camp(id).status).toBe('published');
    await campaignsApi.close(id, { includeExtended: true });
    expect(camp(id).status).toBe('closed');
    expect(sub(ret.id).status).toBe('missed');
    expect(sub(kos.id).status).toBe('missed');
    await expect(campaignsApi.close(id, { includeExtended: true })).rejects.toThrow(/faol/);
    await expect(campaignsApi.remind(id, [KOSONSOY_ID])).rejects.toThrow(/faol/);
  });

  it("Y13: indekslarda haqiqiy ma'lumotli hisobot ustun, qoralama e'lon hech qachon", () => {
    const base = { period: '2030-Q1', templateIds: [], audience: { levels: [] }, deadline: '', reminders: [], latePolicy: { perDay: 0, cap: 0, graceDays: 0 }, extensions: [], createdAt: '', createdBy: '' };
    const old = { ...base, id: 'c-old', title: 'eski', status: 'closed', opensAt: '2030-04-01' } as unknown as Campaign;
    const newer = { ...base, id: 'c-new', title: 'yangi', status: 'published', opensAt: '2030-05-01' } as unknown as Campaign;
    const dr = { ...base, id: 'c-draft', title: 'qoralama', status: 'draft', opensAt: '2030-06-01' } as unknown as Campaign;
    const t = j1();
    const mk = (cid: string, status: SubmissionRecord['status']) => ({ id: `s-${cid}`, campaignId: cid, orgId: 'o1', templateId: t.id, status }) as unknown as SubmissionRecord;
    const state = {
      templates: { [t.id]: t },
      campaigns: { 'c-old': old, 'c-new': newer, 'c-draft': dr },
      submissions: { 's-c-old': mk('c-old', 'accepted'), 's-c-new': mk('c-new', 'not_started'), 's-c-draft': mk('c-draft', 'accepted') },
    } as unknown as SourceState;
    expect(buildIndexes(state).byOrgPeriodCode.get(`o1|2030-Q1|J1`)).toBe('s-c-old');
    expect(campaignsByPeriod([old, newer, dr]).get('2030-Q1' as Campaign['period'])?.id).toBe('c-new');
    expect(campaignsByPeriod([dr]).get('2030-Q1' as Campaign['period'])?.id).toBe('c-draft');
  });
});
