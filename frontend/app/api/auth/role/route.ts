// POST /api/auth/role { role } — ko'p rolli foydalanuvchi rolni tanlaydi (faqat o'ziga berilgan rollardan).
import { getSession, publicUser, sameOrigin, setSessionRole } from '@/lib/server/auth';
import { disabled, error, json, readJson, UNAUTHORIZED } from '@/lib/server/http';
import { isRole } from '@/services/roles';

export async function POST(req: Request) {
  const off = disabled();
  if (off) return off;
  if (!sameOrigin(req)) return error(403, "So'rov boshqa saytdan", 'cross_origin');
  const session = await getSession(req, { touch: true });
  if (!session) return error(401, UNAUTHORIZED, 'unauthorized');
  const body = await readJson(req, 1000);
  const role = body?.role;
  if (!isRole(role) || !session.user.roles.includes(role)) return error(403, "Bu rol sizga berilmagan", 'forbidden');
  await setSessionRole(session.id, role);
  return json({ ok: true, user: publicUser(session.user), role });
}
