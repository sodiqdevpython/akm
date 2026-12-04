// Fayl havolalari va xato yordamchilari (React'siz — serverda ham import qilinadi). Omborxona — services/fileStore.ts.

export const FILE_REF_PREFIX = 'idb:';
export const STORAGE_FULL_MESSAGE = "Brauzer xotirasi to'ldi — eski fayllarni o'chiring yoki demo ma'lumotni tiklang";

export const isFileRef = (v: unknown): v is string => typeof v === 'string' && v.startsWith(FILE_REF_PREFIX);
export const isDataUrl = (v: unknown): v is string => typeof v === 'string' && v.startsWith('data:');
export const fileRef = (id: string) => `${FILE_REF_PREFIX}${id}`;

/** localStorage / IndexedDB "joy tugadi" xatosi (brauzerlarga qarab nomi va kodi turlicha) */
export function isQuotaError(e: unknown): boolean {
  if (!e || typeof e !== 'object') return false;
  const err = e as { name?: string; code?: number; inner?: unknown };
  return (
    err.name === 'QuotaExceededError' ||
    err.name === 'NS_ERROR_DOM_QUOTA_REACHED' ||
    err.code === 22 ||
    err.code === 1014 ||
    (err.inner !== undefined && isQuotaError(err.inner))
  );
}
