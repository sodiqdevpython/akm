// POST /api/admin/reset-demo — demo ma'lumotlarini tiklash (faqat boshqaruvchi va faqat demo rejimida:
// NEXT_PUBLIC_DEMO !== '0'). Jonli sayt soati baza yaratilgan kunga bog'langan (meta.epoch) — muddatlar o'tib ketgach,
// demoni shu bilan "bugun"dan qayta boshlash mumkin. Barcha foydalanuvchilar ma'lumotlari tiklanadi, boshqa sessiyalar
// yopiladi; audit jurnali saqlanadi. Javob: { ok, version, epoch }.
import { demoEnabled } from '@/lib/server/config';
import { disabled, error, json, requirePrincipal } from '@/lib/server/http';
import { exclusive, resetDemo } from '@/lib/server/world';

export async function POST(req: Request) {
  const off = disabled();
  if (off) return off;
  const auth = await requirePrincipal(req);
  if (auth instanceof Response) return auth;
  const { principal, session } = auth;
  if (principal.role !== 'manager') return error(403, "Bu amal uchun ruxsat yo'q", 'forbidden');
  if (!demoEnabled()) return error(403, "Demo amallari o'chirilgan", 'demo_disabled');
  try {
    // amallar bilan navbatda — yarim bajarilgan amal eski davr ustiga yozilib qolmasin
    const r = await exclusive(() => resetDemo({ userId: principal.userId, role: principal.role, orgId: principal.orgId }, session.id));
    return json({ ok: true, version: r.version, epoch: new Date(r.epochMs).toISOString() });
  } catch (e) {
    console.error('[reset-demo] xato:', e);
    return error(500, "Demo ma'lumotlarini tiklab bo'lmadi — birozdan keyin qayta urinib ko'ring", 'db_error');
  }
}
