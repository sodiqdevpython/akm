// GET /api/audit?limit=50 — audit jurnalining so'nggi yozuvlari (faqat boshqaruvchi). Argumentlar qaytarilmaydi.
import { sql } from 'drizzle-orm';
import { disabled, error, json, requirePrincipal } from '@/lib/server/http';
import { getDb, rows } from '@/lib/server/db';

export async function GET(req: Request) {
  const off = disabled();
  if (off) return off;
  const auth = await requirePrincipal(req, { touch: false });
  if (auth instanceof Response) return auth;
  if (auth.principal.role !== 'manager') return error(403, "Bu amal uchun ruxsat yo'q", 'forbidden');
  const limit = Math.min(500, Math.max(1, Number(new URL(req.url).searchParams.get('limit')) || 50));
  const { db } = await getDb();
  const list = await rows(
    db,
    sql`SELECT id::float8 AS id, at, user_id, role, org_id, command, ok, error, changed, version::float8 AS version
        FROM audit_log ORDER BY id DESC LIMIT ${limit}`,
  );
  return json({ ok: true, entries: list });
}
