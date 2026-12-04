// Analitika: davr × tashkilotlar kesimidagi yig'indilar, KPI, reyting, anomaliyalar.
// Yig'ma davr uchun alohida e'lon bo'lmasa (masalan 2025-H1) — choraklik e'lonlardan tuziladi.

import type { Campaign, Organization, PeriodKey, Region, ValueGrid } from '@/types';
import { combinePeriods } from '@/lib/aggregation';
import { computeKpis, type KpiData } from '@/lib/kpi';
import { qualityIndex } from '@/lib/scoring';
import { getModel } from '@/lib/validation/engine';
import { comparePeriods, parsePeriod, periodicityOf, subQuarters } from '@/lib/periods';
import { effectiveDeadline, orgCampaignResult, type EvalSource, type OrgCampaignResult } from './evaluation';
import { resolvedValues } from './stats';
import type { SubmissionRecord } from './mock/world';

export type Src = EvalSource & {
  indexes: { byCampaign: Map<string, string[]>; byOrgPeriodCode: Map<string, string> };
  state: { campaigns: Record<string, Campaign>; now?: string };
};

const SENT = new Set(['submitted', 'in_review', 'accepted']);

/* ───────────── kooperativ bo'laklash (uzun vazifalarsiz hisob) ─────────────
 * Og'ir hisoblar (baholash, tashkilot gridlari) "barg" (leaf) darajasida keshlanadi. runSliced() ichida har barg
 * boshlanishidan oldin vaqt byudjeti tekshiriladi: tugagan bo'lsa YIELD tashlanadi, chaqiruvchi (useDeferred)
 * keyingi bo'sh vaqtda hisobni boshidan qayta ishga tushiradi — tayyor barglar keshdan olinadi, ish yo'qolmaydi.
 * runSliced'dan tashqarida (oddiy chaqiruv, testlar) byudjet cheksiz — xatti-harakat o'zgarmaydi.
 */
const YIELD: unique symbol = Symbol('analytics-yield');
let sliceDeadline = Infinity;
/** joriy bo'lakda tugallangan barglar — har bo'lakda kamida bitta barg tugashi kafolatlanadi (abadiy sikl bo'lmaydi) */
let sliceLeaves = 0;

export type SliceResult<T> = { done: true; value: T } | { done: false };

/** fn'ni byudjet bilan bajaradi; byudjet tugasa { done: false } — keyinroq qayta chaqiring (keshlangan ish saqlanadi) */
export function runSliced<T>(fn: () => T, budgetMs: number): SliceResult<T> {
  const prevDeadline = sliceDeadline;
  const prevLeaves = sliceLeaves;
  sliceDeadline = performance.now() + budgetMs;
  sliceLeaves = 0;
  try {
    return { done: true, value: fn() };
  } catch (e) {
    if (e === YIELD) return { done: false };
    throw e;
  } finally {
    sliceDeadline = prevDeadline;
    sliceLeaves = prevLeaves;
  }
}

function checkpoint() {
  if (sliceLeaves > 0 && performance.now() > sliceDeadline) throw YIELD;
}

/** Joriy vaqt: do'kon (mock dunyo) vaqti, bo'lmasa — haqiqiy soat */
export function nowOf(src: Src): string {
  return src.state.now ?? new Date().toISOString();
}

const ts = (iso: string) => Date.parse(iso);

/** E'lonning eng kech muddati (barcha uzaytirishlar bilan) */
export function finalDeadline(c: Campaign): string {
  let d = c.deadline;
  for (const e of c.extensions) if (ts(e.deadline) > ts(d)) d = e.deadline;
  return d;
}

/** E'lon yakunlanganmi: yopilgan yoki barcha (uzaytirilgan) muddatlar o'tgan */
export function isCampaignFinal(c: Campaign, now: string): boolean {
  return c.status === 'closed' || ts(now) > ts(finalDeadline(c));
}

export interface PeriodState {
  /** ma'lumotlar yakuniy (e'lon yopilgan / muddat o'tgan) */
  final: boolean;
  campaign?: Campaign;
  /** yuborilgan (yuborilgan + ko'rib chiqilayotgan + qabul qilingan) shakllar */
  sent: number;
  accepted: number;
  total: number;
  deadline?: string;
}

/** Davr holati: yakuniy yoki dastlabki ma'lumot (ochiq e'lon) va qamrov */
export function periodState(src: Src, period: PeriodKey, now = nowOf(src)): PeriodState {
  return memo(src, `ps|${period}|${now}`, () => computePeriodState(src, period, now));
}

