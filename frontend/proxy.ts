// Next 16 Proxy (avvalgi middleware): himoyalangan bo'limlarga (/akm, /manager, /leader) sessiya cookie'siz
// kelgan so'rov /login?next=… ga yo'naltiriladi. Bu faqat optimistik tekshiruv (cookie bormi) — haqiqiy tekshiruv
// API'da (sessiya bazada, rol va ruxsatlar har amalda). Backend o'chiq bo'lsa (production'da DATABASE_URL yo'q) —
// hech narsa qilinmaydi: ilova avvalgidek mijoz demo sessiyasi bilan ishlaydi.
import { NextResponse, type NextRequest } from 'next/server';
import { SESSION_COOKIE, backendEnabled } from '@/lib/server/config';
import { loginWithNext } from '@/components/shell/nextPath';

export function proxy(request: NextRequest) {
  if (!backendEnabled()) return NextResponse.next();
  if (request.cookies.get(SESSION_COOKIE)?.value) return NextResponse.next();
  const { pathname, search } = request.nextUrl;
  return NextResponse.redirect(new URL(loginWithNext(pathname + search), request.url));
}

export const config = {
  matcher: ['/akm/:path*', '/manager/:path*', '/leader/:path*'],
};
