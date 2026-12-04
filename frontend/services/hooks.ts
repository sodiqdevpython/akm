'use client';

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { useShallow } from 'zustand/react/shallow';
import type { Campaign, Organization, ReportTemplate, Role } from '@/types';
import { evaluate, orgCampaignResult, type Evaluation, type MaterializedValues, type OrgCampaignResult } from './evaluation';
import { runSliced } from './analytics';
import { sourceFrom, useDb } from './store';
import { useSession } from './session';
import { isDrfMode, isServerMode, onWorldRebuild, subscribeSyncVersion, syncVersion } from './sync';
import type { RegionCampaignResults } from './regionResults';
import type { SubmissionRecord } from './mock/world';

export function useHydrated(): boolean {
  const a = useDb((s) => s.hydrated);
  const b = useSession((s) => s.hydrated);
  return a && b;
}

export function useSource() {
  const [a, b, c, d, e, f] = useDb(useShallow((s) => [s.submissions, s.campaigns, s.templates, s.orgs, s.settings, s.genOrgs] as const));
  return useMemo(() => sourceFrom({ ...useDb.getState(), submissions: a, campaigns: b, templates: c, orgs: d, settings: e, genOrgs: f }), [a, b, c, d, e, f]);
}

export function useCurrentUser() {
  const userId = useSession((s) => s.userId);
  const users = useDb((s) => s.users);
  return useMemo(() => users.find((u) => u.id === userId) ?? null, [users, userId]);
}

export function useRole(): Role | null {
  return useSession((s) => s.role);
}

export function useOrg(id: string | null | undefined): Organization | null {
  return useDb((s) => (id ? s.orgs[id] ?? null : null));
}

export function useCurrentOrg(): Organization | null {
  const user = useCurrentUser();
  return useOrg(user?.orgId);
}

export function useOrgs(): Organization[] {
  const orgs = useDb((s) => s.orgs);
  return useMemo(() => Object.values(orgs), [orgs]);
}

export function useRegions() {
  return useDb((s) => s.regions);
}

export function useTemplates(): ReportTemplate[] {
  const t = useDb((s) => s.templates);
  return useMemo(() => Object.values(t), [t]);
}

export function useTemplate(id: string | null | undefined) {
  return useDb((s) => (id ? s.templates[id] ?? null : null));
}

export function useCampaigns(): Campaign[] {
  const c = useDb((s) => s.campaigns);
  return useMemo(() => Object.values(c).sort((a, b) => b.opensAt.localeCompare(a.opensAt)), [c]);
}

export function useCampaign(id: string | null | undefined) {
  return useDb((s) => (id ? s.campaigns[id] ?? null : null));
}

/** Eng so'nggi e'lon qilingan (faol) e'lon */
export function useActiveCampaign(): Campaign | null {
  const all = useCampaigns();
  return useMemo(() => {
    const pub = all.filter((c) => c.status === 'published').sort((a, b) => a.deadline.localeCompare(b.deadline));
    return pub[0] ?? all.find((c) => c.status === 'closed') ?? null;
  }, [all]);
}

/** Tashkilot qamrovidagi faol (e'lon qilingan) e'lonlar — muddati yaqinlari birinchi */
export function useOrgActiveCampaigns(orgId: string | null | undefined): Campaign[] {
  const all = useCampaigns();
  const src = useSource();
  return useMemo(() => {
    if (!orgId) return [];
    const open = (c: Campaign) => src.orgSubmissions(c.id, orgId).some((s) => ['not_started', 'draft', 'returned'].includes(s.status));
    return all
      .filter((c) => c.status === 'published' && src.orgSubmissions(c.id, orgId).length > 0)
      .sort((a, b) => Number(open(b)) - Number(open(a)) || a.deadline.localeCompare(b.deadline));
  }, [all, src, orgId]);
}