function computePeriodState(src: Src, period: PeriodKey, now: string): PeriodState {
  const c = campaignFor(src, period);
  if (c) {
    const subs = (src.indexes.byCampaign.get(c.id) ?? []).map((id) => src.submission(id)).filter(Boolean) as SubmissionRecord[];
    return {
      final: isCampaignFinal(c, now),
      campaign: c,
      sent: subs.filter((s) => SENT.has(s.status)).length,
      accepted: subs.filter((s) => s.status === 'accepted').length,
      total: subs.length,
      deadline: finalDeadline(c),
    };
  }
  const parts = subQuarters(period).map((q) => periodState(src, q, now));
  return {
    final: parts.length > 0 && parts.every((x) => x.final),
    sent: parts.reduce((a, x) => a + x.sent, 0),
    accepted: parts.reduce((a, x) => a + x.accepted, 0),
    total: parts.reduce((a, x) => a + x.total, 0),
  };
}

/** Rahbar sahifalari uchun standart davr: eng so'nggi yakunlangan davr (bo'lmasa — eng so'nggisi) */
export function defaultPeriod(src: Src, periods = availablePeriods(src), now = nowOf(src)): PeriodKey | undefined {
  return [...periods].reverse().find((p) => periodState(src, p, now).final) ?? periods.at(-1);
}

/** Davr → e'lon xaritasi (har manba uchun bir marta): campaignFor issiq yo'lda (har orgGrid) chaqiriladi */
const campaignMaps = new WeakMap<object, { campaigns: Record<string, Campaign>; byPeriod: Map<PeriodKey, Campaign> }>();

export function campaignFor(src: Src, period: PeriodKey): Campaign | undefined {
  let m = campaignMaps.get(src);
  if (!m || m.campaigns !== src.state.campaigns) {
    const byPeriod = new Map<PeriodKey, Campaign>();
    for (const c of Object.values(src.state.campaigns)) {
      if (c.status === 'draft') continue;
      const cur = byPeriod.get(c.period);
      if (!cur || c.opensAt.localeCompare(cur.opensAt) > 0) byPeriod.set(c.period, c);
    }
    m = { campaigns: src.state.campaigns, byPeriod };
    campaignMaps.set(src, m);
  }
  return m.byPeriod.get(period);
}

export function availablePeriods(src: Src): PeriodKey[] {
  const ps = new Set<PeriodKey>();
  for (const c of Object.values(src.state.campaigns)) if (c.status !== 'draft') ps.add(c.period);
  return [...ps].sort(comparePeriods);
}

/**
 * Manba (src) bo'yicha kesh. Manba do'kondagi ma'lumot (hisobotlar, e'lonlar, shablonlar, sozlamalar) o'zgarganda
 * qayta yaratiladi — ya'ni src identifikatori ma'lumot versiyasi vazifasini bajaradi, eski kesh GC bilan ketadi.
 * Avvalgi 4000 kalitli chegara orgGrid kalitlari (davr × tashkilot × shakl × filtr ≈ 30 ming) uchun juda kichik edi:
 * hisob o'rtasida kesh tozalanib, bir xil gridlar qayta-qayta hisoblanardi.
 */
const caches = new WeakMap<object, Map<string, unknown>>();
const MEMO_LIMIT = 100_000;
function memo<T>(src: object, key: string, fn: () => T): T {
  let m = caches.get(src);
  if (!m) caches.set(src, (m = new Map()));
  if (m.has(key)) return m.get(key) as T;
  const v = fn();
  if (m.size > MEMO_LIMIT) m.clear();
  m.set(key, v);
  return v;
}

/** Og'ir barg: keshda bo'lmasa — avval byudjet tekshiriladi (bo'laklash), so'ng hisoblanadi */
function leaf<T>(src: object, key: string, fn: () => T): T {
  return memo(src, key, () => {
    checkpoint();
    const v = fn();
    sliceLeaves++;
    return v;
  });
}

