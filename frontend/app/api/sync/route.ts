// GET /api/sync?since=<versiya> → { version, epoch, changes, scope } — shu versiyadan keyingi o'zgarishlar.
// O'qish qamrovi (services/visibility.ts): boshqaruvchi va rahbar — hammasi (scope: null); AKM — faqat o'z (viloyat AKM:
// o'zi + tumanlari) hisobotlari, o'z bildirishnomalari va moderatsiya so'rovlari, qamrovdan tashqaridagi tashkilotlar —
// faqat ma'lumotnoma maydonlari. Versiya global: qamrovdan tashqaridagi yozuvlar shunchaki tushirib qoldiriladi.
// `scope` o'zgarsa (masalan, tuman boshqa viloyatga ko'chirildi) — mijoz since=0 bilan to'liq qayta sinxronlanadi.
// `x-akm-background: 1` — fon so'rovi (sessiya faoliyatsizlik hisoblagichini uzaytirmaydi).
import { disabled, error, json, requirePrincipal } from '@/lib/server/http';
import { ownerOf, readMeta, selectChanges, worldSnapshot } from '@/lib/server/world';
import { readScopeFor, scopeChanges } from '@/services/visibility';

export async function GET(req: Request) {
  const off = disabled();
  if (off) return off;
  const auth = await requirePrincipal(req, { touch: req.headers.get('x-akm-background') !== '1' });
  if (auth instanceof Response) return auth;
  const raw = new URL(req.url).searchParams.get('since') ?? '0';
  const since = Number(raw);
  if (!Number.isInteger(since) || since < 0) return error(400, "Noto'g'ri versiya", 'bad_request');
  const { principal } = auth;
  const meta = await readMeta();
  // AKM qamrovi joriy tashkilotlar tuzilmasidan (ko'chirish/yangi tashkilot — bazadagi o'zgarishlar bilan) aniqlanadi;
  // dunyo kamida shu versiyagacha yangilanadi (o'chirilgan yozuvlar egalari ham ma'lum bo'ladi)
  const scope = principal.role === 'akm' ? readScopeFor(principal, (await worldSnapshot()).state.orgs) : null;
  const epoch = new Date(meta.epochMs).toISOString();
  if (since > meta.version) return json({ version: meta.version, epoch, changes: [], scope, reset: true });
  const changes = since === meta.version ? [] : await selectChanges(since, meta.version);
  return json({ version: meta.version, epoch, changes: scopeChanges(changes, scope, ownerOf), scope });
}
