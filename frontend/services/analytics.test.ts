import { describe, expect, it } from 'vitest';
import type { PeriodKey } from '@/types';
import { kpiDelta } from '@/lib/kpi';
import { createSource, type SourceState } from './source';
import { buildWorld, CURRENT_CAMPAIGN_ID } from './mock/world';
import { orgCampaignResult, type OrgCampaignResult } from './evaluation';
import { campaignSummary, laggingOrgs } from './campaignStats';
import {
  availablePeriods,
  compareScope,
  comparablePrevious,
  defaultPeriod,
  disciplineFor,
  orgGrid,
  periodState,
  previousCampaign,
  rankRows,
  ratingRows,
  scopeKpis,
  type Src,
} from './analytics';

// demo "bugun" — 2026-10-08, joriy e'lon (2026-H1) muddati 2026-10-13 — hali ochiq
const world = buildWorld(new Date('2026-10-08T10:00:00+05:00'));
const baseState: SourceState = {
  templates: Object.fromEntries(world.templates.map((t) => [t.id, t])),
  campaigns: Object.fromEntries(world.campaigns.map((c) => [c.id, c])),
  submissions: Object.fromEntries(world.submissions.map((s) => [s.id, s])),
  orgs: Object.fromEntries(world.orgs.map((o) => [o.id, o])),
  genOrgs: world.genOrgs,
  settings: world.settings,
};
const srcAt = (now: string) => createSource({ ...baseState, now } as SourceState) as unknown as Src;
const src = srcAt(world.now);
const monitored = world.orgs.filter((o) => o.level !== 'national' && o.status === 'active');
const pop = world.regions.reduce((a, r) => a + r.population, 0);
const H1 = '2026-H1' as PeriodKey;

describe('Y1 — ochiq e\'lon dastlabki ma\'lumot sifatida', () => {
  it("2026-H1 ochiq: 1320 qabul qilingan, 1612 yuborilgan, 1827 kutilgan", () => {
    const st = periodState(src, H1);
    expect(st.final).toBe(false);
    expect(st.accepted).toBe(1320);
    expect(st.sent).toBe(1612);
    expect(st.total).toBe(203 * 9);
  });

  it("standart davr — eng so'nggi yakunlangan davr (2026-Q2), ochiq H1 emas", () => {
    expect(availablePeriods(src).at(-1)).toBe(H1);
    expect(defaultPeriod(src)).toBe('2026-Q2');
    expect(periodState(src, '2026-Q2').final).toBe(true);
  });

  it('muddat o\'tgach H1 yakuniy hisoblanadi', () => {
    const later = srcAt('2026-10-14T09:00:00+05:00');
    expect(periodState(later, H1).final).toBe(true);
    expect(defaultPeriod(later)).toBe(H1);
  });

  it("intizom: muddati kelmagan yuborilmagan shakllar xato hisoblanmaydi", () => {
    const ids = monitored.map((o) => o.id);
    const before = disciplineFor(src, H1, ids);
    // avval: 1612 / 1827 = 88,2% (215 ta hali muddati kelmagan shakl "xato" sanalardi)
    expect(before).toEqual({ expected: 1612, onTime: 1612, pending: 215 });
    expect(scopeKpis(src, H1, monitored, pop, false).kpis.discipline).toBeCloseTo(100, 5);

    const after = disciplineFor(srcAt('2026-10-14T09:00:00+05:00'), H1, ids);
    expect(after.expected).toBe(1827);
    expect(after.pending).toBe(0);
  });

  it("yopilgan choraklik e'lonlarda formula o'zgarmaydi (o'z vaqtida ÷ jami)", () => {
    const d = disciplineFor(src, '2026-Q2', monitored.map((o) => o.id));
    expect(d.pending).toBe(0);
    expect(d.expected).toBe(203 * 6);
  });
});

describe("Y2 — taqqoslash ikkala tomonda bir xil AKMlar to'plami bo'yicha", () => {
  it.each([false, true])('acceptedOnly=%s: matched to\'plam ikkala tomonga qo\'llanadi', (acc) => {
    const prevP = comparablePrevious(H1);
    const cmp = compareScope(src, H1, prevP, monitored, pop, acc);
    expect(cmp.matched).toBeGreaterThan(0);
    expect(cmp.matched).toBeLessThan(cmp.total);
    // har ikki tomon — aynan bir xil AKMlar: qo'lda qayta hisoblash
    const matchedIds = monitored
      .filter((o) => cmp.codes.every((c) => orgGrid(src, H1, o.id, c, acc) && orgGrid(src, prevP, o.id, c, acc)))
      .map((o) => o.id);
    expect(matchedIds).toHaveLength(cmp.matched);
    const sum = (per: PeriodKey) => matchedIds.reduce((a, id) => a + (orgGrid(src, per, id, 'J2', acc)?.['1']?.jami as number), 0);
    expect(cmp.matchedCur.users).toBe(sum(H1));
    expect(cmp.matchedPrev.users).toBe(sum(prevP));
    // ko'rsatiladigan qiymat — barcha AKMlar (matched emas)
    expect(cmp.cur.kpis.users).toBeGreaterThanOrEqual(cmp.matchedCur.users!);
  });

  it("foydalanuvchilar o'zgarishi: eski (+6,96%, to'plamlar har xil) → yangi (bir xil to'plam)", () => {
    const prevP = comparablePrevious(H1);
    const cur = scopeKpis(src, H1, monitored, pop, false).kpis.users!;
    const oldPrev = scopeKpis(src, prevP, monitored, pop, false, H1).kpis.users!;
    const oldDelta = (cur / oldPrev - 1) * 100;
    expect(oldDelta).toBeCloseTo(6.96, 1);
    const cmp = compareScope(src, H1, prevP, monitored, pop, false);
    const d = kpiDelta('users', cmp.matchedCur.users, cmp.matchedPrev.users).value!;
    expect(d).toBeCloseTo(5.22, 1);
  });
});