/** Asosiy faol e'lon: yopilmagan ishlari bor, muddati eng yaqin; bo'lmasa — oxirgi yopilgan */
export function useOrgActiveCampaign(orgId: string | null | undefined): Campaign | null {
  const active = useOrgActiveCampaigns(orgId);
  const all = useCampaigns();
  const src = useSource();
  return useMemo(() => {
    if (!orgId) return null;
    return active[0] ?? all.find((c) => src.orgSubmissions(c.id, orgId).length > 0) ?? null;
  }, [active, all, src, orgId]);
}

export function useSubmission(id: string | null | undefined): SubmissionRecord | null {
  return useDb((s) => (id ? s.submissions[id] ?? null : null));
}

export function useOrgSubmissions(campaignId: string | null | undefined, orgId: string | null | undefined): SubmissionRecord[] {
  const src = useSource();
  return useMemo(() => {
    if (!campaignId || !orgId) return [];
    const order = ['J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J7', 'J8', 'J9', 'J10', 'IR'];
    return src
      .orgSubmissions(campaignId, orgId)
      .slice()
      .sort((a, b) => {
        const ca = src.template(a.templateId)?.code ?? '';
        const cb = src.template(b.templateId)?.code ?? '';
        const ia = order.indexOf(ca);
        const ib = order.indexOf(cb);
        return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || ca.localeCompare(cb);
      });
  }, [src, campaignId, orgId]);
}

export function useAllOrgSubmissions(orgId: string | null | undefined): SubmissionRecord[] {
  const subs = useDb((s) => s.submissions);
  return useMemo(() => (orgId ? Object.values(subs).filter((s) => s.orgId === orgId) : []), [subs, orgId]);
}

export function useMaterialized(sub: SubmissionRecord | null): MaterializedValues | null {
  const src = useSource();
  return useMemo(() => (sub ? src.materialize(sub) : null), [src, sub]);
}

export function useEvaluation(subId: string | null | undefined, override?: MaterializedValues | null): Evaluation | null {
  const src = useSource();
  return useMemo(() => (subId ? evaluate(src, subId, override ?? undefined) : null), [src, subId, override]);
}

/* ───────────── e'lon natijalari (bosqichma-bosqich hisoblanadi) ───────────── */

type ResultsState = { results: Map<string, OrgCampaignResult>; done: number; total: number };
const resultsCache = new Map<string, ResultsState>();
const listeners = new Set<() => void>();
/** hozir hisoblanayotgan kalitlar (har biri o'z zanjiri bilan) */
const runningKeys = new Set<string>();
/** har bir kalit uchun zanjir avlodi — eski zanjir o'zini to'xtatadi */
const generations = new Map<string, number>();
const MAX_RESULT_SETS = 8;

/** Kalit: e'lon | tashkilotlar ro'yxati xeshi | do'kon reviziyasi */
function idsHash(ids: string[]): string {
  let h = 5381;
  for (const id of ids) for (let i = 0; i < id.length; i++) h = ((h << 5) + h + id.charCodeAt(i)) | 0;
  return `${ids.length}:${(h >>> 0).toString(36)}`;
}

