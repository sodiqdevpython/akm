import { describe, expect, it } from 'vitest';
import type { Campaign, PeriodKey } from '@/types';
import { computeKpis } from '@/lib/kpi';
import { createSource, type SourceState } from './source';
import { buildWorld } from './mock/world';
import { campaignFor, compareScope, comparablePrevious, populationOf, ratingRows, runSliced, scopeKpis, type Src } from './analytics';

// Y21: bo'laklangan (runSliced) hisob natijasi oddiy hisob bilan bir xil; dangasa sifat indeksi to'g'ri.
const world = buildWorld(new Date('2026-10-08T10:00:00+05:00'));
const fresh = () =>
  createSource({
    templates: Object.fromEntries(world.templates.map((t) => [t.id, t])),
    campaigns: Object.fromEntries(world.campaigns.map((c) => [c.id, c])),
    submissions: Object.fromEntries(world.submissions.map((s) => [s.id, s])),
    orgs: Object.fromEntries(world.orgs.map((o) => [o.id, o])),
    genOrgs: world.genOrgs,
    settings: world.settings,
    now: world.now,
  } as SourceState) as unknown as Src;
const monitored = world.orgs.filter((o) => o.level !== 'national' && o.status === 'active');
const region = world.regions[0];
const regionOrgs = monitored.filter((o) => o.regionId === region.id);
const P = '2026-Q2' as PeriodKey;
const plain = <T,>(v: T) => JSON.parse(JSON.stringify(v));

describe('Y21 — bo\'laklangan analitika', () => {
  it('runSliced: byudjet tugasa to\'xtaydi, davom ettirilganda natija oddiy hisob bilan bir xil', () => {
    const job = (src: Src) => {
      const cmp = compareScope(src, P, comparablePrevious(P), regionOrgs, region.population, true);
      const rows = ratingRows(src, campaignFor(src, P)!, regionOrgs);
      return { cur: plain(cmp.cur), matchedCur: plain(cmp.matchedCur), matchedPrev: plain(cmp.matchedPrev), rows: rows.map((r) => [r.org.id, r.score, r.qi, r.trend]) };
    };
    const expected = job(fresh());
    const src = fresh();
    let slices = 0;
    let res: ReturnType<typeof job> | null = null;
    for (;;) {
      slices++;
      const r = runSliced(() => job(src), 1);
      if (r.done) {
        res = r.value;
        break;
      }
      expect(slices).toBeLessThan(5000);
    }
    expect(slices).toBeGreaterThan(1);
    expect(res).toEqual(expected);
  });

  it('runSliced tashqarisida byudjet yo\'q — xatti-harakat o\'zgarmaydi', () => {
    const src = fresh();
    expect(() => scopeKpis(src, P, regionOrgs, region.population, true).kpis.quality).not.toThrow();
  });

  it('sifat indeksi dangasa, lekin qiymati va kalitlari bir xil', () => {
    const eager = computeKpis({ data: {}, qualityIndex: 72.5 });
    let calls = 0;
    const lazy = computeKpis({
      data: {},
      qualityIndex: () => {
        calls++;
        return 72.5;
      },
    });
    expect(calls).toBe(0);
    expect(Object.keys(lazy)).toEqual(Object.keys(eager));
    expect(lazy.quality).toBe(72.5);
    expect(lazy.quality).toBe(72.5);
    expect(calls).toBe(1);
    expect({ ...lazy }).toEqual(eager);
  });

  it('scopeKpis: dangasa sifat indeksi ma\'lumot KPI\'lari uchun baholashni talab qilmaydi', () => {
    const src = fresh();
    const pop = populationOf(world.regions, world.orgs, { regionId: region.id });
    const k = scopeKpis(src, '2025-Q3' as PeriodKey, regionOrgs, pop, true).kpis;
    expect(typeof k.users).toBe('number');
    const q = k.quality;
    expect(q === null || (q >= 0 && q <= 100)).toBe(true);
  });

  it("campaignFor: davr bo'yicha eng so'nggi ochilgan, qoralama bo'lmagan e'lon", () => {
    const src = fresh();
    const brute = (p: PeriodKey) =>
      Object.values(src.state.campaigns as Record<string, Campaign>)
        .filter((c) => c.period === p && c.status !== 'draft')
        .sort((a, b) => b.opensAt.localeCompare(a.opensAt))[0];
    for (const c of Object.values(src.state.campaigns)) expect(campaignFor(src, c.period)).toBe(brute(c.period));
    expect(campaignFor(src, '2001-Q1' as PeriodKey)).toBeUndefined();
  });
});
