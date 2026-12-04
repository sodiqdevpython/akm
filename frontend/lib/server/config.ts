// Server sozlamalari (yengil modul — proxy.ts ham import qiladi, og'ir bog'liqliksiz).
//
// Muhit o'zgaruvchilari:
//  • AKM_BACKEND=1 — server rejimini yoqish (server — haqiqat manbai, umumiy ma'lumot, sessiyalar, audit).
//    Standart: o'chiq — ilova "mustaqil demo" sifatida to'liq brauzerda ishlaydi (taqdimot uchun:
//    tez, bazaga bog'liq emas, muddatlar har doim bugungi sanaga nisbatan, har qurilmada o'z nusxasi).
//  • DATABASE_URL — Neon Postgres ulanishi (server rejimida). Yo'q bo'lsa — lokal PGlite (.data/pglite).
//  • NEXT_PUBLIC_DEMO=0 — demo kirish yo'llarini (foydalanuvchi almashtirgich, OneID/E-IMZO demo) o'chirish.

export const SESSION_COOKIE = 'akm_session';
/** Sessiyaning mutlaq muddati */
export const SESSION_ABSOLUTE_MS = 8 * 3600_000;
/** Faoliyatsizlik muddati (har faol so'rov uzaytiradi) */
export const SESSION_IDLE_MS = 30 * 60_000;

export function backendEnabled(): boolean {
  const flag = process.env.AKM_BACKEND;
  return flag === '1' || flag === 'on' || flag === 'true';
}

/** Demo kirish yo'llari (parolsiz foydalanuvchi tanlash) — jonli sayt demo bo'lgani uchun standart yoqiq */
export function demoEnabled(): boolean {
  return process.env.NEXT_PUBLIC_DEMO !== '0';
}

export const DEMO_2FA_CODE = '123456';
