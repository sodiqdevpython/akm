// Ma'lumotlar do'koni yadrosi (React'siz, zustand/vanilla) — brauzerda ham, serverda ham ishlaydi.
// Asos — deterministik mock dunyo, ustiga o'zgartirilgan yozuvlar. React uchun bog'lama (useDb) va brauzerga xos
// qismlar (toast, IndexedDB fayllari, demo tiklash) — services/store.ts.
//
// Saqlash qatlami (Y22, faqat "lokal" rejimda — backend yo'q bo'lsa):
//  • yozish kechiktiriladi (~300 ms, sahifa yopilishi/yashirilishida darhol) — avtosaqlash har tugmada butun bazani
//    JSON'ga aylantirmaydi; ko'p yozuvli amallar batch() bilan bitta setState'ga yig'iladi;
//  • fayllar (suratlar, biriktirmalar) IndexedDB'da (services/fileStore), do'konda faqat `idb:<id>` havola;
//  • joy tugasa (QuotaExceededError) — tushunarli o'zbekcha xabar, o'zgarish xotirada qoladi va keyingi yozishda
//    qayta urinib ko'riladi;
//  • tiklangan ma'lumot sxema bo'yicha tekshiriladi: buzilgan bo'lsa — toza demo dunyo + ogohlantirish.
// Backend rejimida (server — haqiqat manbai) localStorage'ga yozish o'chiriladi: disablePersistence().

import { createStore } from 'zustand/vanilla';
import { persist, type PersistStorage, type StorageValue } from 'zustand/middleware';
import { z } from '@/lib/zod';
import type {
  AppNotification,
  Campaign,
  ModerationRequest,
  Organization,
  Region,
  ReportTemplate,
  ScoringSettings,
  User,
} from '@/types';
import type { SubmissionRecord, World } from './mock/world';
import { registerTemplates, type GenOrg } from './mock/values';
import { buildIndexes, createSource, type Indexes, type SourceState } from './source';
import { STORAGE_FULL_MESSAGE, isQuotaError } from './fileRefs';

export interface Dirty {
  submissions: Record<string, true>;
  templates: Record<string, true>;
  campaigns: Record<string, true>;
  orgs: Record<string, true>;
  settings: boolean;
}

export type DirtyKind = Exclude<keyof Dirty, 'settings'>;

export interface DbState extends SourceState {
  now: string;
  regions: Region[];
  users: User[];
  notifications: AppNotification[];
  moderation: ModerationRequest[];
  dirty: Dirty;
  hydrated: boolean;
}

export function emptyDirty(): Dirty {
  return { submissions: {}, templates: {}, campaigns: {}, orgs: {}, settings: false };
}

/** Dunyodan do'kon holati (ma'lumot qismi) */
export function worldState(w: World): Omit<DbState, 'dirty' | 'hydrated'> {
  return {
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
  };
}

function initialState(): DbState {
  // Dunyo modul yuklanishida qurilmaydi — na serverda (SSR — skeleton; API serveri loadWorld() bilan o'zi yuklaydi),
  // na brauzerda: rejim startApp()'da aniqlanadi (lokal — to'liq demo dunyo, server — foydalanuvchi qamrovidagi dunyo).
  // zustand dastlabki holatni getInitialState() uchun umrbod saqlaydi — AKM brauzeri xotirasida boshqa tashkilotlar
  // hisobotlari qolib ketmasligi uchun bu yerda bo'sh skeleton. Sahifalar gidratatsiyagacha (hydrated) skeleton ko'rsatadi.
  return {
    now: new Date().toISOString(),
    regions: [],
    users: [],
    notifications: [],
    moderation: [],
    templates: {},
    campaigns: {},
    submissions: {},
    orgs: {},
    genOrgs: {},
    settings: undefined as unknown as ScoringSettings,
    dirty: emptyDirty(),
    hydrated: false,
  };
}

interface Persisted {
  submissions: Record<string, SubmissionRecord>;
  templates: Record<string, ReportTemplate>;
  campaigns: Record<string, Campaign>;
  orgs: Record<string, Organization>;
  genOrgs: Record<string, GenOrg>;
  settings?: ScoringSettings;
  notifications: AppNotification[];
  moderation: ModerationRequest[];
  dirty: Dirty;
}

