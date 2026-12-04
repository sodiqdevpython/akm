import type { Role } from '@/types';
import { ROLE_HOME } from '@/services/roles';

// Kirishdan keyin asl sahifaga qaytarish (?next=…). Faqat shu saytdagi nisbiy yo'llar qabul qilinadi:
// "/" bilan boshlanadi, "//" yoki "/\" emas (protokolsiz tashqi manzil bo'lib qolmasligi uchun).

export function safeNext(raw: string | null | undefined): string | null {
  if (!raw) return null;
  if (!raw.startsWith('/') || raw.startsWith('//') || raw.startsWith('/\\')) return null;
  if (/[\r\n\t]/.test(raw)) return null;
  return raw;
}

/** Joriy URL'dagi ?next= qiymati (useSearchParams'siz — statik sahifada Suspense talab qilmasligi uchun) */
export function readNextParam(): string | null {
  if (typeof window === 'undefined') return null;
  return safeNext(new URLSearchParams(window.location.search).get('next'));
}

/** Rol uchun boradigan manzil: next shu rol bo'limiga tegishli bo'lsa — o'sha, aks holda rol bosh sahifasi */
export function destinationFor(role: Role, next: string | null): string {
  if (next && (next === `/${role}` || next.startsWith(`/${role}/`) || next.startsWith(`/${role}?`))) return next;
  return ROLE_HOME[role];
}

/** /login?next=… manzili */
export function loginWithNext(path: string): string {
  const next = safeNext(path);
  return next && next !== '/' ? `/login?next=${encodeURIComponent(next)}` : '/login';
}
