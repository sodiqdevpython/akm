// Mijoz sinxronlashi (faqat brauzer). Ishga tushishda /api/health so'raladi:
//  • backend yo'q (production'da DATABASE_URL berilmagan) — "lokal" rejim: hammasi avvalgidek (localStorage, mijoz
//    demo sessiyasi);
//  • backend bor — "server" rejimi:
//      – asos dunyo serverdagi davr (epoch) bilan qayta quriladi (server bilan bir xil asos);
//      – sessiya serverdan (/api/auth/me), ma'lumotlar qatlami — /api/sync?since=0;
//      – har bir amal darhol (optimistik) bajariladi va navbat bilan POST /api/commands ga yuboriladi; javobdagi
//        o'zgarishlar (server haqiqati) "tasdiqlangan" holatga qo'llanadi, hali yuborilmagan amallar uning ustida qayta
//        bajariladi (rebase);
//      – rad etilsa (400/403/409) — o'zbekcha xabar va to'liq qayta sinxronlash;
//      – boshqa foydalanuvchilar o'zgarishlari: har ~20 s va oyna fokusida /api/sync?since=<versiya>;
//      – do'kon localStorage'ga yozilmaydi (fayllar esa IndexedDB'da qoladi — hali foydalanuvchilar o'rtasida
//        ulashilmaydi, docs/backend.md);
//      – o'qish qamrovi (services/visibility.ts): AKM brauzeri asos dunyoni ham qamrov bilan quradi — boshqa
//        tashkilotlar hisobotlari (va ularning generator parametrlari) do'konga kirmaydi, qiymatlari hisoblanmaydi;
//        server ham /api/sync va amal javoblarida faqat qamrovdagi yozuvlarni yuboradi. Qamrov o'zgarsa (yoki davr —
//        demo tiklandi) — dunyo qaytadan quriladi va to'liq qayta sinxronlanadi.

import { toast } from 'sonner';
import { buildWorld } from './mock/world';
import { dbStore, disablePersistence, emptyDirty, loadWorld, worldState } from './dbStore';
import { runCommand, setCommandSink, setRemoteExecutor, syncDeadlineReminders, type CommandCall } from './api';
import * as drf from './drf';
import { applyChanges, dataOf, type Change, type DataState } from './overlay';
import { clearEvaluationCache } from './evaluation';
import { clearStatsCache } from './stats';
import { readScopeFor, scopeDataState, scopeKey, type ReadScope } from './visibility';
import { useSession } from './session';
import type { Organization, Role, User } from '@/types';

export type BackendMode = 'unknown' | 'local' | 'server';

let mode: BackendMode = 'unknown';
let started: Promise<void> | null = null;

/** Joriy rejim (ishga tushgandan keyin aniq) */
export function backendMode(): BackendMode {
  return mode;
}

export function isServerMode(): boolean {
  return mode === 'server';
}

/** Haqiqiy DRF backend rejimi (NEXT_PUBLIC_AKM_DRF=1): services/drf.ts */
let drfMode = false;
export function isDrfMode(): boolean {
  return drfMode;
}

const POLL_MS = 20_000;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/* ───────────── holat ───────────── */

interface Pending {
  name: string;
  args: unknown[];
  seed: string;
}

let epoch: string | null = null;
/** asos dunyo ma'lumotlari (o'zgarmas) */
let base: DataState | null = null;
/** server tasdiqlagan holat (asos + server o'zgarishlari) */
let confirmed: DataState | null = null;
let version = 0;
/** joriy o'qish qamrovi (AKM); null — cheklovsiz */
let scope: ReadScope | null = null;
let scopeK: string | null = null;
const queue: Pending[] = [];
let pumping = false;
let failures = 0;
let expiredNotified = false;

export interface MeResponse {
  user: Pick<User, 'id' | 'fullName' | 'login' | 'roles' | 'orgId' | 'position'>;
  role: Role | null;
}

/* ───────────── ishga tushish ───────────── */

