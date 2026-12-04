// Server sessiyalari: httpOnly cookie (`akm_session`) — tasodifiy token; bazada faqat uning sha256 xeshi.
// Mutlaq muddat 8 soat, faoliyatsizlik 30 daqiqa (har faol so'rov uzaytiradi; fon sinxronlash uzaytirmaydi).
// Demo qoidalari: foydalanuvchi demo ro'yxatda bo'lishi, parol bo'sh bo'lmasligi, 2FA kodi 123456.

import { createHash, randomBytes } from 'node:crypto';
import { eq, lt, or } from 'drizzle-orm';
import type { Role, User } from '@/types';
import { DEMO_USERS } from '@/services/mock/world';
import { getDb } from './db';
import { sessions } from './schema';
import { SESSION_ABSOLUTE_MS, SESSION_COOKIE, SESSION_IDLE_MS } from './config';
import type { Principal } from './policy';

export interface SessionInfo {
  id: string;
  user: User;
  role: Role | null;
  createdAt: Date;
  lastSeenAt: Date;
  expiresAt: Date;
}

const hash = (token: string) => createHash('sha256').update(token).digest('hex');

export function findUserByLogin(login: string): User | undefined {
  const l = login.trim().toLowerCase();
  return DEMO_USERS.find((u) => u.login.toLowerCase() === l);
}

export function findUser(id: string): User | undefined {
  return DEMO_USERS.find((u) => u.id === id);
}

/** Bitta rolli foydalanuvchi uchun rol darhol tanlanadi; ko'p rolli — /role sahifasida */
export function defaultRole(u: User): Role | null {
  return u.roles.length === 1 ? u.roles[0] : null;
}

export function readCookie(req: Request, name = SESSION_COOKIE): string | null {
  const header = req.headers.get('cookie');
  if (!header) return null;
  for (const part of header.split(';')) {
    const i = part.indexOf('=');
    if (i < 0) continue;
    if (part.slice(0, i).trim() === name) {
      try {
        return decodeURIComponent(part.slice(i + 1).trim());
      } catch {
        return null;
      }
    }
  }
  return null;
}

function secure() {
  return process.env.NODE_ENV === 'production';
}

export function sessionCookie(token: string): string {
  return `${SESSION_COOKIE}=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${Math.floor(SESSION_ABSOLUTE_MS / 1000)}${secure() ? '; Secure' : ''}`;
}

export function clearedSessionCookie(): string {
  return `${SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0${secure() ? '; Secure' : ''}`;
}

export function clientIp(req: Request): string | null {
  const fwd = req.headers.get('x-forwarded-for');
  if (fwd) return fwd.split(',')[0].trim() || null;
  return req.headers.get('x-real-ip');
}

export async function createSession(user: User, role: Role | null, req: Request, now = new Date()): Promise<string> {
  const { db } = await getDb();
  const token = randomBytes(32).toString('base64url');
  await db.insert(sessions).values({
    id: hash(token),
    userId: user.id,
    role,
    createdAt: now,
    lastSeenAt: now,
    expiresAt: new Date(now.getTime() + SESSION_ABSOLUTE_MS),
    ip: clientIp(req),
    userAgent: req.headers.get('user-agent')?.slice(0, 300) ?? null,
  });
  // eskirgan sessiyalarni vaqti-vaqti bilan tozalash
  if (Math.random() < 0.05) void purgeExpired(now).catch(() => {});
  return token;
}

async function purgeExpired(now: Date) {
  const { db } = await getDb();
  await db.delete(sessions).where(or(lt(sessions.expiresAt, now), lt(sessions.lastSeenAt, new Date(now.getTime() - SESSION_IDLE_MS))));
}

/**
 * Cookie bo'yicha amaldagi sessiya (yoki null). `touch` — faol so'rov: faoliyatsizlik hisoblagichi yangilanadi
 * (bazaga yozish ko'pi bilan daqiqada bir marta).
 */