/** Tashkilotning davr bo'yicha samarali qiymatlari (shakl kodi bo'yicha) */
export function orgGrid(src: Src, period: PeriodKey, orgId: string, code: string, acceptedOnly: boolean): ValueGrid | null {
  return leaf(src, `og|${period}|${orgId}|${code}|${acceptedOnly}`, () => {
    const c = campaignFor(src, period);
    if (c) {
      const id = src.indexes.byOrgPeriodCode.get(`${orgId}|${period}|${code}`);
      const sub = id ? src.submission(id) : undefined;
      if (sub) {
        const ok = acceptedOnly ? sub.status === 'accepted' : SENT.has(sub.status);
        const t = src.template(sub.templateId);
        return ok && t ? resolvedValues(src, sub, t) : null;
      }
    }
    const qs = subQuarters(period);
    if (!qs.length) return null;
    const grids = qs.map((q) => orgGrid(src, q, orgId, code, acceptedOnly));
    if (grids.some((g) => !g)) return null;
    const tId = src.indexes.byOrgPeriodCode.get(`${orgId}|${qs[0]}|${code}`);
    const t = tId ? src.template(src.submission(tId)!.templateId) : undefined;
    return t ? combinePeriods(getModel(t), grids as ValueGrid[]) : null;
  });
}

export function codesFor(src: Src, period: PeriodKey): string[] {
  const c = campaignFor(src, period);
  if (c) return c.templateIds.map((x) => src.template(x.templateId)?.code).filter((x): x is string => Boolean(x));
  const qs = subQuarters(period);
  if (!qs.length) return [];
  const sets = qs.map((q) => new Set(codesFor(src, q)));
  return [...sets[0]].filter((code) => sets.every((s) => s.has(code)));
}

function sumGrids(grids: ValueGrid[]): ValueGrid {
  const out: ValueGrid = {};
  for (const g of grids)
    for (const [r, cols] of Object.entries(g))
      for (const [c, v] of Object.entries(cols)) {
        if (typeof v !== 'number') continue;
        const cur = out[r]?.[c];
        (out[r] ??= {})[c] = Math.round(((typeof cur === 'number' ? cur : 0) + v) * 1000) / 1000;
      }
  return out;
}

function idsKey(ids: string[]): string {
  let h = 5381;
  for (const id of ids) for (let i = 0; i < id.length; i++) h = ((h << 5) + h + id.charCodeAt(i)) | 0;
  return `${ids.length}:${(h >>> 0).toString(36)}`;
}

export interface ScopeData {
  data: KpiData;
  coverage: { included: number; expected: number };
  orgCount: number;
}

export function scopeData(
  src: Src,
  period: PeriodKey,
  orgIds: string[],
  acceptedOnly: boolean,
  codes = codesFor(src, period),
  /** taqqoslash uchun: faqat shu davrda ham ma'lumoti bor tashkilotlar */
  matchPeriod?: PeriodKey,
): ScopeData {
  const key = `sd|${period}|${acceptedOnly}|${codes.join(',')}|${idsKey(orgIds)}|${matchPeriod ?? ''}`;
  return memo(src, key, () => {
    const data: KpiData = {};
    let included = 0;
    let expected = 0;
    for (const code of codes) {
      const grids: ValueGrid[] = [];
      for (const id of orgIds) {
        if (matchPeriod && !orgGrid(src, matchPeriod, id, code, acceptedOnly)) continue;
        const g = orgGrid(src, period, id, code, acceptedOnly);
        expected++;
        if (g) {
          grids.push(g);
          included++;
        }
      }
      data[code] = sumGrids(grids);
    }
    return { data, coverage: { included, expected }, orgCount: orgIds.length };
  });
}

/**
 * Hisobot intizomi: o'z vaqtida yuborilgan ÷ (yuborilgan + muddati o'tib yuborilmagan).
 * Muddati hali kelmagan (uzaytirishlar hisobga olinadi) yuborilmagan shakllar xato hisoblanmaydi —
 * yopilgan e'londa bu oddiy "o'z vaqtida ÷ jami kutilgan" ga teng.
 */
export function disciplineFor(src: Src, period: PeriodKey, orgIds: string[], now = nowOf(src)) {
  return memo(src, `df|${period}|${idsKey(orgIds)}|${now}`, () => computeDiscipline(src, period, orgIds, now));
}

function computeDiscipline(src: Src, period: PeriodKey, orgIds: string[], now: string) {
  const c = campaignFor(src, period);
  const ids = new Set(orgIds);
  const campaigns = c ? [c] : subQuarters(period).map((q) => campaignFor(src, q)).filter((x): x is Campaign => Boolean(x));
  let expected = 0;
  let onTime = 0;
  let pending = 0;
  const nowT = ts(now);
  for (const cc of campaigns) {
    const closed = cc.status === 'closed';
    for (const id of src.indexes.byCampaign.get(cc.id) ?? []) {
      const s = src.submission(id);
      if (!s || !ids.has(s.orgId)) continue;
      if (SENT.has(s.status)) {
        expected++;
        if (!s.lateDays) onTime++;
      } else if (closed || s.status === 'missed' || nowT > ts(effectiveDeadline(cc, s.orgId))) expected++;
      else pending++;
    }
  }
  /** pending — muddati hali kelmagan, yuborilmagan shakllar (maxrajga kirmaydi) */
  return { expected, onTime, pending };
}