export function pickKeys<T>(rec: Record<string, T>, keys: Record<string, true>): Record<string, T> {
  const out: Record<string, T> = {};
  for (const k of Object.keys(keys)) if (rec[k]) out[k] = rec[k];
  return out;
}

/* ───────────── bildirishnomalar chegarasi ───────────── */

/** Har bir auditoriya (rol + tashkilot) uchun saqlanadigan eng so'nggi bildirishnomalar soni */
export const NOTIFICATIONS_PER_AUDIENCE = 300;

/** Ro'yxat eng yangisidan boshlanadi (notify boshiga qo'shadi) — har auditoriyadan eng yangi N tasi qoladi */
export function capNotifications(list: AppNotification[], perAudience = NOTIFICATIONS_PER_AUDIENCE): AppNotification[] {
  const counts = new Map<string, number>();
  let dropped = false;
  const out: AppNotification[] = [];
  for (const n of list) {
    const k = `${n.userRole}|${n.orgId ?? ''}`;
    const c = counts.get(k) ?? 0;
    if (c >= perAudience) {
      dropped = true;
      continue;
    }
    counts.set(k, c + 1);
    out.push(n);
  }
  return dropped ? out : list;
}

/* ───────────── hisobotlarni ixcham saqlash ───────────── */

// E'lon qilinganda yaratiladigan "boshlanmagan" hisobotlar asosan bo'sh maydonlardan iborat — saqlashda tashlab
// yuboriladi va tiklashda qayta to'ldiriladi (2000 hisobotli e'lon: ~660 KB → ~1/3).
const SUB_LIST_FIELDS = ['comments', 'attachments', 'findings', 'justifications', 'history', 'versions'] as const;
const DEFAULT_SCORE_JSON = JSON.stringify({ base: 100, deductions: [], emptyRequired: { count: 0, penalty: 0 }, blockers: 0, total: 100 });

/** Saqlash uchun ixcham ko'rinish: bo'sh ro'yxatlar, standart ball va (yozuv kaliti bilan bir xil) id tashlanadi */
export function compactSubmission(s: SubmissionRecord): Partial<SubmissionRecord> {
  const out: Record<string, unknown> = { ...s };
  delete out.id;
  for (const k of SUB_LIST_FIELDS) if (Array.isArray(out[k]) && !(out[k] as unknown[]).length) delete out[k];
  if (s.values && !Object.keys(s.values).length) delete out.values;
  if (s.returnCount === 0) delete out.returnCount;
  if (s.score && JSON.stringify(s.score) === DEFAULT_SCORE_JSON) delete out.score;
  return out as Partial<SubmissionRecord>;
}

export function expandSubmission(s: Partial<SubmissionRecord>, id?: string): SubmissionRecord {
  return {
    ...(id !== undefined && { id }),
    values: {},
    comments: [],
    attachments: [],
    findings: [],
    justifications: [],
    history: [],
    versions: [],
    returnCount: 0,
    score: JSON.parse(DEFAULT_SCORE_JSON),
    ...s,
  } as SubmissionRecord;
}

/* ───────────── tiklangan ma'lumot sxemasi ───────────── */