async function detect(): Promise<{ backend: boolean; epoch?: string }> {
  let serverSaysBackend = false;
  for (let i = 0; i < 5; i++) {
    try {
      const r = await fetch('/api/health', { cache: 'no-store' });
      if (r.status === 404) return { backend: false };
      const j = (await r.json()) as { backend?: boolean; epoch?: string };
      if (j.backend === false) return { backend: false };
      if (j.backend && j.epoch) return { backend: true, epoch: j.epoch };
      serverSaysBackend = Boolean(j.backend);
    } catch {
      // tarmoq xatosi — qayta urinish
    }
    await sleep(400 * (i + 1));
  }
  console.warn('[sync] /api/health javob bermadi — lokal rejim');
  if (serverSaysBackend) {
    setTimeout(() => toast.error("Server ma'lumotlar bazasi bilan aloqa yo'q — o'zgarishlar hozircha faqat shu brauzerda saqlanadi. Sahifani keyinroq yangilang.", { duration: 15_000 }), 500);
  }
  return { backend: false };
}

/**
 * Ilovani ishga tushirish (Providers): sessiya sozlamalarini tiklash, backendni aniqlash, ma'lumotlarni yuklash.
 * Bir marta bajariladi (StrictMode'da ikki marta chaqirilsa ham).
 */
export function startApp(): Promise<void> {
  return (started ??= boot());
}

async function boot() {
  await useSession.persist.rehydrate();
  if (drf.DRF_ENABLED) return bootDrf();
  const h = await detect();
  if (!h.backend || !h.epoch) {
    mode = 'local';
    // lokal rejim: to'liq demo dunyo (brauzer soati bilan), ustiga localStorage'dagi o'zgarishlar
    loadWorld(buildWorld(), { hydrated: false });
    await dbStore.persist.rehydrate();
    syncDeadlineReminders();
    return;
  }
  mode = 'server';
  disablePersistence();
  setCommandSink(enqueue);
  try {
    let me = await fetchMe();
    if (me === 'error') {
      // server javob bermadi — sessiyani o'chirmaymiz; keyinroq yana urinamiz
      toast.error("Server javob bermayapti — sahifani bir ozdan so'ng yangilang", { duration: 10_000 });
      await sleep(3000);
      me = await fetchMe();
      if (me === 'error') me = null;
    }
    // AKM: asos dunyo darhol qamrov bilan (server qamrovi sinxronlashda keladi — farq qilsa qayta quriladi)
    const role = me?.role ?? null;
    rebuildBase(h.epoch, role ? (orgs) => readScopeFor({ role, orgId: me?.user.orgId }, orgs) : null);
    applyMe(me);
    if (me?.role) await fullResync();
  } finally {
    dbStore.setState({ hydrated: true });
  }
  startPolling();
  remindersTick();
}

/** DRF rejimi: demo dunyo qurilmaydi — do'kon backenddan to'ldiriladi; amallar REST orqali serverda bajariladi */
async function bootDrf() {
  mode = 'server';
  drfMode = true;
  disablePersistence();
  setRemoteExecutor({ run: drf.run, background: drf.runInBackground });
  drf.setSessionExpiredHandler(sessionExpired);
  try {
    const me = await drf.fetchMe().catch(() => null);
    if (me?.role) await drf.pullAll(me);
    applyMe(me);
  } catch (e) {
    toast.error((e as Error).message || "Server bilan aloqa yo'q", { duration: 10_000 });
    applyMe(null);
  } finally {
    dbStore.setState({ hydrated: true });
  }
}

/* ───────────── asos dunyo ───────────── */

const rebuildListeners = new Set<() => void>();

/** Dunyo qaytadan qurilganda (davr yoki qamrov o'zgardi, foydalanuvchi chiqdi) — hosila keshlarni tozalash uchun */
export function onWorldRebuild(fn: () => void): () => void {
  rebuildListeners.add(fn);
  return () => rebuildListeners.delete(fn);
}