describe('Y3 — foizli KPI o\'zgarishi foiz punktida', () => {
  it('birliklar', () => {
    expect(kpiDelta('discipline', 92.5, 90)).toEqual({ value: 2.5, unit: 'p.p.' });
    expect(kpiDelta('coverage', 3.1, 2.6).unit).toBe('p.p.');
    expect(kpiDelta('vacancy', 4, 5).value).toBeCloseTo(-1, 10);
    expect(kpiDelta('quality', 88.4, 86.4)).toEqual({ value: expect.closeTo(2, 10), unit: 'ball' });
    expect(kpiDelta('users', 110, 100)).toEqual({ value: expect.closeTo(10, 10), unit: '%' });
  });
  it('maxraj |b|, b = 0 — null', () => {
    expect(kpiDelta('users', -50, -100).value).toBeCloseTo(50, 10);
    expect(kpiDelta('users', 5, 0).value).toBeNull();
    expect(kpiDelta('users', null, 3).value).toBeNull();
  });
});

describe("Y4 — trend faqat shu davriylikdagi oldingi e'lon bilan", () => {
  const byId = (id: string) => world.campaigns.find((c) => c.id === id)!;
  it("H1 (9 shakl) Q2 (6 shakl) bilan solishtirilmaydi", () => {
    expect(previousCampaign(src, byId(CURRENT_CAMPAIGN_ID))).toBeUndefined();
    expect(previousCampaign(src, byId('cmp-2026-q2'))?.id).toBe('cmp-2026-q1');
    expect(previousCampaign(src, byId('cmp-2026-q1'))?.id).toBe('cmp-2025-q4');
  });
  it("ochiq e'lon uchun trend ko'rsatilmaydi", () => {
    const orgs = monitored.slice(0, 15);
    expect(ratingRows(src, byId(CURRENT_CAMPAIGN_ID), orgs).every((r) => r.trend === null)).toBe(true);
    expect(ratingRows(src, byId('cmp-2026-q2'), orgs).some((r) => r.trend !== null)).toBe(true);
  });
});

describe("Y6 — raqobat usulidagi o'rin", () => {
  it("ko'rsatilgan yaxlitlashda teng — umumiy o'rin, keyingisi o'tkazib yuboriladi", () => {
    const rows = [
      { id: 'a', qi: 91.04, score: 90, onTimePct: 100 },
      { id: 'b', qi: 91.01, score: 90, onTimePct: 100 },
      { id: 'c', qi: 95, score: 80, onTimePct: 100 },
      { id: 'd', qi: 80, score: 70, onTimePct: 50 },
    ];
    const r = rankRows(rows);
    expect(r.map((x) => [x.id, x.rank, x.tied])).toEqual([
      ['c', 1, false],
      ['a', 2, true],
      ['b', 2, true],
      ['d', 4, false],
    ]);
  });
  it('tie-breaker: ball, keyin o\'z vaqtida %, keyin erta yuborish', () => {
    const r = rankRows([
      { id: 'late', qi: 90, score: 90, onTimePct: 100, submittedAt: '2026-07-09T10:00:00+05:00' },
      { id: 'early', qi: 90, score: 90, onTimePct: 100, submittedAt: '2026-07-05T10:00:00+05:00' },
      { id: 'hiScore', qi: 90.02, score: 92, onTimePct: 90 },
      { id: 'onTime', qi: 89.96, score: 90, onTimePct: 100, submittedAt: null },
    ]);
    expect(r.map((x) => `${x.tied ? '=' : ''}${x.rank}:${x.id}`)).toEqual(['1:hiScore', '2:early', '3:late', '4:onTime']);
  });
});

describe("O11 — \"to'liq yubormagan\" KPI bilan bir xil", () => {
  it('lagging = AKMlar − to\'liq yuborganlar (qaytarilganlar ham kiradi)', () => {
    const results = new Map<string, OrgCampaignResult>();
    for (const o of monitored) {
      const r = orgCampaignResult(src, CURRENT_CAMPAIGN_ID, o.id);
      if (r) results.set(o.id, r);
    }
    const subs = world.submissions.filter((s) => s.campaignId === CURRENT_CAMPAIGN_ID);
    const sum = campaignSummary(results, subs);
    const lag = laggingOrgs(results);
    expect(sum.orgs).toBe(203);
    expect(lag.length).toBe(sum.orgs - sum.fullySent);
    // qaytarilgan shakli bor AKMlar ham ro'yxatda
    expect(lag.some((r) => r.parts.some((p) => p.status === 'returned'))).toBe(true);
  });
});
