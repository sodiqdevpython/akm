// Rahbar paneli analitikasi benchmarki (Y21). Oddiy `vitest run`da o'tkazib yuboriladi:
//   BENCH=1 npx vitest run services/dashboard.bench.test.ts --reporter=verbose
// app/leader/dashboard/page.tsx dagi uchta useDeferred hisobini (main, quarterly, anomal) aynan takrorlaydi —
// sovuq keshlar bilan (har o'lchovdan oldin yangi dunyo) va bo'laklangan (runSliced) rejimda eng uzun bo'lakni o'lchaydi.
import { describe, expect, it } from 'vitest';
import type { Organization, PeriodKey, Region } from '@/types';
import { clearEvaluationCache } from './evaluation';
import { createSource, type SourceState } from './source';
import { buildWorld } from './mock/world';
import {
  anomalies,
  availablePeriods,
  campaignFor,
  compareScope,
  comparablePrevious,
  defaultPeriod,
  isCampaignFinal,
  nowOf,
  orgQuality,
  periodState,
  populationOf,
  ratingRows,
  regionRating,
  runSliced,
  scopeKpis,
  type Src,
} from './analytics';

function freshSrc() {
  clearEvaluationCache();
  const world = buildWorld(new Date('2026-10-08T10:00:00+05:00'));
  const state: SourceState = {
    templates: Object.fromEntries(world.templates.map((x) => [x.id, x])),
    campaigns: Object.fromEntries(world.campaigns.map((c) => [c.id, c])),
    // har safar yangi yozuv obyektlari — materialize/grid keshlari ham sovuq
    submissions: Object.fromEntries(world.submissions.map((s) => [s.id, { ...s }])),
    orgs: Object.fromEntries(world.orgs.map((o) => [o.id, o])),
    genOrgs: world.genOrgs,
    settings: world.settings,
  };
  const src = createSource({ ...state, now: world.now } as SourceState) as unknown as Src;
  const monitored = world.orgs.filter((o) => o.level !== 'national' && o.status === 'active');
  return { src, world, monitored, regions: world.regions };
}

function persistentLowFinal(src: Src, orgs: Organization[], limit = 3) {
  const now = nowOf(src);
  const cs = Object.values(src.state.campaigns)
    .filter((c) => c.status !== 'draft' && isCampaignFinal(c, now))
    .sort((a, b) => b.opensAt.localeCompare(a.opensAt))
    .slice(0, limit);
  return orgs.map((org) => ({ org, scores: cs.map((c) => orgQuality(src, c, org.id).score) })).filter((x) => x.scores.every((v) => v !== null && v < 80));
}

/** sahifa renderi o'qiydigan qiymatlar (dangasa KPI'lar ham) */
function main(src: Src, p: PeriodKey, monitored: Organization[], regions: Region[], orgs: Organization[], acceptedOnly: boolean) {
  const pop = populationOf(regions, orgs, {});
  const cmp = compareScope(src, p, comparablePrevious(p), monitored, pop, acceptedOnly);
  const c = campaignFor(src, p);
  const rows = c ? ratingRows(src, c, monitored) : [];
  const regionRows = regionRating(rows, regions);
  const regionKpis = Object.fromEntries(regions.map((r) => [r.id, scopeKpis(src, p, monitored.filter((o) => o.regionId === r.id), r.population, acceptedOnly).kpis]));
  return { cur: cmp.cur, cmp, rows, regionRows, regionKpis };
}
function quarterly(src: Src, periods: PeriodKey[], monitored: Organization[], regions: Region[], orgs: Organization[], acceptedOnly: boolean) {
  const pop = populationOf(regions, orgs, {});
  return periods.filter((x) => x.includes('Q')).map((q) => ({ key: q, kpis: scopeKpis(src, q, monitored, pop, acceptedOnly).kpis }));
}
/** render: dashboard o'qiydigan maydonlar (xarita metrikasi standart — quality) */
function renderReads(m: ReturnType<typeof main>, q: ReturnType<typeof quarterly>) {
  const reads = [m.cur.kpis.quality, m.cur.kpis.discipline, m.cmp.matchedCur.quality, m.cmp.matchedPrev.quality];
  for (const k of Object.values(m.regionKpis)) reads.push(k.quality);
  for (const x of q) reads.push(x.kpis.users, x.kpis.fund, x.kpis.visits);
  return reads;
}