export interface OrgQuality {
  orgId: string;
  score: number | null;
  completeness: number;
  onTimePct: number;
  qi: number | null;
  result: OrgCampaignResult | null;
}

export function orgQuality(src: Src, campaign: Campaign, orgId: string): OrgQuality {
  return leaf(src, `oq|${campaign.id}|${orgId}`, () => {
    const r = orgCampaignResult(src, campaign.id, orgId);
    const settings = src.settings(campaign);
    const score = r?.score?.total ?? null;
    const completeness = (r?.completeness ?? 0) * 100;
    const onTimePct = r && r.total ? (r.onTime / r.total) * 100 : 0;
    return { orgId, score, completeness, onTimePct, qi: score === null ? null : qualityIndex({ completeness, consistency: score, timeliness: onTimePct }, settings), result: r };
  });
}

export function scopeKpis(src: Src, period: PeriodKey, orgs: Organization[], population: number, acceptedOnly: boolean, matchPeriod?: PeriodKey, codes?: string[]) {
  const ids = orgs.map((o) => o.id);
  const sd = scopeData(src, period, ids, acceptedOnly, codes ?? codesFor(src, period), matchPeriod);
  const c = campaignFor(src, period);
  // sifat indeksi har bir hisobotni to'liq baholashni talab qiladi (eng qimmat qism) — kpis.quality birinchi
  // o'qilganda hisoblanadi. Masalan, panel dinamikasi (choraklar × KPI) sifatni ko'rsatmaydi va baholamaydi.
  const lazyQi = () => {
    const qis = c ? orgs.map((o) => orgQuality(src, c, o.id).qi).filter((x): x is number => x !== null) : [];
    return qis.length ? qis.reduce((a, b) => a + b, 0) / qis.length : null;
  };
  const kpis = computeKpis({
    data: sd.data,
    population,
    submissions: disciplineFor(src, period, ids),
    qualityIndex: lazyQi,
    period,
  });
  return { kpis, coverage: sd.coverage };
}

export interface ScopeComparison {
  /** joriy davr — barcha tashkilotlar (ko'rsatiladigan qiymat) */
  cur: ReturnType<typeof scopeKpis>;
  /** taqqoslash: ikkala davrda ham ma'lumoti bor bir xil tashkilotlar to'plami */
  matchedCur: Record<string, number | null>;
  matchedPrev: Record<string, number | null>;
  /** taqqoslangan AKMlar soni (ma'lumot KPI'lari uchun) */
  matched: number;
  total: number;
  prevPeriod: PeriodKey;
  /** ikkala davrda umumiy shakllar */
  codes: string[];
}

/**
 * Joriy davr KPI'lari va oldingi davr bilan taqqoslash. Taqqoslash to'plami bir marta hisoblanadi va
 * ikkala tomonga qo'llanadi: ikkala davrda ham umumiy shakllarning barchasi bo'yicha ma'lumoti bor AKMlar.
 * Intizom — har ikki tomonda butun qamrov (to'plam bir xil), sifat indeksi — ikkala e'londa baholanganlar.
 */