// Faqat ilova tayanadigan asosiy maydonlar tekshiriladi (qolganlari erkin) — to'g'ri, lekin eski versiyadagi
// ma'lumot rad etilmasligi uchun. Maqsad: buzilgan localStorage ilovani butunlay ishdan chiqarmasin.
const str = z.string();
const rec = <T extends z.ZodType>(v: T) => z.record(z.string(), v);
const SUB_STATUSES = ['not_started', 'draft', 'submitted', 'in_review', 'returned', 'accepted', 'missed'] as const;
const persistedSchema = z.looseObject({
  submissions: rec(
    z.looseObject({
      id: z.optional(str),
      campaignId: str,
      orgId: str,
      templateId: str,
      status: z.enum(SUB_STATUSES),
      updatedAt: str,
      values: z.optional(rec(rec(z.unknown()))),
      comments: z.optional(z.array(z.looseObject({ id: str, cell: str }))),
      attachments: z.optional(z.array(z.looseObject({ id: str, name: str }))),
      findings: z.optional(z.array(z.unknown())),
      justifications: z.optional(z.array(z.looseObject({ id: str }))),
      history: z.optional(z.array(z.unknown())),
      versions: z.optional(z.array(z.unknown())),
    }),
  ),
  templates: rec(z.looseObject({ id: str, code: str, version: z.number(), columns: z.array(z.unknown()), rows: z.array(z.unknown()), rules: z.array(z.unknown()) })),
  campaigns: rec(
    z.looseObject({
      id: str,
      period: str,
      status: z.enum(['draft', 'published', 'closed']),
      templateIds: z.array(z.looseObject({ templateId: str })),
      audience: z.looseObject({ levels: z.array(str) }),
      opensAt: str,
      deadline: str,
      extensions: z.array(z.unknown()),
    }),
  ),
  orgs: rec(z.looseObject({ id: str, level: str, regionId: str, status: str, profile: z.looseObject({ photos: z.array(z.looseObject({ id: str, url: str })) }) })),
  genOrgs: z.optional(rec(z.unknown())),
  settings: z.optional(z.nullable(z.looseObject({}))),
  notifications: z.optional(z.array(z.looseObject({ id: str, userRole: str, at: str }))),
  moderation: z.optional(z.array(z.looseObject({ id: str, orgId: str }))),
  dirty: z.optional(z.looseObject({})),
});

export function validatePersisted(p: unknown): { ok: true } | { ok: false; issue: string } {
  const r = persistedSchema.safeParse(p);
  if (r.success) return { ok: true };
  const i = r.error.issues[0];
  return { ok: false, issue: `${i?.path.join('.') ?? ''}: ${i?.message ?? 'noma\'lum'}` };
}

/* ───────────── foydalanuvchini ogohlantirish (toast — services/store.ts ulaydi) ───────────── */

let warnHandler: ((message: string) => void) | null = null;
let lastErrorToast = 0;

/** Ogohlantirish ko'rsatuvchi (brauzerda — sonner toast). Serverda ulanmaydi. */
export function setWarnHandler(fn: ((message: string) => void) | null) {
  warnHandler = fn;
}

export function warnUser(message: string) {
  const now = Date.now();
  if (now - lastErrorToast < 15_000) return;
  lastErrorToast = now;
  // Toaster gidratatsiyadan keyin o'rnatiladi — keyingi tick'da ko'rsatamiz
  setTimeout(() => warnHandler?.(message), 0);
}

/* ───────────── kechiktirilgan yozish (localStorage) ───────────── */

export const STORAGE_KEY = 'akm-monitoring-db';
export const PERSIST_VERSION = 2;
const PERSIST_DELAY_MS = 300;
export const CORRUPT_MESSAGE = "Saqlangan ma'lumotlar buzilgan — demo ma'lumotlar qayta tiklandi";

let pendingWrite: { name: string; value: StorageValue<Persisted> } | null = null;
let writeTimer: ReturnType<typeof setTimeout> | null = null;
let persistenceSuspended = false;
/** Backend rejimi / server: do'kon localStorage'ga umuman yozilmaydi */
let persistenceDisabled = false;

/** Saqlash xatosi (joy tugashi va h.k.). O'zgarish xotirada qoladi; foydalanuvchi albatta ogohlantiriladi. */
function reportPersistError(e: unknown) {
  console.error('[store] localStorage ga yozib bo\'lmadi:', e);
  warnUser(isQuotaError(e) ? STORAGE_FULL_MESSAGE : "Ma'lumotlarni brauzerda saqlab bo'lmadi — o'zgarishlar sahifa yopilganda yo'qolishi mumkin");
}

