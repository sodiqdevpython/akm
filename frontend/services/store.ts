// React/brauzer bog'lamasi: do'kon yadrosi (services/dbStore.ts, React'siz — serverda ham ishlaydi) ustida
// `useDb` hook'i, toast ogohlantirishlari, IndexedDB fayl ko'chirish/yig'ishtirish va demo tiklash.
// UI faqat services/ orqali ishlaydi; mutatsiyalar — services/api.ts (backend rejimida server orqali).

import { useStore } from 'zustand';
import type { StoreApi } from 'zustand/vanilla';
import { toast } from 'sonner';
import { dbStore, pickKeys, setAfterRehydrate, setWarnHandler, suspendPersistence, warnUser, STORAGE_KEY, type DbState } from './dbStore';
import { FILE_REF_PREFIX, STORAGE_FULL_MESSAGE, clearFiles, dataUrlToBlob, deleteFile, isDataUrl, isFileRef, isQuotaError, listFiles, putFile } from './fileStore';

export * from './dbStore';

type PersistApi = (typeof dbStore)['persist'];

/** React hook + do'kon API'si (zustand `create` bilan bir xil ko'rinish: useDb(selector), useDb.getState(), useDb.persist…) */
export type UseDb = {
  (): DbState;
  <U>(selector: (s: DbState) => U): U;
} & StoreApi<DbState> & { persist: PersistApi };

const identity = (s: DbState) => s;

function useDbHook(): DbState;
function useDbHook<U>(selector: (s: DbState) => U): U;
function useDbHook<U>(selector?: (s: DbState) => U) {
  return useStore(dbStore, (selector ?? identity) as (s: DbState) => U | DbState);
}

export const useDb = Object.assign(useDbHook, dbStore) as UseDb;

// toast faqat brauzerda (Toaster gidratatsiyadan keyin o'rnatiladi — dbStore.warnUser keyingi tick'da chaqiradi)
setWarnHandler((message) => toast.error(message, { duration: 10_000 }));
// eski (v1) data URL fayllar IndexedDB'ga ko'chiriladi, keyin yetim fayllar yig'ishtiriladi
setAfterRehydrate(() => {
  if (typeof window !== 'undefined') void migrateInlineFiles().then(() => collectGarbageFiles());
});

/* ───────────── fayllar: data URL → IndexedDB ───────────── */

/** Qiymat ichidagi barcha satrlarni almashtiradi; o'zgarmagan qismlar o'sha obyekt bo'lib qoladi */
function mapStrings<T>(v: T, fn: (s: string) => string | undefined): T {
  if (typeof v === 'string') return (fn(v) ?? v) as T;
  if (Array.isArray(v)) {
    let out: unknown[] | null = null;
    v.forEach((x, i) => {
      const y = mapStrings(x, fn);
      if (y !== x) (out ??= v.slice())[i] = y;
    });
    return (out ?? v) as T;
  }
  if (v && typeof v === 'object') {
    let out: Record<string, unknown> | null = null;
    for (const [k, x] of Object.entries(v)) {
      const y = mapStrings(x, fn);
      if (y !== x) (out ??= { ...(v as Record<string, unknown>) })[k] = y;
    }
    return (out ?? v) as T;
  }
  return v;
}

function forEachString(v: unknown, fn: (s: string) => void) {
  mapStrings(v, (s) => {
    fn(s);
    return undefined;
  });
}

/** Fayl saqlanishi mumkin bo'lgan (saqlanadigan) qismlar: o'zgartirilgan tashkilotlar, hisobotlar va moderatsiya */
function fileBearing(s: DbState) {
  return {
    orgs: pickKeys(s.orgs, s.dirty.orgs),
    submissions: pickKeys(s.submissions, s.dirty.submissions),
    moderation: s.moderation,
  };
}

/**
 * Eski formatdagi (v1) data URL suratlar/biriktirmalarni IndexedDB'ga ko'chiradi va do'konda havola bilan almashtiradi.
 * Qaytaradi: ko'chirilgan fayllar soni. IndexedDB ishlamasa — ma'lumot o'zgarishsiz qoladi (yo'qotilmaydi).
 */
let migrating: Promise<number> | null = null;

export function migrateInlineFiles(): Promise<number> {
  // qayta tiklash ikki marta chaqirilsa (React StrictMode) — bitta ko'chirish (aks holda fayllar ikki nusxada)
  return (migrating ??= runMigration().finally(() => {
    migrating = null;
  }));
}

async function runMigration(): Promise<number> {
  const found = new Set<string>();
  forEachString(fileBearing(dbStore.getState()), (s) => {
    if (isDataUrl(s)) found.add(s);
  });
  if (!found.size) return 0;
  const map = new Map<string, string>();
  try {
    for (const d of found) map.set(d, await putFile(dataUrlToBlob(d)));
  } catch (e) {
    // qisman ko'chirilganlar ham qo'llanadi; qolganlari keyingi yuklanishda
    console.error('[store] fayllarni IndexedDB ga ko\'chirib bo\'lmadi:', e);
    if (isQuotaError(e) || (e as { quota?: boolean }).quota) warnUser(STORAGE_FULL_MESSAGE);
  }
  if (!map.size) return 0;
  const replace = (s: string) => map.get(s);
  dbStore.setState((s) => {
    const orgs = mapStrings(s.orgs, replace);
    const submissions = mapStrings(s.submissions, replace);
    const moderation = mapStrings(s.moderation, replace);
    return { orgs, submissions, moderation };
  });
  return map.size;
}

/**
 * Hech qayerda havola qilinmagan (o'chirilgan surat/biriktirma, saqlanmagan qoralama) fayllarni o'chiradi.
 * minAgeMs — yangi yuklangan, lekin hali saqlanmagan fayllarga (boshqa vkladka) tegmaslik uchun.
 */
export async function collectGarbageFiles(minAgeMs = 60 * 60_000): Promise<number> {
  const files = await listFiles();
  if (!files.length) return 0;
  const used = new Set<string>();
  forEachString(fileBearing(dbStore.getState()), (s) => {
    if (isFileRef(s)) used.add(s.slice(FILE_REF_PREFIX.length));
  });
  const cutoff = Date.now() - minAgeMs;
  let n = 0;
  for (const f of files) {
    if (used.has(f.id) || f.createdAt > cutoff) continue;
    await deleteFile(f.id);
    n++;
  }
  return n;
}

/* ───────────── demo ma'lumotni tiklash ───────────── */

/**
 * Lokal demo ma'lumotini tiklaydi va sahifani qayta yuklaydi.
 * keepSession — kirgan foydalanuvchi/rol saqlanadi (taqdimot: tiklashdan keyin o'sha personada qolish), `to` — qayerga.
 */
export function resetDemoData(opts: { keepSession?: boolean; to?: string } = {}) {
  // kutilayotgan (kechiktirilgan) yozuv va sahifa yopilishidagi flush eski holatni qayta yozib qo'ymasin
  suspendPersistence();
  localStorage.removeItem(STORAGE_KEY);
  if (!opts.keepSession) localStorage.removeItem('akm-monitoring-session');
  const go = () => {
    // ataylab to'liq qayta yuklash: xotiradagi do'kon ham demo holatiga qaytadi (router.push buni qilmaydi)
    window.location.assign(opts.to ?? '/login');
  };
  // fayllar ham o'chiriladi (IndexedDB); osilib qolsa ham 1,5 s dan keyin baribir o'tamiz
  const t = setTimeout(go, 1500);
  void clearFiles().finally(() => {
    clearTimeout(t);
    go();
  });
}

