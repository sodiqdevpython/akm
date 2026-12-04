// Amal (command) konteksti: kim bajaryapti va identifikatorlar urug'i (seed).
// Mijoz amalni optimistik bajaradi va serverga shu seed bilan yuboradi — server ayni shu identifikatorlarni
// (yangi e'lon, shablon, izoh, voqea…) hosil qiladi, shuning uchun mijoz qaytargan id'lar server bilan mos keladi.
// React'siz modul: brauzerda ham, serverda ham ishlaydi.

import type { Role } from '@/types';

export interface Actor {
  userId: string | null;
  role: Role | null;
}

interface CommandContext {
  seed: string;
  n: number;
  actor?: Actor;
}

let current: CommandContext | null = null;
let actorProvider: () => Actor = () => ({ userId: null, role: null });

/** Brauzerda — sessiya do'koni (services/session.ts o'zini ulaydi) */
export function setActorProvider(fn: () => Actor) {
  actorProvider = fn;
}

/** Joriy amalni bajarayotgan foydalanuvchi: serverda — sessiya, brauzerda — sessiya do'koni */
export function currentActor(): Actor {
  return current?.actor ?? actorProvider();
}

export function runWithContext<T>(ctx: { seed: string; actor?: Actor }, fn: () => T): T {
  const prev = current;
  current = { seed: ctx.seed, n: 0, actor: ctx.actor };
  try {
    return fn();
  } finally {
    current = prev;
  }
}

/** Amal urug'i: vaqt + tasodifiy qism (faqat [a-z0-9]) */
export function newSeed(): string {
  let r = '';
  const bytes = new Uint8Array(8);
  globalThis.crypto.getRandomValues(bytes);
  for (const b of bytes) r += (b % 36).toString(36);
  return `${Date.now().toString(36)}${r}`;
}

export const SEED_RE = /^[a-z0-9]{8,32}$/;

let idc = 0;
/** Identifikator: amal ichida — `${p}-${seed}-${n}` (mijoz va serverda bir xil), tashqarida — vaqt + hisoblagich */
export function uid(p: string): string {
  if (current) return `${p}-${current.seed}-${(current.n++).toString(36)}`;
  return `${p}-${Date.now().toString(36)}-${(idc++).toString(36)}`;
}
