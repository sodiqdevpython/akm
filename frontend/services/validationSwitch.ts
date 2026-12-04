// Jadval tekshiruvi yoqilganmi — backenddagi tizim sozlamasi (Django admin → «Jadval tekshiruvi yoqilgan»,
// GET /api/settings/system → validationEnabled). O'chirilganda brauzerdagi jonli tekshiruv ham ishlamaydi:
// topilmalar chiqmaydi, xatolar yuborishni to'xtatmaydi (server ham shunday — backend/apps/submissions/evaluation.py).
// Demo rejimida (backendsiz) doim yoqilgan. React'siz — server kodi (services/evaluation.ts) ham import qiladi;
// komponentlar uchun hook — services/useValidationEnabled.ts.

let enabled = true;
const listeners = new Set<() => void>();

export function validationEnabled(): boolean {
  return enabled;
}

/** O'zgarsa — obunachilarga xabar beradi (qaytaradi: o'zgardimi) */
export function setValidationEnabled(next: boolean): boolean {
  if (next === enabled) return false;
  enabled = next;
  listeners.forEach((l) => l());
  return true;
}

export function subscribeValidation(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}
