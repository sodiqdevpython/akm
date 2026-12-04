// GET /api/auth/me → { user, role } yoki 401 (sessiya yo'q/muddati tugagan).
import { clearedSessionCookie, getSession, publicUser } from '@/lib/server/auth';
import { disabled, error, json, UNAUTHORIZED } from '@/lib/server/http';

export async function GET(req: Request) {
  const off = disabled();
  if (off) return off;
  const session = await getSession(req, { touch: true });
  if (!session) return error(401, UNAUTHORIZED, 'unauthorized', { 'Set-Cookie': clearedSessionCookie() });
  return json({ ok: true, user: publicUser(session.user), role: session.role, expiresAt: session.expiresAt.toISOString() });
}