const ms = (a: number) => `${(performance.now() - a).toFixed(0)} ms`;

describe.skipIf(!process.env.BENCH)('Y21 benchmark — rahbar paneli', () => {
  it('sovuq hisob (sinxron)', () => {
    const { src, monitored, regions, world } = freshSrc();
    const periods = availablePeriods(src);
    const p = defaultPeriod(src, periods)!;
    let t = performance.now();
    const m = main(src, p, monitored, regions, world.orgs, true);
    console.log(`main: ${ms(t)}`);
    t = performance.now();
    const q = quarterly(src, periods, monitored, regions, world.orgs, true);
    console.log(`quarterly: ${ms(t)}`);
    t = performance.now();
    const anomalyPeriod = periodState(src, p).final ? p : null;
    if (anomalyPeriod) anomalies(src, anomalyPeriod, monitored);
    persistentLowFinal(src, monitored);
    console.log(`anomal: ${ms(t)}`);
    t = performance.now();
    renderReads(m, q);
    console.log(`render reads: ${ms(t)}`);
    t = performance.now();
    const h1 = '2026-H1' as PeriodKey;
    main(src, h1, monitored, regions, world.orgs, true);
    console.log(`main (davr → 2026-H1): ${ms(t)}`);
    t = performance.now();
    main(src, p, monitored, regions, world.orgs, false);
    console.log(`main (filtr → yuborilganlar): ${ms(t)}`);
    // do'kon o'zgardi (bitta hisobot yangilandi) — yangi manba, baholash keshi issiq
    const state = src.state as unknown as SourceState;
    const sub = Object.values(state.submissions)[0];
    const src2 = createSource({ ...state, submissions: { ...state.submissions, [sub.id]: { ...sub } } } as SourceState) as unknown as Src;
    t = performance.now();
    main(src2, p, monitored, regions, world.orgs, true);
    console.log(`main (do'kon o'zgargach): ${ms(t)}`);
  }, 120_000);

  it('mock generatsiyasiz (qiymatlar oldindan materializatsiya qilingan — real backenddagi kabi)', () => {
    const { src, monitored, regions, world } = freshSrc();
    let t = performance.now();
    for (const s of Object.values((src.state as unknown as SourceState).submissions)) src.materialize(s);
    console.log(`materialize (mock generatori): ${ms(t)}`);
    const periods = availablePeriods(src);
    const p = defaultPeriod(src, periods)!;
    t = performance.now();
    const m = main(src, p, monitored, regions, world.orgs, true);
    console.log(`main: ${ms(t)}`);
    t = performance.now();
    const q = quarterly(src, periods, monitored, regions, world.orgs, true);
    console.log(`quarterly: ${ms(t)}`);
    t = performance.now();
    persistentLowFinal(src, monitored);
    console.log(`anomal: ${ms(t)}`);
    expect(renderReads(m, q).length).toBeGreaterThan(0);
  }, 120_000);

  it('bo\'laklangan hisob (runSliced, 32 ms)', () => {
    const { src, monitored, regions, world } = freshSrc();
    const periods = availablePeriods(src);
    const p = defaultPeriod(src, periods)!;
    let longest = 0;
    let slices = 0;
    const t0 = performance.now();
    const jobs: (() => unknown)[] = [() => main(src, p, monitored, regions, world.orgs, true), () => quarterly(src, periods, monitored, regions, world.orgs, true), () => persistentLowFinal(src, monitored)];
    for (const job of jobs) {
      for (;;) {
        const a = performance.now();
        const r = runSliced(job, 32);
        longest = Math.max(longest, performance.now() - a);
        slices++;
        if (r.done) break;
      }
    }
    console.log(`sliced: jami ${ms(t0)}, ${slices} bo'lak, eng uzuni ${longest.toFixed(0)} ms`);
    expect(slices).toBeGreaterThan(0);
  }, 120_000);
});