/** Kutilayotgan yozishni darhol bajaradi. true — muvaffaqiyatli yoki yozadigan narsa yo'q */
export function flushPersist(): boolean {
  if (writeTimer) {
    clearTimeout(writeTimer);
    writeTimer = null;
  }
  const w = pendingWrite;
  pendingWrite = null;
  if (!w || persistenceSuspended || persistenceDisabled) return true;
  let json: string;
  try {
    json = JSON.stringify({ ...w.value, state: toStored(w.value.state) });
  } catch (e) {
    reportPersistError(e);
    return false;
  }
  try {
    localStorage.setItem(w.name, json);
    return true;
  } catch (e) {
    // keyingi o'zgarishda (yoki sahifa yopilishida) qayta urinish uchun saqlanadi
    pendingWrite ??= w;
    reportPersistError(e);
    return false;
  }
}

/**
 * Saqlanadigan ko'rinish (v2): hisobotlar ixcham; dirty xaritalari yozilmaydi — saqlangan har bir yozuv ta'rifga ko'ra
 * o'zgartirilgan, tiklashda kalitlardan qayta tuziladi (2000 hisobotli e'londa ~80 KB tejaladi).
 */
function toStored(p: Persisted): Persisted {
  const submissions: Record<string, SubmissionRecord> = {};
  for (const [k, s] of Object.entries(p.submissions)) submissions[k] = compactSubmission(s) as SubmissionRecord;
  return { ...p, submissions, dirty: { settings: p.dirty.settings } as Dirty };
}

let lifecycleHooked = false;
function hookLifecycle() {
  if (lifecycleHooked || typeof window === 'undefined') return;
  lifecycleHooked = true;
  window.addEventListener('pagehide', () => flushPersist());
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushPersist();
  });
}

const throttledStorage: PersistStorage<Persisted> = {
  getItem: (name) => {
    flushPersist();
    let raw: string | null;
    try {
      raw = localStorage.getItem(name);
    } catch {
      return null;
    }
    if (raw === null) return null;
    try {
      return JSON.parse(raw) as StorageValue<Persisted>;
    } catch {
      discardCorrupt(name, 'JSON');
      return null;
    }
  },
  setItem: (name, value) => {
    if (persistenceSuspended || persistenceDisabled) return;
    hookLifecycle();
    pendingWrite = { name, value };
    writeTimer ??= setTimeout(flushPersist, PERSIST_DELAY_MS);
  },
  removeItem: (name) => {
    if (pendingWrite?.name === name) pendingWrite = null;
    try {
      localStorage.removeItem(name);
    } catch {
      // ruxsat yo'q — e'tiborsiz
    }
  },
};

function discardCorrupt(name: string, issue: string) {
  console.error(`[store] saqlangan ma'lumot buzilgan (${issue}) — toza demo dunyo yuklanadi`);
  try {
    localStorage.removeItem(name);
  } catch {
    // e'tiborsiz
  }
  warnUser(CORRUPT_MESSAGE);
}

/** Tiklashdan keyingi qo'shimcha ish (brauzerda: eski data URL fayllarni IndexedDB'ga ko'chirish) */
let afterRehydrate: (() => void) | null = null;
export function setAfterRehydrate(fn: (() => void) | null) {
  afterRehydrate = fn;
}

/* ───────────── do'kon ───────────── */

