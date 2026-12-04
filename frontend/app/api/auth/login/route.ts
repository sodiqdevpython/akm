// POST /api/auth/login
//  • { username, password, code } — demo qoidalari: foydalanuvchi demo ro'yxatda, parol bo'sh emas, 2FA kodi 123456;
//  • { provider: 'oneid' | 'eimzo' | 'demo', userId, role? } — demo kirish (NEXT_PUBLIC_DEMO=0 bo'lsa o'chiq).
// Muvaffaqiyatda httpOnly `akm_session` cookie o'rnatiladi → { user, role } (ko'p rolli foydalanuvchida role = null).
import type { Role } from '@/types';
import { DEMO_2FA_CODE, demoEnabled } from '@/lib/server/config';
import {
  clientIp,
  createSession,
  defaultRole,
  deleteSession,
  getSession,
  findUser,
  findUserByLogin,
  loginBlocked,
  publicUser,
  recordLoginFailure,
  recordLoginSuccess,
  sameOrigin,
  sessionCookie,
} from '@/lib/server/auth';
import { disabled, error, json, readJson } from '@/lib/server/http';
import { writeAudit } from '@/lib/server/world';
import { isRole } from '@/services/roles';

const PROVIDERS = new Set(['oneid', 'eimzo', 'demo']);

export async function POST(req: Request) {
  const off = disabled();
  if (off) return off;
  if (!sameOrigin(req)) return error(403, "So'rov boshqa saytdan", 'cross_origin');
  const body = await readJson(req, 10_000);
  if (!body) return error(400, "Noto'g'ri so'rov", 'bad_request');
  const ip = clientIp(req);
  // shu brauzerdagi oldingi sessiya (foydalanuvchi almashtirish) muvaffaqiyatli kirishdan keyin yopiladi
  const previous = await getSession(req);
  const provider = typeof body.provider === 'string' ? body.provider : null;

  if (provider) {
    if (!PROVIDERS.has(provider)) return error(400, "Noma'lum kirish usuli", 'bad_request');
    if (!demoEnabled()) return error(403, "Demo kirish o'chirilgan", 'demo_disabled');
    const user = typeof body.userId === 'string' ? findUser(body.userId) : undefined;
    if (!user) return error(404, 'Bunday foydalanuvchi topilmadi', 'unknown_user');
    let role: Role | null = defaultRole(user);
    if (body.role !== undefined && body.role !== null) {
      if (!isRole(body.role) || !user.roles.includes(body.role)) return error(403, "Bu rol foydalanuvchiga berilmagan", 'forbidden');
      role = body.role;
    }
    const token = await createSession(user, role, req);
    if (previous) await deleteSession(previous.id);
    await writeAudit({ userId: user.id, role, orgId: user.orgId ?? null, command: `auth.login.${provider}`, commandId: null, args: null }, true, null).catch(() => {});
    return json({ ok: true, user: publicUser(user), role }, 200, { 'Set-Cookie': sessionCookie(token) });
  }

  const username = typeof body.username === 'string' ? body.username.trim().slice(0, 100) : '';
  const password = typeof body.password === 'string' ? body.password : '';
  const code = typeof body.code === 'string' ? body.code.trim() : '';
  if (!username) return error(400, 'Loginni kiriting', 'bad_request');
  const wait = loginBlocked(ip, username);
  if (wait) return error(429, `Urinishlar juda ko'p — ${Math.ceil(wait / 60)} daqiqadan keyin qayta urinib ko'ring`, 'rate_limited', { 'Retry-After': String(wait) });

  const user = findUserByLogin(username);
  const reject = async (status: number, message: string, code: string) => {
    recordLoginFailure(ip, username);
    await writeAudit({ userId: user?.id ?? null, role: null, orgId: null, command: 'auth.login', commandId: null, args: { username } }, false, message).catch(() => {});
    return error(status, message, code);
  };
  if (!user) return reject(401, 'Bunday foydalanuvchi topilmadi', 'unknown_user');
  if (password.length < 4) return reject(401, "Parol kamida 4 belgi bo'lishi kerak", 'bad_password');
  if (code !== DEMO_2FA_CODE) return reject(401, "Kod noto'g'ri", 'bad_code');

  recordLoginSuccess(username);
  const role = defaultRole(user);
  const token = await createSession(user, role, req);
  if (previous) await deleteSession(previous.id);
  await writeAudit({ userId: user.id, role, orgId: user.orgId ?? null, command: 'auth.login', commandId: null, args: { username } }, true, null).catch(() => {});
  return json({ ok: true, user: publicUser(user), role }, 200, { 'Set-Cookie': sessionCookie(token) });
}
