// Kirish/chiqish (brauzer). Server rejimida — /api/auth/* (httpOnly cookie sessiya, server hokim);
// lokal rejimda (backend yo'q) — avvalgidek faqat mijoz demo sessiyasi.

import type { Role } from '@/types';
import { useSession } from './session';
import { afterAuth, flushQueue, isDrfMode, isServerMode, resetToBase, type MeResponse } from './sync';
import * as drf from './drf';

/** Demo kirish yo'llari (foydalanuvchi almashtirgich): NEXT_PUBLIC_DEMO=0 bo'lsa o'chiq */
export const DEMO_LOGIN_ENABLED = process.env.NEXT_PUBLIC_DEMO !== '0';

export class AuthError extends Error {
  constructor(
    message: string,
    readonly code: string,
  ) {
    super(message);
    this.name = 'AuthError';
  }
}

async function post(path: string, body: unknown): Promise<MeResponse> {
  let r: Response;
  try {
    r = await fetch(path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  } catch {
    throw new AuthError("Server bilan aloqa yo'q — internetni tekshirib, qayta urinib ko'ring", 'network');
  }
  const j = (await r.json().catch(() => ({}))) as Partial<MeResponse> & { error?: string; code?: string };
  if (!r.ok || !j.user) throw new AuthError(j.error ?? 'Kirib bo\'lmadi', j.code ?? String(r.status));
  return { user: j.user, role: j.role ?? null };
}

function localLogin(userId: string, roles: Role[], role?: Role | null): { role: Role | null } {
  const s = useSession.getState();
  s.login(userId);
  const r = role ?? (roles.length === 1 ? roles[0] : null);
  if (r) s.setRole(r);
  return { role: r };
}

/** Eski Next demo serveri (`/api/auth/login`) hali 2FA kodini kutadi — SMS bosqichi UI'dan olib tashlangan */
const LEGACY_DEMO_CODE = '123456';

/** Login + parol. `remember` — «Meni eslab qol» (DRF: sessiya 7 kun). Qaytaradi: tanlangan rol (ko'p rolli
 *  foydalanuvchida null — /role sahifasi). */
export async function loginWithPassword(
  user: { id: string; login: string; roles: Role[] },
  password: string,
  opts: { remember?: boolean } = {},
): Promise<Role | null> {
  if (isDrfMode()) {
    // haqiqiy backend: login + parol
    const me = await drf.login(user.login, password, Boolean(opts.remember)).catch((e: Error & { code?: string }) => {
      throw new AuthError(e.message, e.code ?? 'error');
    });
    await afterAuth(me);
    return me.role;
  }
  if (!isServerMode()) return localLogin(user.id, user.roles).role;
  await flushQueue();
  const me = await post('/api/auth/login', { username: user.login, password, code: LEGACY_DEMO_CODE });
  await afterAuth(me);
  return me.role;
}

/** Demo kirish (foydalanuvchi almashtirgich) */
export async function loginDemo(user: { id: string; roles: Role[] }, opts: { role?: Role } = {}): Promise<Role | null> {
  if (isDrfMode()) throw new AuthError('Demo kirish haqiqiy backend rejimida mavjud emas — login va parol bilan kiring', 'demo_disabled');
  if (!isServerMode()) return localLogin(user.id, user.roles, opts.role).role;
  await flushQueue();
  const me = await post('/api/auth/login', { provider: 'demo', userId: user.id, role: opts.role });
  await afterAuth(me);
  return me.role;
}

/** Ko'p rolli foydalanuvchi rolni tanlaydi */
export async function chooseRole(role: Role): Promise<void> {
  if (isDrfMode()) return afterAuth(await drf.chooseRole(role));
  if (!isServerMode()) {
    useSession.getState().setRole(role);
    return;
  }
  const me = await post('/api/auth/role', { role });
  await afterAuth(me);
}

export async function logout(): Promise<void> {
  if (isDrfMode()) {
    await drf.logout();
    useSession.getState().logout();
    return;
  }
  if (isServerMode()) {
    await flushQueue();
    try {
      await fetch('/api/auth/logout', { method: 'POST' });
    } catch {
      // tarmoq yo'q — cookie muddati baribir tugaydi
    }
  }
  useSession.getState().logout();
  // oldingi foydalanuvchi ma'lumotlari (server qatlami) xotirada qolmasin — toza asos dunyo
  resetToBase();
}