/**
 * Asos dunyoni davr (epoch) bo'yicha quradi va qamrovga keltiradi: AKM uchun boshqa tashkilotlar hisobotlari,
 * generator parametrlari, bildirishnoma va moderatsiya so'rovlari tashlanadi (qiymatlar dangasa — hisoblanmaydi).
 * Oldingi foydalanuvchi/davrdan qolgan hosila keshlar (baholash, yig'indilar, natijalar) tozalanadi.
 */
function rebuildBase(ep: string, sc: ReadScope | null | ((orgs: Record<string, Organization>) => ReadScope | null)) {
  epoch = ep;
  // buildWorld shablonlarni qayta ro'yxatga oladi — generator qiymatlari keshi ham tozalanadi
  const w = buildWorld(new Date(ep));
  const ws = worldState(w);
  const resolved = typeof sc === 'function' ? sc(ws.orgs) : sc;
  clearEvaluationCache();
  clearStatsCache();
  rebuildListeners.forEach((fn) => fn());
  dbStore.setState({ ...scopeDataState(ws, resolved), dirty: emptyDirty(), hydrated: dbStore.getState().hydrated });
  scope = resolved;
  scopeK = scopeKey(resolved);
  base = dataOf(dbStore.getState());
  confirmed = base;
  setVersion(0);
}

/** Chiqish / sessiya tugashi: oldingi foydalanuvchi ma'lumotlari xotirada qolmasin — toza asos dunyo */
export function resetToBase() {
  if (drfMode) return drf.clear();
  if (mode !== 'server' || !epoch) return;
  queue.length = 0;
  rebuildBase(epoch, null);
}

/* ───────────── versiya (natijalar so'rovlari uchun) ───────────── */

const versionListeners = new Set<() => void>();

function setVersion(v: number) {
  if (v === version) return;
  version = v;
  versionListeners.forEach((fn) => fn());
}

/** Tasdiqlangan (server) ma'lumot versiyasi */
export function syncVersion(): number {
  return version;
}

export function subscribeSyncVersion(fn: () => void): () => void {
  versionListeners.add(fn);
  return () => versionListeners.delete(fn);
}

/** Joriy o'qish qamrovi (AKM) — null: cheklovsiz yoki lokal rejim */
export function readScope(): ReadScope | null {
  return scope;
}

/* ───────────── sessiya ───────────── */

/**
 * Joriy sessiya. null — haqiqatan tizimga kirilmagan (401). 'error' — server vaqtincha javob bermadi
 * (sovuq ishga tushish, 5xx, tarmoq): bunda foydalanuvchini chiqarib yubormaymiz.
 */
export async function fetchMe(): Promise<MeResponse | null | 'error'> {
  for (let i = 0; i < 4; i++) {
    try {
      const r = await fetch('/api/auth/me', { cache: 'no-store' });
      if (r.status === 401) return null;
      if (r.ok) return (await r.json()) as MeResponse;
    } catch {
      // tarmoq xatosi — qayta urinish
    }
    await sleep(500 * (i + 1));
  }
  return 'error';
}

/** Server sessiyasini mijoz sessiya do'koniga ko'chiradi (mijoz endi hokim emas) */
export function applyMe(me: MeResponse | null) {
  expiredNotified = false;
  useSession.setState({ userId: me?.user.id ?? null, role: me?.role ?? null });
}

/** Kirish/rol tanlash/almashtirishdan keyin: ma'lumotlarni yangilash va eslatmalar */
export async function afterAuth(me: MeResponse | null) {
  if (drfMode) {
    if (me?.role) await drf.pullAll(me as drf.DrfMe);
    applyMe(me);
    return;
  }
  // avval ma'lumotlar, keyin sessiya — sahifa (login → bosh sahifa) asos dunyoni bir lahza ko'rsatmasin
  if (mode === 'server' && me?.role) await fullResync();
  applyMe(me);
  if (mode === 'server' && me?.role) remindersTick();
}

function sessionExpired() {
  queue.length = 0;
  if (!expiredNotified) {
    expiredNotified = true;
    toast.error('Sessiya muddati tugadi — qayta kiring');
  }
  useSession.setState({ userId: null, role: null });
  resetToBase();
}

