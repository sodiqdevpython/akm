// GET /api/akm/results?campaigns=<id>,<id>… → { ok, version, regionId, results: { [campaignId]: RegionCampaignResults | null } }
// Faqat AKM: o'z hududi (tashkilotining regionId) bo'yicha har bir tashkilotning bali, o'rni, to'ldirilganligi,
// o'z vaqtidaligi va shakllar holati soni — hisobot qiymatlari, izohlar, biriktirmalar yuborilmaydi.
import { disabled, error, json, requirePrincipal } from '@/lib/server/http';
import { regionResults } from '@/lib/server/results';
import { worldSnapshot } from '@/lib/server/world';

const MAX_CAMPAIGNS = 30;

export async function GET(req: Request) {
  const off = disabled();
  if (off) return off;
  const auth = await requirePrincipal(req, { touch: req.headers.get('x-akm-background') !== '1' });
  if (auth instanceof Response) return auth;
  const { principal } = auth;
  if (principal.role !== 'akm') return error(403, "Bu amal uchun ruxsat yo'q", 'forbidden');
  const url = new URL(req.url);
  const ids = [...new Set([...url.searchParams.getAll('campaigns'), ...url.searchParams.getAll('campaign')].flatMap((v) => v.split(',')).map((v) => v.trim()).filter(Boolean))];
  if (!ids.length || ids.length > MAX_CAMPAIGNS || ids.some((id) => id.length > 200)) return error(400, "Noto'g'ri so'rov", 'bad_request');
  const { state } = await worldSnapshot();
  const regionId = principal.orgId ? state.orgs[principal.orgId]?.regionId : undefined;
  if (!regionId) return error(404, 'Tashkilot topilmadi', 'not_found');
  const { version, results } = await regionResults(regionId, ids);
  return json({ ok: true, version, regionId, results });
}
