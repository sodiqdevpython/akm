"""Bosh URL konfiguratsiyasi. Barcha API yo'llari `/api/` ostida, oxirida "/" yo'q."""

from __future__ import annotations

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import IndexView

urlpatterns = [
    path("", IndexView.as_view(), name="index"),
    # Django admin — tizim sozlamalari («Jadval tekshiruvi yoqilgan»), faqat boshqaruvchi. Oxiridagi "/" bilan: /admin/
    path("admin/", admin.site.urls),
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.organizations.urls")),
    path("api/", include("apps.templates.urls")),
    path("api/", include("apps.campaigns.urls")),
    path("api/", include("apps.submissions.urls")),
    path("api/", include("apps.review.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.analytics.urls")),
    path("api/", include("apps.staff.urls")),
    path("api/", include("apps.passports.urls")),
    path("api/engine/", include("apps.engine_api.urls")),
    # API shartnomasi (OpenAPI) — frontend TS turlari shundan yaratiladi
    path("api/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

handler404 = "apps.core.exceptions.not_found"
handler500 = "apps.core.exceptions.server_error"
