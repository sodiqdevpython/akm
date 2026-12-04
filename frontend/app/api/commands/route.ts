// POST /api/commands — { name, args, undef?, seed, baseVersion } → { ok, version, changes, result } (yoki xato).
import { disabled, error, json, readJson, requirePrincipal } from '@/lib/server/http';
import { executeCommand } from '@/lib/server/commands';

export async function POST(req: Request) {
  const off = disabled();
  if (off) return off;
  const auth = await requirePrincipal(req);
  if (auth instanceof Response) return auth;
  const body = await readJson(req);
  if (!body) return error(400, "Noto'g'ri so'rov", 'bad_request');
  const r = await executeCommand(auth.principal, body);
  return json(r.body, r.status);
}