export const dbStore = createStore<DbState>()(
  persist(initialState, {
    name: STORAGE_KEY,
    // 2 — hisobotlar ixcham saqlanadi (bo'sh maydonlarsiz), bildirishnomalar cheklangan, fayllar IndexedDB'da
    version: PERSIST_VERSION,
    storage: throttledStorage,
    skipHydration: true,
    partialize: (s): Persisted => ({
      submissions: pickKeys(s.submissions, s.dirty.submissions),
      templates: pickKeys(s.templates, s.dirty.templates),
      campaigns: pickKeys(s.campaigns, s.dirty.campaigns),
      orgs: pickKeys(s.orgs, s.dirty.orgs),
      genOrgs: Object.fromEntries(Object.keys(s.dirty.orgs).filter((k) => s.genOrgs[k]).map((k) => [k, s.genOrgs[k]])),
      settings: s.dirty.settings ? s.settings : undefined,
      notifications: capNotifications(s.notifications),
      moderation: s.moderation,
      dirty: s.dirty,
    }),
    migrate: (persisted, version) => {
      // v1: to'liq hisobot yozuvlari, cheklanmagan bildirishnomalar, fayllar data URL ko'rinishida.
      // Hisobotlar merge'da kengaytiriladi (ikkala format ham o'qiladi), data URL'lar tiklangandan keyin
      // IndexedDB'ga ko'chiriladi (migrateInlineFiles) — bu yerda faqat sinxron qismlar.
      const p = (persisted ?? {}) as Partial<Persisted>;
      if (version < 2 && Array.isArray(p.notifications)) p.notifications = capNotifications(p.notifications);
      return p as Persisted;
    },
    merge: (persisted, current) => {
      if (persisted === undefined || persisted === null) return current;
      const check = validatePersisted(persisted);
      if (!check.ok) {
        discardCorrupt(STORAGE_KEY, check.issue);
        registerTemplates(Object.values(current.templates));
        return current;
      }
      const p = persisted as Partial<Persisted>;
      const templates = { ...current.templates, ...(p.templates ?? {}) };
      registerTemplates(Object.values(templates));
      const subs: Record<string, SubmissionRecord> = {};
      for (const [k, s] of Object.entries(p.submissions ?? {})) subs[k] = expandSubmission(s, k);
      // v2 dirty xaritalarini yozmaydi — saqlangan yozuvlar kalitlaridan tiklanadi (v1 xaritalari ham qo'shiladi)
      const keysOf = (r: Record<string, unknown> | undefined, extra: Record<string, true> | undefined) => ({ ...(extra ?? {}), ...Object.fromEntries(Object.keys(r ?? {}).map((k) => [k, true as const])) });
      const pd: Partial<Dirty> = p.dirty ?? {};
      const dirty: Dirty = {
        submissions: keysOf(p.submissions, pd.submissions),
        templates: keysOf(p.templates, pd.templates),
        campaigns: keysOf(p.campaigns, pd.campaigns),
        orgs: keysOf(p.orgs, pd.orgs),
        settings: Boolean(pd.settings) || p.settings !== undefined,
      };
      return {
        ...current,
        submissions: { ...current.submissions, ...subs },
        templates,
        campaigns: { ...current.campaigns, ...(p.campaigns ?? {}) },
        orgs: { ...current.orgs, ...(p.orgs ?? {}) },
        genOrgs: { ...current.genOrgs, ...(p.genOrgs ?? {}) },
        settings: p.settings ?? current.settings,
        notifications: capNotifications(p.notifications ?? current.notifications),
        moderation: p.moderation ?? current.moderation,
        dirty,
      };
    },
    onRehydrateStorage: () => (_state, error) => {
      if (error) {
        // tiklashda kutilmagan xato — ilova toza demo dunyo bilan ishlaydi
        discardCorrupt(STORAGE_KEY, String(error));
      }
      dbStore.setState({ hydrated: true });
      afterRehydrate?.();
    },
  }),
);

/** Yangi asos dunyoni yuklaydi (serverda; brauzerda — backend rejimida umumiy davr bilan qayta qurish) */
export function loadWorld(w: World, extra: Partial<DbState> = {}) {
  registerTemplates(w.templates);
  dbStore.setState({ ...worldState(w), dirty: emptyDirty(), ...extra });
  // persist middleware har setState'da yozuvni navbatga qo'yadi. Asos dunyo saqlanmaydi (har yuklanishda qayta quriladi):
  // bu yozuv qolib ketsa, keyingi rehydrate() (getItem → flushPersist) saqlangan o'zgarishlarni bo'sh holat bilan
  // ustidan yozib yuborardi — sahifa yangilanganda barcha kiritilgan ma'lumot yo'qolardi.
  dropPendingWrite();
}

/** Navbatdagi (hali yozilmagan) localStorage yozuvini bekor qiladi */
function dropPendingWrite() {
  pendingWrite = null;
  if (writeTimer) clearTimeout(writeTimer);
  writeTimer = null;
}

/**
 * Backend rejimi / server: do'kon localStorage'ga yozilmaydi (server — haqiqat manbai). Kutilayotgan yozuv tashlanadi.
 */