function runResults(key: string, campaignId: string, orgIds: string[]) {
  if (runningKeys.has(key) && resultsCache.has(key)) return;
  const gen = (generations.get(key) ?? 0) + 1;
  generations.set(key, gen);
  const prefix = key.slice(0, key.lastIndexOf('|') + 1);
  // shu e'lon/ro'yxat uchun eskirgan (oldingi reviziya) hisoblar to'xtatiladi; TAYYOR eski natija esa yangisi tugaguncha
  // qoladi (staleResults) — ma'lumot yangilanganda sahifa skeleton'ga qaytib «o'chib-yonmasin»
  for (const k of [...resultsCache.keys()]) {
    if (k === key || !k.startsWith(prefix)) continue;
    const old = resultsCache.get(k)!;
    generations.set(k, (generations.get(k) ?? 0) + 1);
    runningKeys.delete(k);
    if (old.done < old.total) resultsCache.delete(k);
  }
  const prev = resultsCache.get(key);
  const state: ResultsState = prev ? { ...prev, results: new Map(prev.results) } : { results: new Map(), done: 0, total: orgIds.length };
  resultsCache.delete(key);
  resultsCache.set(key, state);
  // LRU: eng eski to'plamlar chiqariladi
  for (const k of resultsCache.keys()) {
    if (resultsCache.size <= MAX_RESULT_SETS) break;
    if (k !== key) resultsCache.delete(k);
  }
  const src = sourceFrom(useDb.getState());
  runningKeys.add(key);
  let i = state.done;
  const step = () => {
    // to'plam chiqarib yuborilgan bo'lsa — to'xtaymiz (keyingi so'rovda qaytadan boshlanadi)
    if (generations.get(key) !== gen) return;
    if (!resultsCache.has(key)) {
      runningKeys.delete(key);
      return;
    }
    const end = Math.min(orgIds.length, i + 12);
    for (; i < end; i++) {
      const r = orgCampaignResult(src, campaignId, orgIds[i]);
      if (r) state.results.set(orgIds[i], r);
    }
    resultsCache.set(key, { ...state, results: new Map(state.results), done: i });
    if (i >= orgIds.length) {
      runningKeys.delete(key);
      // yangi natija tayyor — shu e'lon/ro'yxatning eski (vaqtincha ko'rsatilgan) natijalari endi kerak emas
      for (const k of [...resultsCache.keys()]) if (k !== key && k.startsWith(prefix)) resultsCache.delete(k);
    }
    listeners.forEach((l) => l());
    if (i < orgIds.length) setTimeout(step, 0);
  };
  setTimeout(step, 0);
}

/**
 * Ko'rsatiladigan natija: shu kalit tayyor bo'lsa — o'zi; hali hisoblanayotgan bo'lsa — shu e'lon/ro'yxatning oxirgi
 * tayyor natijasi (stale-while-revalidate), u ham bo'lmasa — yarim tayyor joriy natija. Har safar keshdagi obyektning
 * o'zi qaytadi (useSyncExternalStore uchun barqaror qiymat).
 */
function pickResults(key: string): ResultsState | undefined {
  const cur = resultsCache.get(key);
  if (cur && cur.done >= cur.total) return cur;
  const prefix = key.slice(0, key.lastIndexOf('|') + 1);
  let stale: ResultsState | undefined;
  for (const [k, v] of resultsCache) if (k !== key && k.startsWith(prefix) && v.done >= v.total) stale = v;
  return stale ?? cur;
}

/**
 * Barcha tashkilotlar bo'yicha e'lon natijalari. 203 ta tashkilot uchun ~1 s —
 * UI bloklanmasligi uchun bo'laklab hisoblanadi, progress qaytariladi.
 */
export function useCampaignResults(campaignId: string | null | undefined, orgIds?: string[]) {
  const src = useSource();
  const orgs = useDb((s) => s.orgs);
  const ids = useMemo(
    () => orgIds ?? Object.values(orgs).filter((o) => o.level !== 'national' && o.status === 'active').map((o) => o.id),
    [orgIds, orgs],
  );
  const key = campaignId ? `${campaignId}|${idsHash(ids)}|${revOf(src)}` : '';
  const snapshot = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => (key ? pickResults(key) : undefined),
    () => undefined,
  );
  useEffect(() => {
    if (!campaignId || !key) return;
    const cur = resultsCache.get(key);
    // yo'q yoki yarim qolgan (boshqa sahifa hisobni to'xtatgan) — davom ettiriladi
    if (!cur || cur.done < cur.total) runResults(key, campaignId, ids);
  }, [key, campaignId, ids]);
  return {
    results: snapshot?.results ?? new Map<string, OrgCampaignResult>(),
    progress: snapshot ? snapshot.done / Math.max(1, snapshot.total) : 0,
    ready: Boolean(snapshot && snapshot.done >= snapshot.total),
  };
}

/* ───────────── hudud natijalari serverdan (server rejimi, AKM) ───────────── */