/* ───────────── amallar navbati ───────────── */

function enqueue(call: CommandCall) {
  queue.push({ name: call.name, args: structuredClone(call.args), seed: call.seed });
  void pump();
}

/** Navbatdagi amallar yuborilishini kutadi (chiqish/foydalanuvchi almashtirishdan oldin) */
export async function flushQueue(timeoutMs = 5000) {
  const until = Date.now() + timeoutMs;
  while ((queue.length || pumping) && Date.now() < until) await sleep(50);
}

function encodeArgs(args: unknown[]): { args: unknown[]; undef: number[] } {
  const undef: number[] = [];
  const out = args.map((a, i) => {
    if (a === undefined) {
      undef.push(i);
      return null;
    }
    return a;
  });
  return { args: out, undef };
}

type SendResult = { kind: 'ok'; version: number; changes: Change[] } | { kind: 'reject'; message: string } | { kind: 'auth' } | { kind: 'retry' };

async function send(p: Pending): Promise<SendResult> {
  const { args, undef } = encodeArgs(p.args);
  let r: Response;
  try {
    r = await fetch('/api/commands', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ name: p.name, args, undef, seed: p.seed, baseVersion: version }),
    });
  } catch {
    return { kind: 'retry' };
  }
  if (r.status === 401) return { kind: 'auth' };
  let body: { ok?: boolean; version?: number; changes?: Change[]; error?: string } = {};
  try {
    body = await r.json();
  } catch {
    // bo'sh javob
  }
  if (r.ok && body.ok) return { kind: 'ok', version: body.version ?? version, changes: body.changes ?? [] };
  if (r.status === 400 || r.status === 403 || r.status === 409 || r.status === 413) {
    return { kind: 'reject', message: body.error ?? "Amal server tomonidan rad etildi" };
  }
  return { kind: 'retry' };
}

async function pump() {
  if (pumping) return;
  pumping = true;
  try {
    while (queue.length) {
      const p = queue[0];
      const res = await send(p);
      if (res.kind === 'ok') {
        queue.shift();
        if (failures >= 3) toast.success("Server bilan aloqa tiklandi — o'zgarishlar saqlandi");
        failures = 0;
        applyServer(res.changes, res.version);
        rebase();
      } else if (res.kind === 'reject') {
        queue.shift();
        failures = 0;
        toast.error(res.message, { duration: 8000 });
        rebase();
        await fullResync();
      } else if (res.kind === 'auth') {
        sessionExpired();
        break;
      } else {
        failures++;
        if (failures === 3) toast.error("Server bilan aloqa yo'q — o'zgarishlar hali saqlanmadi, qayta urinilmoqda", { duration: 10_000 });
        await sleep(Math.min(30_000, 1000 * 2 ** Math.min(failures, 5)));
      }
    }
  } finally {
    pumping = false;
  }
}

function applyServer(changes: Change[], v: number) {
  if (!confirmed) return;
  if (changes.length) confirmed = applyChanges(confirmed, changes);
  if (v > version) setVersion(v);
}

/** Ko'rinadigan holat = tasdiqlangan holat + hali tasdiqlanmagan amallar (o'sha seed bilan qayta bajariladi) */
function rebase() {
  if (!confirmed) return;
  const cur = dbStore.getState();
  const same = (Object.keys(confirmed) as (keyof DataState)[]).every((k) => cur[k] === confirmed![k]);
  if (!same) dbStore.setState({ ...confirmed });
  for (const p of queue) {
    try {
      runCommand(p.name, structuredClone(p.args), { seed: p.seed });
    } catch {
      // yangi server holatida amal endi bajarilmaydi — server ham rad etadi (xabar o'shanda)
    }
  }
}

/* ───────────── server o'zgarishlarini olish ───────────── */

