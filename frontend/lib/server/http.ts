// Route handler'lar uchun umumiy yordamchilar (Web Request/Response — testlarda to'g'ridan-to'g'ri chaqiriladi).
import { backendEnabled } from './config';
import { getSession, principalOf, sameOrigin, type SessionInfo } from './auth';
import type { Principal } from './policy';

export const NO_STORE = { 'Cache-Control': 'no-store' };

export function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return Response.json(body, { status, headers: { ...NO_STORE, ...headers } });
}

export function error(status: number, message: string, code = 'error', headers: Record<string, string> = {}): Response {
  return json({ ok: false, error: message, code }, status, headers);
}

export const UNAUTHORIZED = 'Sessiya muddati tugagan — qayta kiring';

/** Backend o'chiq bo'lsa — 404 javob (mijoz lokal rejimda ishlaydi) */
export function disabled(): Response | null {
  return backendEnabled() ? null : error(404, "Backend o'chiq", 'backend_disabled');
}

export async function readJson(req: Request, maxBytes = 4_000_000): Promise<Record<string, unknown> | null> {
  const len = Number(req.headers.get('content-length') ?? 0);
  if (len > maxBytes) return null;
  try {
    const text = await req.text();
    if (text.length > maxBytes) return null;
    const v = JSON.parse(text) as unknown;
    return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

/** Sessiya va tanlangan rol talab qilinadi; aks holda tayyor xato javobi */
export async function requirePrincipal(req: Request, opts: { touch?: boolean } = {}): Promise<{ session: SessionInfo; principal: Principal } | Response> {
  if (req.method !== 'GET' && !sameOrigin(req)) return error(403, "So'rov boshqa saytdan", 'cross_origin');
  const session = await getSession(req, { touch: opts.touch ?? true });
  if (!session) return error(401, UNAUTHORIZED, 'unauthorized');
  const principal = principalOf(session);
  if (!principal) return error(403, 'Avval rolni tanlang', 'role_required');
  return { session, principal };
}