// Server rejimida AKM brauzerida boshqa tashkilotlar hisobotlari yo'q — "Hududdagi o'rin" va "Hudud o'rtachasi"
// serverda hisoblanadi (GET /api/akm/results). Kesh: e'lon → oxirgi javob (versiya bilan); ma'lumot versiyasi
// o'zgarsa qayta so'raladi (eski natija yangisi kelguncha ko'rinib turadi).

interface RemoteEntry {
  version: number;
  data: RegionCampaignResults | null;
}
const remote = new Map<string, RemoteEntry>();
const remoteListeners = new Set<() => void>();
let remoteInflight: string | null = null;
let remoteSnapshot = new Map<string, RemoteEntry>();

onWorldRebuild(() => {
  resultsCache.clear();
  remote.clear();
  remoteSnapshot = new Map();
  remoteListeners.forEach((l) => l());
});

async function fetchRemote(ids: string[], version: number) {
  const key = `${version}|${ids.join(',')}`;
  if (remoteInflight === key) return;
  remoteInflight = key;
  try {
    if (isDrfMode()) {
      // haqiqiy backend: hudud natijalari analitika endpointidan (faqat yig'ma natija, qiymatlarsiz)
      for (const id of ids) {
        const r = await fetch(`/drf/analytics/campaigns/${Number(id)}/results`, { cache: 'no-store', headers: { 'x-akm-background': '1' } });
        if (!r.ok) {
          remote.set(id, { version, data: null });
          continue;
        }
        const j = (await r.json()) as { results: Record<string, unknown>[] };
        const orgs = j.results.map((o) => ({
          orgId: String(o.orgId),
          name: String(o.name),
          shortName: String(o.shortName),
          level: o.level as RegionCampaignResults['orgs'][number]['level'],
          score: (o.score as number | null) ?? null,
          completeness: Number(o.completeness),
          onTimeShare: Number(o.submitted) ? Number(o.onTimeShare) : null,
          submitted: Number(o.submitted),
          total: Number(o.total),
          statusCounts: o.statusCounts as RegionCampaignResults['orgs'][number]['statusCounts'],
          rank: (o.regionRank as number | null) ?? null,
        }));
        const scored = orgs.filter((o) => o.score !== null);
        remote.set(id, {
          version,
          data: {
            campaignId: id,
            regionId: String(j.results[0]?.regionId ?? ''),
            orgs,
            ranked: scored.length,
            avg: scored.length ? Math.round((scored.reduce((a, o) => a + (o.score ?? 0), 0) / scored.length) * 10) / 10 : null,
          },
        });
      }
      remoteSnapshot = new Map(remote);
      remoteListeners.forEach((l) => l());
      return;
    }
    const r = await fetch(`/api/akm/results?campaigns=${encodeURIComponent(ids.join(','))}`, { cache: 'no-store', headers: { 'x-akm-background': '1' } });
    if (!r.ok) return;
    const j = (await r.json()) as { version: number; results: Record<string, RegionCampaignResults | null> };
    for (const id of ids) if (id in j.results) remote.set(id, { version: Math.max(version, j.version), data: j.results[id] });
    remoteSnapshot = new Map(remote);
    remoteListeners.forEach((l) => l());
  } catch {
    // tarmoq xatosi — keyingi versiyada qayta urinamiz
  } finally {
    if (remoteInflight === key) remoteInflight = null;
  }
}

/**
 * Hudud bo'yicha e'lon natijalari (server rejimida, AKM uchun). `enabled = false` (lokal rejim) — hech narsa so'ralmaydi.
 * Qaytaradi: e'lon → natija (yoki null — e'lon topilmadi), `ready` — barcha so'ralgan e'lonlar kelgan.
 */