export function compareScope(src: Src, period: PeriodKey, prevPeriod: PeriodKey, orgs: Organization[], population: number, acceptedOnly: boolean): ScopeComparison {
  const cur = scopeKpis(src, period, orgs, population, acceptedOnly);
  // panel/hudud sahifalari sifat indeksini doim ko'rsatadi: dangasa qiymat shu yerda (useDeferred'ning bo'laklangan
  // hisobida) olinadi, render paytida emas
  void cur.kpis.quality;
  const prevCodes = new Set(codesFor(src, prevPeriod));
  const codes = codesFor(src, period).filter((c) => prevCodes.has(c));
  const matchedOrgs = codes.length
    ? orgs.filter((o) => codes.every((c) => orgGrid(src, period, o.id, c, acceptedOnly) && orgGrid(src, prevPeriod, o.id, c, acceptedOnly)))
    : [];
  const ids = matchedOrgs.map((o) => o.id);
  const allIds = orgs.map((o) => o.id);
  const side = (per: PeriodKey) => scopeData(src, per, ids, acceptedOnly, codes).data;
  const cC = campaignFor(src, period);
  const pC = campaignFor(src, prevPeriod);
  const qPairs = cC && pC ? orgs.map((o) => [orgQuality(src, cC, o.id).qi, orgQuality(src, pC, o.id).qi] as const).filter((x): x is readonly [number, number] => x[0] !== null && x[1] !== null) : [];
  const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
  const kp = (per: PeriodKey, qi: number | null) =>
    computeKpis({ data: side(per), population, submissions: disciplineFor(src, per, allIds), qualityIndex: qi, period: per });
  return {
    cur,
    matchedCur: kp(period, avg(qPairs.map((x) => x[0]))),
    matchedPrev: kp(prevPeriod, avg(qPairs.map((x) => x[1]))),
    matched: matchedOrgs.length,
    total: orgs.length,
    prevPeriod,
    codes,
  };
}

/** Oldingi taqqoslanadigan davr: H1 2026 → H1 2025; Q2 2026 → Q1 2026 */
export function comparablePrevious(period: PeriodKey): PeriodKey {
  const { year, kind, n } = parsePeriod(period);
  if (kind === 'Q') return (n === 1 ? `${year - 1}-Q4` : `${year}-Q${n - 1}`) as PeriodKey;
  if (kind === 'H') return `${year - 1}-H${n}` as PeriodKey;
  return `${year - 1}-Y` as PeriodKey;
}

export function populationOf(regions: Region[], orgs: Organization[], scope: { regionId?: string; orgId?: string }) {
  if (scope.orgId) return orgs.find((o) => o.id === scope.orgId)?.profile.population ?? 0;
  if (scope.regionId) return regions.find((r) => r.id === scope.regionId)?.population ?? 0;
  return regions.reduce((a, r) => a + r.population, 0);
}

/* ───────────── reyting ───────────── */

export interface RatingRow {
  org: Organization;
  score: number | null;
  qi: number | null;
  onTimePct: number;
  trend: number | null;
  /** oxirgi shakl yuborilgan vaqt (to'liq yuborilganda) — teng natijada erta yuborgan oldinda */
  submittedAt: string | null;
}

/**
 * Oldingi taqqoslanadigan e'lon: shu davriylikdagi (chorak ↔ chorak, yarim yil ↔ yarim yil) oldingi e'lon.
 * H1 (9 shakl) va Q2 (6 shakl) solishtirilmaydi.
 */
export function previousCampaign(src: Src, campaign: Campaign): Campaign | undefined {
  const kind = periodicityOf(campaign.period);
  return Object.values(src.state.campaigns)
    .filter((c) => c.status !== 'draft' && c.id !== campaign.id && periodicityOf(c.period) === kind && comparePeriods(c.period, campaign.period) < 0)
    .sort((a, b) => comparePeriods(b.period, a.period) || b.opensAt.localeCompare(a.opensAt))[0];
}

function lastSubmittedAt(src: Src, campaign: Campaign, orgId: string): string | null {
  const subs = src.orgSubmissions(campaign.id, orgId).filter(Boolean);
  if (!subs.length || subs.some((s) => !SENT.has(s.status))) return null;
  return subs.reduce<string | null>((a, s) => (s.submittedAt && (!a || ts(s.submittedAt) > ts(a)) ? s.submittedAt : a), null);
}

/** Trend faqat yakunlangan e'lon uchun (ochiq e'londa ball hali o'zgaradi) */
export function ratingRows(src: Src, campaign: Campaign, orgs: Organization[], now = nowOf(src)): RatingRow[] {
  const prev = isCampaignFinal(campaign, now) ? previousCampaign(src, campaign) : undefined;
  return orgs.map((org) => {
    const q = orgQuality(src, campaign, org.id);
    const p = prev ? orgQuality(src, prev, org.id) : null;
    return {
      org,
      score: q.score,
      qi: q.qi,
      onTimePct: q.onTimePct,
      trend: q.score !== null && p?.score !== null && p?.score !== undefined ? q.score - p.score : null,
      submittedAt: lastSubmittedAt(src, campaign, org.id),
    };
  });
}

/* ───────────── reyting o'rni (raqobat usuli) ───────────── */

