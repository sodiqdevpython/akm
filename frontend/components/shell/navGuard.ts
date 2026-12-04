'use client';

// Dasturiy navigatsiya (router.push) uchun umumiy himoya reyestri.
// `useUnsavedChangesGuard` faol sahifada o'zini ro'yxatdan o'tkazadi; qobiq (⌘K palitra, bildirishnomalar,
// foydalanuvchi menyusi) o'tishlarni `guardedPush` / `runGuarded` orqali bajaradi — saqlanmagan o'zgarishlar
// bo'lsa avval tasdiqlash oynasi ko'rsatiladi.

/** Himoya: o'tishga ruxsat bo'lsa `proceed`ni darhol chaqiradi, aks holda tasdiq so'raydi va keyin chaqiradi. */
export type NavGuard = (proceed: () => void) => void;

const guards: NavGuard[] = [];

/** Himoyani ro'yxatga oladi; qaytgan funksiya uni olib tashlaydi. Eng oxirgi qo'shilgani faol hisoblanadi. */
export function registerNavGuard(fn: NavGuard): () => void {
  guards.push(fn);
  return () => {
    const i = guards.lastIndexOf(fn);
    if (i >= 0) guards.splice(i, 1);
  };
}

/** Amalni faol himoya orqali bajaradi (masalan, rolni almashtirish + o'tish). Himoya bo'lmasa — darhol. */
export function runGuarded(action: () => void): void {
  const guard = guards.at(-1);
  if (!guard) {
    action();
    return;
  }
  // Ochilayotgan menyu/palitra yopilib ulgurishi uchun — dialog undan keyin ochiladi (fokus va pointer-events to'qnashmaydi)
  setTimeout(() => guard(action), 0);
}

export function guardedPush(router: { push: (href: string) => void }, href: string): void {
  runGuarded(() => router.push(href));
}