export function useRegionResults(campaignIds: (string | null | undefined)[], enabled: boolean) {
  const idsKey = [...new Set(campaignIds.filter((x): x is string => Boolean(x)))].sort().join(',');
  const ids = useMemo(() => (idsKey ? idsKey.split(',') : []), [idsKey]);
  const on = enabled && isServerMode() && ids.length > 0;
  const version = useSyncExternalStore(subscribeSyncVersion, syncVersion, () => 0);
  const snap = useSyncExternalStore(
    (cb) => {
      remoteListeners.add(cb);
      return () => remoteListeners.delete(cb);
    },
    () => remoteSnapshot,
    () => remoteSnapshot,
  );
  useEffect(() => {
    if (!on) return;
    const stale = ids.filter((id) => (remote.get(id)?.version ?? -1) < version);
    if (!stale.length) return;
    // versiya tez-tez oshsa (bir nechta amal ketma-ket) — bitta so'rov
    const t = setTimeout(() => void fetchRemote(stale, version), 150);
    return () => clearTimeout(t);
  }, [on, ids, version]);
  return useMemo(() => {
    const results = new Map<string, RegionCampaignResults | null>();
    for (const id of ids) if (snap.has(id)) results.set(id, snap.get(id)!.data);
    return { results, ready: on && ids.every((id) => snap.has(id)) };
  }, [snap, ids, on]);
}

const revs = new WeakMap<object, number>();
let revCounter = 0;
function revOf(obj: object): number {
  let r = revs.get(obj);
  if (r === undefined) {
    r = ++revCounter;
    revs.set(obj, r);
  }
  return r;
}

/**
 * Ilgari mock tarmoq kechikishini taqlid qilardi (350 ms skeleton). Ma'lumot mahalliy do'konda darhol tayyor —
 * sun'iy kechikish olib tashlandi; API mos qolishi uchun hook saqlanadi va doim `false` qaytaradi.
 */
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function useSimulatedLoading(_ms = 350): boolean {
  return false;
}

export function useNow(intervalMs = 60_000): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

/** Bo'sh vaqt rejalashtiruvchisi: requestIdleCallback (Safari'da yo'q — setTimeout) */
function scheduleIdle(cb: () => void): () => void {
  if (typeof window !== 'undefined' && typeof window.requestIdleCallback === 'function') {
    const id = window.requestIdleCallback(cb, { timeout: 120 });
    return () => window.cancelIdleCallback(id);
  }
  const id = setTimeout(cb, 0);
  return () => clearTimeout(id);
}

/** Bitta bo'lak uchun vaqt byudjeti: 50 ms "uzun vazifa" chegarasidan past, kiritish va chizishga joy qoladi */
const SLICE_MS = 32;

/**
 * Og'ir hisobni renderdan tashqariga, bo'laklab bajaradi (UI avval skeleton ko'rsatadi).
 * fn analitika funksiyalarini chaqirsa (services/analytics), ular byudjet tugaganda to'xtaydi va keyingi bo'sh
 * vaqtda davom etadi (tayyor qismlar keshdan) — asosiy oqim uzoq bloklanmaydi. deps o'zgarsa qayta hisoblanadi.
 */
export function useDeferred<T>(fn: () => T, deps: unknown[]): { value: T | null; loading: boolean } {
  const [state, setState] = useState<{ key: string; value: T | null }>({ key: '', value: null });
  // deps kaliti: obyektlar identifikatori bo'yicha, primitivlar qiymati bo'yicha
  const key = deps.map(depKey).join('|');
  const fnRef = useRef(fn);
  useEffect(() => {
    fnRef.current = fn;
  });
  useEffect(() => {
    let alive = true;
    let cancel = () => {};
    const step = () => {
      if (!alive) return;
      const r = runSliced(() => fnRef.current(), SLICE_MS);
      if (!alive) return;
      if (r.done) setState({ key, value: r.value });
      else cancel = scheduleIdle(step);
    };
    cancel = scheduleIdle(step);
    return () => {
      alive = false;
      cancel();
    };
  }, [key]);
  return { value: state.value, loading: state.key !== key };
}

const depIds = new WeakMap<object, number>();
let depCounter = 0;
function depKey(d: unknown): string {
  if (d !== null && (typeof d === 'object' || typeof d === 'function')) {
    let id = depIds.get(d as object);
    if (id === undefined) {
      id = ++depCounter;
      depIds.set(d as object, id);
    }
    return `#${id}`;
  }
  return String(d);
}