interface SyncBody {
  version: number;
  epoch: string;
  changes: Change[];
  /** o'qish qamrovi (AKM); null/yo'q — cheklovsiz */
  scope?: ReadScope | null;
  reset?: boolean;
}

async function fetchSync(since: number, background: boolean): Promise<SyncBody | 'auth' | null> {
  try {
    const r = await fetch(`/api/sync?since=${since}`, { cache: 'no-store', headers: background ? { 'x-akm-background': '1' } : {} });
    if (r.status === 401) return 'auth';
    if (!r.ok) return null;
    return (await r.json()) as SyncBody;
  } catch {
    return null;
  }
}

/** To'liq qayta sinxronlash: asos dunyo + serverdagi barcha o'zgarishlar */
export async function fullResync() {
  if (drfMode) return;
  if (mode !== 'server') return;
  const j = await fetchSync(0, false);
  if (j === 'auth') return sessionExpired();
  if (!j) return;
  const epochChanged = epoch !== null && j.epoch !== epoch;
  const sc = j.scope ?? null;
  if (epochChanged || !base || scopeKey(sc) !== scopeK) rebuildBase(j.epoch, sc);
  confirmed = applyChanges(base!, j.changes);
  setVersion(j.version);
  rebase();
  // davr o'zgardi — boshqaruvchi demo ma'lumotlarini tiklagan (yoki baza qayta yaratilgan)
  if (epochChanged) toast.success("Demo ma'lumotlar yangilandi", { duration: 8000 });
}

let pulling = false;
async function pull(background: boolean) {
  if (drfMode || mode !== 'server' || pulling || pumping || queue.length || !confirmed) return;
  const s = useSession.getState();
  if (!s.userId || !s.role) return;
  pulling = true;
  try {
    const j = await fetchSync(version, background);
    if (j === 'auth') return sessionExpired();
    if (!j) return;
    // davr yoki qamrov o'zgargan — eski yozuvlar (masalan, boshqa hududga ko'chgan tuman) qolib ketmasin
    if (j.reset || j.epoch !== epoch || scopeKey(j.scope ?? null) !== scopeK) return void (await fullResync());
    if (j.version <= version) return;
    applyServer(j.changes, j.version);
    rebase();
  } finally {
    pulling = false;
  }
}

let polling = false;
function startPolling() {
  if (polling || typeof window === 'undefined') return;
  polling = true;
  // ko'rinib turgan oynada har ~20 s, yashirin (fon) oynada — har ~60 s
  let tick = 0;
  setInterval(() => {
    tick++;
    if (document.visibilityState === 'visible' || tick % 3 === 0) void pull(true);
  }, POLL_MS);
  window.addEventListener('focus', () => void pull(false));
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') void pull(true);
  });
}

/** Muddat eslatmalari: lokal rejimda — har doim; server rejimida — faqat kirgan (rol tanlangan) foydalanuvchida */
export function remindersTick() {
  if (mode === 'unknown' || drfMode) return;
  if (mode === 'server') {
    const s = useSession.getState();
    if (!s.userId || !s.role) return;
  }
  syncDeadlineReminders();
}

/* ───────────── demo tiklash (server rejimi, boshqaruvchi) ───────────── */

/** Serverdagi demo ma'lumotlarini tiklaydi: barcha foydalanuvchilar ma'lumotlari, yangi davr; keyin to'liq sinxronlash */
export async function resetServerDemo(): Promise<void> {
  if (mode !== 'server') throw new Error('Server rejimi emas');
  await flushQueue();
  let r: Response;
  try {
    r = await fetch('/api/admin/reset-demo', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{}' });
  } catch {
    throw new Error("Server bilan aloqa yo'q — qayta urinib ko'ring");
  }
  const j = (await r.json().catch(() => ({}))) as { ok?: boolean; error?: string };
  if (r.status === 401) {
    sessionExpired();
    throw new Error('Sessiya muddati tugagan — qayta kiring');
  }
  if (!r.ok || !j.ok) throw new Error(j.error ?? "Demo ma'lumotlarini tiklab bo'lmadi");
  await fullResync();
}