export async function getSession(req: Request, opts: { touch?: boolean; now?: Date } = {}): Promise<SessionInfo | null> {
  const token = readCookie(req);
  if (!token || token.length > 200) return null;
  const now = opts.now ?? new Date();
  const { db } = await getDb();
  const id = hash(token);
  const [row] = await db.select().from(sessions).where(eq(sessions.id, id)).limit(1);
  if (!row) return null;
  const user = findUser(row.userId);
  const expired = row.expiresAt.getTime() <= now.getTime() || now.getTime() - row.lastSeenAt.getTime() > SESSION_IDLE_MS;
  if (expired || !user) {
    await db.delete(sessions).where(eq(sessions.id, id));
    return null;
  }
  let lastSeenAt = row.lastSeenAt;
  if (opts.touch && now.getTime() - row.lastSeenAt.getTime() > 60_000) {
    lastSeenAt = now;
    await db.update(sessions).set({ lastSeenAt: now }).where(eq(sessions.id, id));
  }
  const role = row.role && user.roles.includes(row.role as Role) ? (row.role as Role) : null;
  return { id, user, role, createdAt: row.createdAt, lastSeenAt, expiresAt: row.expiresAt };
}

export async function setSessionRole(sessionId: string, role: Role, now = new Date()) {
  const { db } = await getDb();
  await db.update(sessions).set({ role, lastSeenAt: now }).where(eq(sessions.id, sessionId));
}

export async function deleteSession(sessionId: string) {
  const { db } = await getDb();
  await db.delete(sessions).where(eq(sessions.id, sessionId));
}

export function principalOf(s: SessionInfo): Principal | null {
  if (!s.role) return null;
  return { userId: s.user.id, role: s.role, orgId: s.user.orgId ?? null };
}

export function publicUser(u: User) {
  return { id: u.id, fullName: u.fullName, login: u.login, roles: u.roles, orgId: u.orgId, position: u.position };
}

/* ───────────── kirishni cheklash (jarayon xotirasida) ───────────── */

interface Bucket {
  failures: number;
  resetAt: number;
}

const LIMIT_WINDOW_MS = 10 * 60_000;
const MAX_FAILURES_PER_IP = 20;
const MAX_FAILURES_PER_USER = 8;
const g = globalThis as unknown as { __akmLoginLimits?: Map<string, Bucket> };
const buckets = (g.__akmLoginLimits ??= new Map());

function bucket(key: string, now: number): Bucket {
  let b = buckets.get(key);
  if (!b || b.resetAt <= now) {
    b = { failures: 0, resetAt: now + LIMIT_WINDOW_MS };
    buckets.set(key, b);
  }
  return b;
}

/** Bloklangan bo'lsa — qolgan soniyalar, aks holda 0 */
export function loginBlocked(ip: string | null, username: string, now = Date.now()): number {
  const checks: [string, number][] = [[`u:${username.toLowerCase()}`, MAX_FAILURES_PER_USER]];
  if (ip) checks.push([`ip:${ip}`, MAX_FAILURES_PER_IP]);
  for (const [k, max] of checks) {
    const b = bucket(k, now);
    if (b.failures >= max) return Math.ceil((b.resetAt - now) / 1000);
  }
  return 0;
}

export function recordLoginFailure(ip: string | null, username: string, now = Date.now()) {
  bucket(`u:${username.toLowerCase()}`, now).failures++;
  if (ip) bucket(`ip:${ip}`, now).failures++;
  if (buckets.size > 10_000) for (const [k, b] of buckets) if (b.resetAt <= now) buckets.delete(k);
}

export function recordLoginSuccess(username: string) {
  buckets.delete(`u:${username.toLowerCase()}`);
}

export function __resetLoginLimitsForTests() {
  buckets.clear();
}

/** Bir saytdan kelgan so'rov (CSRF'ga qarshi qo'shimcha himoya: SameSite=Lax cookie'dan tashqari) */
export function sameOrigin(req: Request): boolean {
  const origin = req.headers.get('origin');
  if (!origin) return true;
  try {
    const host = req.headers.get('x-forwarded-host') ?? req.headers.get('host') ?? new URL(req.url).host;
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}
