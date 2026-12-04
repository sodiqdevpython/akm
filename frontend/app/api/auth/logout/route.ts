// POST /api/auth/logout — sessiya o'chiriladi, cookie tozalanadi.
import { clearedSessionCookie, deleteSession, getSession, sameOrigin } from '@/lib/server/auth';
import { disabled, error, json } from '@/lib/server/http';
import { writeAudit } from '@/lib/server/world';

export async function POST(req: Request) {
  const off = disabled();
  if (off) return off;
  if (!sameOrigin(req)) return error(403, "So'rov boshqa saytdan", 'cross_origin');
  const session = await getSession(req);
  if (session) {
    await deleteSession(session.id);
    await writeAudit({ userId: session.user.id, role: session.role, orgId: session.user.orgId ?? null, command: 'auth.logout', commandId: null, args: null }, true, null).catch(() => {});
  }
  return json({ ok: true }, 200, { 'Set-Cookie': clearedSessionCookie() });
}