export interface RankKey {
  /** asosiy mezon (sifat indeksi) — ko'rsatilgan yaxlitlash bo'yicha solishtiriladi */
  qi: number | null;
  score?: number | null;
  onTimePct?: number | null;
  submittedAt?: string | null;
}

const r1 = (v: number | null | undefined, d: number) => (v === null || v === undefined ? -Infinity : Math.round(v * 10 ** d) / 10 ** d);

/**
 * Raqobat usulidagi o'rin ("1, =2, =2, 4"): ko'rsatilgan yaxlitlashdagi sifat indeksi (1 xona), so'ng
 * ball (1 xona), o'z vaqtida % (butun) va erta yuborilgan vaqt bo'yicha tartiblanadi. Barcha mezonlar
 * teng bo'lsa — o'rin umumiy (tied = true).
 */
export function rankRows<T extends RankKey>(rows: T[]): (T & { rank: number; tied: boolean })[] {
  const key = (r: T) => [r1(r.qi, 1), r1(r.score, 1), r1(r.onTimePct, 0), r.submittedAt ? -ts(r.submittedAt) : -Infinity] as const;
  const cmp = (a: T, b: T) => {
    const ka = key(a);
    const kb = key(b);
    for (let i = 0; i < ka.length; i++) if (ka[i] !== kb[i]) return kb[i] > ka[i] ? 1 : -1;
    return 0;
  };
  const sorted = [...rows].sort(cmp);
  const out = sorted.map((r) => ({ ...r, rank: 0, tied: false }));
  for (let i = 0; i < out.length; i++) out[i].rank = i > 0 && cmp(sorted[i - 1], sorted[i]) === 0 ? out[i - 1].rank : i + 1;
  for (let i = 0; i < out.length; i++) out[i].tied = (i > 0 && out[i - 1].rank === out[i].rank) || (i + 1 < out.length && out[i + 1].rank === out[i].rank);
  return out;
}

export function regionRating(rows: RatingRow[], regions: Region[]) {
  return regions.map((r) => {
    const list = rows.filter((x) => x.org.regionId === r.id);
    const avg = (f: (x: RatingRow) => number | null) => {
      const v = list.map(f).filter((x): x is number => x !== null);
      return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
    };
    return { region: r, score: avg((x) => x.score), qi: avg((x) => x.qi), onTimePct: avg((x) => x.onTimePct), trend: avg((x) => x.trend), orgs: list.length };
  });
}

/* ───────────── anomaliyalar ───────────── */

export interface Anomaly {
  org: Organization;
  kpi: string;
  label: string;
  prev: number;
  cur: number;
  change: number;
  kind: 'jump' | 'persistent';
}

const ANOMALY_KPIS: { code: string; label: string; t: string; r: string; c: string }[] = [
  { code: 'fund', label: 'Umumiy fond', t: 'J1', r: '1', c: 'jami.nusxada' },
  { code: 'users', label: 'Foydalanuvchilar', t: 'J2', r: '1', c: 'jami' },
  { code: 'visits', label: 'Tashriflar', t: 'J3', r: '1', c: 'jami' },
];

export function anomalies(src: Src, period: PeriodKey, orgs: Organization[], threshold = 0.3): Anomaly[] {
  const prevP = comparablePrevious(period);
  const out: Anomaly[] = [];
  for (const org of orgs) {
    for (const k of ANOMALY_KPIS) {
      const cur = orgGrid(src, period, org.id, k.t, false)?.[k.r]?.[k.c];
      const prev = orgGrid(src, prevP, org.id, k.t, false)?.[k.r]?.[k.c];
      if (typeof cur !== 'number' || typeof prev !== 'number' || prev === 0) continue;
      const ch = cur / prev - 1;
      if (Math.abs(ch) >= threshold) out.push({ org, kpi: k.code, label: k.label, prev, cur, change: ch * 100, kind: 'jump' });
    }
  }
  return out.sort((a, b) => Math.abs(b.change) - Math.abs(a.change));
}

/** Doimiy xatolar: oxirgi 3 ta e'londa ham ball < 80 bo'lgan tashkilotlar */
export function persistentLow(src: Src, orgs: Organization[], limit = 3) {
  const cs = Object.values(src.state.campaigns)
    .filter((c) => c.status !== 'draft')
    .sort((a, b) => b.opensAt.localeCompare(a.opensAt))
    .slice(0, limit);
  return orgs
    .map((org) => ({ org, scores: cs.map((c) => orgQuality(src, c, org.id).score) }))
    .filter((x) => x.scores.every((s) => s !== null && s < 80));
}
