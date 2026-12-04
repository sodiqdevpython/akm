"""Tizim sozlamalarini o'qish: `GET /api/settings/system`.

Spetsifikatsiya: docs/submissions-spec.md, 17-bo'lim («O'qish API'si», «Sozlama»): rol tanlagan istalgan foydalanuvchi
(`ANY_ROLE`); tizimga kirmagan — 401, rol tanlanmagan — 403 `role_required`. Javob:
`{"validationEnabled": bool, "updatedAt": ISO vaqt}`. Yozuv bo'lmasa — yoqilgan hisoblanadi; keshlanmaydi.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from rest_framework.test import APIClient

from apps.core.models import SystemSettings

from .utils import logged_in

pytestmark = pytest.mark.django_db

URL = "/api/settings/system"


def read(client: APIClient) -> dict[str, object]:
    r = client.get(URL)
    assert r.status_code == 200, r.content
    return r.json()


def test_kirmagan_mijoz_401() -> None:
    r = APIClient().get(URL)
    assert r.status_code == 401


def test_rol_tanlanmagan_403_role_required() -> None:
    client = logged_in("admin", ["manager", "leader"])
    r = client.get(URL)
    assert r.status_code == 403
    assert r.json()["code"] == "role_required"


@pytest.mark.parametrize("role", ["akm", "manager", "leader"])
def test_istalgan_rol_oqiydi(role: str) -> None:
    body = read(logged_in(f"foydalanuvchi-{role}", [role]))
    assert set(body) == {"validationEnabled", "updatedAt"}
    assert body["validationEnabled"] is True
    assert isinstance(body["updatedAt"], str)
    assert datetime.fromisoformat(body["updatedAt"]).tzinfo is not None


def test_tanlangan_rol_bilan_kop_rolli_foydalanuvchi_oqiydi() -> None:
    assert read(logged_in("admin", ["manager", "leader"], role="leader"))["validationEnabled"] is True


def test_yozuv_bolmasa_yoqilgan() -> None:
    assert not SystemSettings.objects.exists()  # yozuv birinchi murojaatda yaratiladi (oldindan yo'q)
    assert read(logged_in("kosonsoy", ["akm"]))["validationEnabled"] is True


def test_ochirilgan_belgi_korinadi_va_keshlanmaydi() -> None:
    client = logged_in("kosonsoy", ["akm"])
    assert read(client)["validationEnabled"] is True
    SystemSettings.objects.update_or_create(pk=1, defaults={"validation_enabled": False})
    body = read(client)
    assert body["validationEnabled"] is False
    row = SystemSettings.objects.get(pk=1)
    assert datetime.fromisoformat(body["updatedAt"]) == row.updated_at
    SystemSettings.objects.filter(pk=1).update(validation_enabled=True)
    assert read(client)["validationEnabled"] is True