export function disablePersistence() {
  persistenceDisabled = true;
  pendingWrite = null;
  if (writeTimer) clearTimeout(writeTimer);
  writeTimer = null;
}

export function isPersistenceDisabled() {
  return persistenceDisabled;
}

/** Demo tiklash: kutilayotgan yozuv va sahifa yopilishidagi flush eski holatni qayta yozib qo'ymasin */
export function suspendPersistence() {
  persistenceSuspended = true;
  pendingWrite = null;
}

/* ───────────── manba (EvalSource) memo ───────────── */

let memo: { key: unknown[]; idx: Indexes; src: ReturnType<typeof createSource> } | null = null;

export function sourceFrom(s: DbState) {
  const key = [s.submissions, s.campaigns, s.templates, s.orgs, s.settings, s.genOrgs];
  if (memo && memo.key.every((k, i) => k === key[i])) return memo.src;
  const idx = memo && memo.key[0] === s.submissions && memo.key[1] === s.campaigns && memo.key[2] === s.templates ? memo.idx : buildIndexes(s);
  const src = createSource(s, idx);
  memo = { key, idx, src };
  return src;
}

export function getSource() {
  return sourceFrom(dbStore.getState());
}

/* ───────────── yozish yordamchilari ───────────── */

let batchDepth = 0;
const pendingDirty = new Map<DirtyKind, Set<string>>();
let pendingNotifications: AppNotification[] = [];

function commitPending() {
  if (!pendingDirty.size && !pendingNotifications.length) return;
  const dirtyAdds = [...pendingDirty.entries()];
  const notes = pendingNotifications;
  pendingDirty.clear();
  pendingNotifications = [];
  dbStore.setState((s) => {
    const patch: Partial<DbState> = {};
    let dirty: Dirty | null = null;
    for (const [kind, ids] of dirtyAdds) {
      const cur: Record<string, true> = (dirty ?? s.dirty)[kind];
      let next: Record<string, true> | null = null;
      for (const id of ids) {
        if (cur[id]) continue;
        (next ??= { ...cur })[id] = true;
      }
      if (next) dirty = { ...(dirty ?? s.dirty), [kind]: next };
    }
    if (dirty) patch.dirty = dirty;
    // notify() eng yangisini boshiga qo'yadi — paket ichidagi tartib ham shunday
    if (notes.length) patch.notifications = capNotifications([...notes.reverse(), ...s.notifications]);
    return patch;
  });
}

/**
 * Ko'p yozuvli amal (e'lon qilish, yopish, eslatmalar…): ichidagi markDirty/pushNotification'lar to'planadi va
 * oxirida bitta setState bilan qo'llanadi. Faqat sinxron kod uchun.
 */
export function batch<T>(fn: () => T): T {
  batchDepth++;
  try {
    return fn();
  } finally {
    if (--batchDepth === 0) commitPending();
  }
}

/** Amal xato bilan to'xtasa (server: orqaga qaytarish) — to'plangan, lekin qo'llanmagan yozuvlar tashlanadi */
export function discardPending() {
  batchDepth = 0;
  pendingDirty.clear();
  pendingNotifications = [];
}

export function markDirtyMany(kind: DirtyKind, ids: Iterable<string>) {
  let set = pendingDirty.get(kind);
  if (!set) pendingDirty.set(kind, (set = new Set()));
  const d = dbStore.getState().dirty[kind];
  for (const id of ids) if (!d[id]) set.add(id);
  if (!set.size) pendingDirty.delete(kind);
  if (!batchDepth) commitPending();
}

export function markDirty(kind: DirtyKind, id: string) {
  markDirtyMany(kind, [id]);
}

/** Bildirishnoma qo'shish (eng yangisi boshida, auditoriya bo'yicha cheklanadi) */
export function pushNotification(n: AppNotification) {
  pendingNotifications.push(n);
  if (!batchDepth) commitPending();
}

/** Testlar uchun: kechiktirilgan yozish holatini tiklash */
export function __resetPersistForTests() {
  if (writeTimer) clearTimeout(writeTimer);
  writeTimer = null;
  pendingWrite = null;
  persistenceSuspended = false;
  lastErrorToast = 0;
}
