"""Sessiya muddati va tanlangan rol.

Sessiya — Django'ning bazadagi sessiyasi (PostgreSQL). Qoidalar (reja 4.0, 9-bo'lim):
  • mutlaq muddat 8 soat (`SESSION_COOKIE_AGE`) — kirish paytidan; faollik uni surmaydi;
  • faoliyatsizlik 30 daqiqa (`AKM_SESSION_IDLE_SECONDS`) — har faol so'rov hisoblagichni yangilaydi (bazaga ko'pi
    bilan `AKM_SESSION_TOUCH_SECONDS` da bir marta yoziladi); `X-AKM-Background: 1` sarlavhali fon so'rovi (polling)
    yangilamaydi — aks holda ochiq qolgan oyna sessiyani abadiy tirik saqlardi;
  • «Meni eslab qol» (`remember`) bilan kirilsa — mutlaq muddat ham, faoliyatsizlik chegarasi ham
    `AKM_SESSION_REMEMBER_SECONDS` (standart 7 kun): brauzer yopilib, keyin qaytilsa ham qayta kirish shart emas;
  • vaqt — faqat server soati.
Bir nechta roli bor foydalanuvchi rolni tanlaydi; tanlov sessiyada turadi va har so'rovda foydalanuvchining joriy
rollari bilan qayta tekshiriladi.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.auth.models import AnonymousUser
from django.http import HttpRequest, HttpResponse
from django.utils import timezone

STARTED_KEY = "akm_started"  # kirish vaqti (epoch soniya)
SEEN_KEY = "akm_seen"  # oxirgi faol so'rov vaqti
ROLE_KEY = "akm_role"  # tanlangan rol
REMEMBER_KEY = "akm_remember"  # «Meni eslab qol» bilan kirilgan
BACKGROUND_HEADER = "X-AKM-Background"


def _now() -> int:
    return int(timezone.now().timestamp())


def default_role(user: Any) -> str | None:
    """Bitta rolli foydalanuvchida rol darhol ma'lum; ko'p rollida — tanlanmaguncha yo'q."""
    roles = list(getattr(user, "roles", None) or [])
    return roles[0] if len(roles) == 1 else None


def role_of(user: Any, session: Any) -> str | None:
    """Sessiyada tanlangan rol — faqat foydalanuvchida shu rol hozir ham bo'lsa."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    roles = list(getattr(user, "roles", None) or [])
    chosen = session.get(ROLE_KEY) if session is not None else None
    if chosen in roles:
        return chosen
    return roles[0] if len(roles) == 1 else None


def current_role(request: Any) -> str | None:
    """Joriy so'rovning roli (DRF `Request` yoki Django `HttpRequest`). Rol tanlanmagan bo'lsa — None."""
    return role_of(getattr(request, "user", None), getattr(request, "session", None))


def _limits(session: Any) -> tuple[int, int]:
    """(mutlaq muddat, faoliyatsizlik chegarasi) soniyalarda — «Meni eslab qol» bo'lsa uzoq."""
    if session.get(REMEMBER_KEY) is True:
        remember = int(settings.AKM_SESSION_REMEMBER_SECONDS)
        return remember, remember
    return int(settings.SESSION_COOKIE_AGE), int(settings.AKM_SESSION_IDLE_SECONDS)


def start(request: HttpRequest, user: Any, *, remember: bool = False) -> None:
    """Muvaffaqiyatli kirishdan keyin (`django.contrib.auth.login` dan so'ng): muddatlar va standart rol."""
    now = timezone.now()
    session = request.session
    session[STARTED_KEY] = session[SEEN_KEY] = int(now.timestamp())
    if remember:
        session[REMEMBER_KEY] = True
    else:
        session.pop(REMEMBER_KEY, None)
    role = default_role(user)
    if role:
        session[ROLE_KEY] = role
    else:
        session.pop(ROLE_KEY, None)
    # mutlaq muddat: bazadagi yozuv va cookie aynan shu vaqtda tugaydi (keyingi saqlashlar uni surmaydi)
    session.set_expiry(now + timedelta(seconds=_limits(session)[0]))


def select_role(request: Any, role: str) -> None:
    request.session[ROLE_KEY] = role


def expiry(session: Any) -> tuple[datetime, datetime]:
    """(mutlaq muddat, faoliyatsizlik bo'yicha muddat) — ikkinchisi birinchisidan oshmaydi."""
    tz = timezone.get_current_timezone()
    absolute_limit, idle_limit = _limits(session)
    absolute = int(session[STARTED_KEY]) + absolute_limit
    idle = min(int(session[SEEN_KEY]) + idle_limit, absolute)
    return datetime.fromtimestamp(absolute, tz), datetime.fromtimestamp(idle, tz)


def _alive(session: Any, now: int) -> bool:
    started, seen = session.get(STARTED_KEY), session.get(SEEN_KEY)
    if not isinstance(started, int) or not isinstance(seen, int):
        return False
    absolute_limit, idle_limit = _limits(session)
    return now - started < absolute_limit and now - seen <= idle_limit


class SessionLifetimeMiddleware:
    """Sessiya muddatini har so'rovda tekshiradi (AuthenticationMiddleware'dan keyin turadi).

    Muddati o'tgan sessiya bazadan o'chiriladi, cookie tozalanadi va so'rov tizimga kirmagan deb davom etadi —
    ochiq endpointlar ishlayveradi, himoyalanganlari 401 (`session_expired`) qaytaradi."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        cookie = request.COOKIES.get(settings.SESSION_COOKIE_NAME)
        if cookie:
            self._enforce(request, cookie)
        return self.get_response(request)

    def _enforce(self, request: HttpRequest, cookie: str) -> None:
        session = request.session
        if SESSION_KEY not in session:
            if session.session_key is None:
                # cookie bor, sessiya yuklanmadi: bazadagi muddati o'tgan yoki bunday sessiya yo'q.
                # Muddati o'tgan yozuv shu zahoti o'chiriladi (soat orqaga surilsa ham qayta tirilmasin).
                session.delete(cookie)
                request.akm_session_expired = True  # type: ignore[attr-defined]
            return

        now = _now()
        if STARTED_KEY not in session and SEEN_KEY not in session:
            # sessiya kirish endpointimizdan tashqarida ochilgan (masalan testdagi `client.force_login`):
            # muddat birinchi ko'rilgan paytdan hisoblanadi. Sessiya ma'lumoti serverda — mijoz uni o'zgartira olmaydi.
            session[STARTED_KEY] = session[SEEN_KEY] = now
            session.set_expiry(timezone.now() + timedelta(seconds=settings.SESSION_COOKIE_AGE))
        if not _alive(session, now) or not request.user.is_authenticated:
            # muddat o'tgan yoki foydalanuvchi endi kira olmaydi (faol emas, paroli o'zgargan)
            expired = not _alive(session, now)
            session.flush()
            request.user = AnonymousUser()
            if expired:
                request.akm_session_expired = True  # type: ignore[attr-defined]
            return

        if now - session[SEEN_KEY] >= settings.AKM_SESSION_TOUCH_SECONDS and request.headers.get(BACKGROUND_HEADER) != "1":
            session[SEEN_KEY] = now
