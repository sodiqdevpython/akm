"""Django admin (`/admin/`) — tizim sozlamalari (jadval tekshiruvini vaqtincha o'chirish).

Spetsifikatsiya: docs/submissions-spec.md, 17-bo'lim («O'zgartirish — Django admin», «Sozlama»):
- kirish faqat faol boshqaruvchiga (`is_staff` = faol + `manager`); AKM va rahbar login sahifasidan o'tmaydi, tizimga
  kirgan bo'lsa ham admin sahifalari login sahifasiga yo'naltiradi;
- admin login sahifasi `/api/auth/login` dagi urinishlar cheklovidan o'tadi (xato — `LoginAttempt`; chegara oshsa
  «Urinishlar juda ko'p…», parol to'g'ri bo'lsa ham);
- faqat «Tizim sozlamalari»: ro'yxat → yagona yozuvning tahrir sahifasi; qo'shish va o'chirish yo'q;
- belgi o'zgarsa — audit `settings.system_update` (`before` / `after`: `{"validation_enabled": …}`, kim — admin
  foydalanuvchi); o'zgarishsiz saqlash audit yozmaydi; `updated_by` — saqlagan foydalanuvchi;
- yozuv o'chirilmaydi (`SystemSettingsNotDeletable`).
"""

from __future__ import annotations

import html
from typing import Any

import pytest
from django.conf import settings
from django.test import Client
from rest_framework.test import APIClient

from apps.core.models import AuditLog, LoginAttempt, SystemSettings, SystemSettingsNotDeletable, User
from apps.core.tests.utils import PASSWORD, create_user, do_login

pytestmark = pytest.mark.django_db

ADMIN = "/admin/"
LOGIN = "/admin/login/"
CHANGELIST = "/admin/core/systemsettings/"
ADD = "/admin/core/systemsettings/add/"
MANAGER = "boshqaruvchi"
BAD = "notogri-parol"
THROTTLED = "Urinishlar juda ko'p"


def change_url(pk: int = 1) -> str:
    return f"/admin/core/systemsettings/{pk}/change/"


def delete_url(pk: int = 1) -> str:
    return f"/admin/core/systemsettings/{pk}/delete/"


def admin_login(client: Client, login: str, password: str = PASSWORD, **extra: Any) -> Any:
    return client.post(LOGIN, {"username": login, "password": password, "next": ADMIN}, **extra)


def page_text(response: Any) -> str:
    return html.unescape(response.content.decode())


def redirected_to_login(response: Any) -> bool:
    return response.status_code == 302 and response["Location"].startswith(LOGIN)


def admin_client(login: str = MANAGER, roles: tuple[str, ...] = ("manager",)) -> Client:
    """Boshqaruvchi yaratadi va admin login sahifasi orqali kiritadi."""
    create_user(login, roles)
    client = Client()
    r = admin_login(client, login)
    assert r.status_code == 302, page_text(r)
    return client


def api_client(login: str, roles: tuple[str, ...]) -> APIClient:
    """Foydalanuvchi yaratadi va `/api/auth/login` orqali kiritadi (bitta rolli — rol o'zi tanlanadi)."""
    create_user(login, roles)
    client = APIClient()
    r = do_login(client, login)
    assert r.status_code == 200, r.content
    return client


def the_row() -> SystemSettings:
    return SystemSettings.objects.get(pk=1)


def save_flag(client: Client, enabled: bool) -> Any:
    data: dict[str, str] = {"_save": "Saqlash"}
    if enabled:
        data["validation_enabled"] = "on"
    return client.post(change_url(), data)


def settings_audit() -> list[AuditLog]:
    return list(AuditLog.objects.filter(action="settings.system_update").order_by("id"))


# ───────────── kirish ─────────────


def test_kirmagan_mijoz_login_sahifasiga_yonaltiriladi() -> None:
    client = Client()
    for url in (ADMIN, CHANGELIST, change_url()):
        assert redirected_to_login(client.get(url)), url


def test_login_sahifasi_ochiladi() -> None:
    assert Client().get(LOGIN).status_code == 200


@pytest.mark.parametrize("role", ["akm", "leader"])
def test_api_orqali_kirgan_akm_va_rahbar_admin_sahifalarini_ochmaydi(role: str) -> None:
    client = api_client(f"foydalanuvchi-{role}", (role,))
    assert client.get("/api/auth/me").status_code == 200  # tizimga kirgan
    for url in (ADMIN, CHANGELIST, change_url()):
        assert redirected_to_login(client.get(url)), url


@pytest.mark.parametrize("role", ["akm", "leader"])
def test_akm_va_rahbar_admin_login_sahifasidan_otmaydi(role: str) -> None:
    login = f"foydalanuvchi-{role}"
    create_user(login, (role,))
    client = Client()
    r = admin_login(client, login)
    assert r.status_code == 200  # forma xato bilan qaytadi
    assert r.context["form"].errors
    assert redirected_to_login(client.get(ADMIN))


def test_boshqaruvchi_admin_login_sahifasi_orqali_kiradi() -> None:
    create_user(MANAGER, ("manager",))
    client = Client()
    r = admin_login(client, MANAGER)
    assert r.status_code == 302
    assert r["Location"] == ADMIN
    assert client.get(ADMIN).status_code == 200


def test_boshqaruvchi_bosh_sahifa_va_sozlamalar_sahifasini_ochadi() -> None:
    client = admin_client()
    assert client.get(ADMIN).status_code == 200
    SystemSettings.objects.get_or_create(pk=1)
    r = client.get(change_url())
    assert r.status_code == 200
    assert "Jadval tekshiruvi yoqilgan" in page_text(r)


def test_api_orqali_kirgan_boshqaruvchi_ham_admin_ochadi() -> None:
    client = api_client(MANAGER, ("manager",))
    assert client.get(ADMIN).status_code == 200


def test_bir_nechta_rolli_boshqaruvchi_ham_kiradi() -> None:
    """`is_staff` — faol + `manager` roli bor (tanlangan rol emas)."""
    client = admin_client("admin-rahbar", ("manager", "leader"))
    assert client.get(ADMIN).status_code == 200


def test_faol_bolmagan_boshqaruvchi_kira_olmaydi() -> None:
    create_user(MANAGER, ("manager",), is_active=False)
    client = Client()
    r = admin_login(client, MANAGER)
    assert r.status_code == 200
    assert r.context["form"].errors
    assert redirected_to_login(client.get(ADMIN))


def test_faolsizlantirilgan_boshqaruvchi_admin_ochmaydi() -> None:
    client = admin_client()
    User.objects.filter(login=MANAGER).update(is_active=False)
    assert redirected_to_login(client.get(ADMIN))


def test_admin_da_faqat_tizim_sozlamalari() -> None:
    r = admin_client().get(ADMIN)
    models = [(app["app_label"], model["object_name"]) for app in r.context["app_list"] for model in app["models"]]
    # docs/admin-spec.md, 0-bo'lim (2026-11-23: hamma jadval admin'da — to'liq CRUD): asosiy bo'limlar bor, «Groups» yo'q
    assert ("auth", "Group") not in models
    assert set(models) >= {
        ("core", "SystemSettings"),
        ("core", "User"),
        ("organizations", "Organization"),
        ("organizations", "Region"),
        ("report_templates", "Template"),
        ("campaigns", "Campaign"),
        ("submissions", "Submission"),
        ("notifications", "Notification"),
        ("core", "AuditLog"),
    }


# ───────────── admin login: urinishlar cheklovi ─────────────


def test_admin_login_xato_parol_loginattempt_ga_yoziladi() -> None:
    create_user(MANAGER, ("manager",))
    client = Client()
    r = admin_login(client, MANAGER, BAD, REMOTE_ADDR="203.0.113.7")
    assert r.status_code == 200
    assert r.context["form"].errors
    assert LoginAttempt.objects.count() == 1
    assert LoginAttempt.objects.get().ip == "203.0.113.7"
    assert redirected_to_login(client.get(ADMIN))


def test_admin_login_chegaradan_keyin_togri_parol_ham_rad_etiladi() -> None:
    create_user(MANAGER, ("manager",))
    client = Client()
    limit = settings.AKM_LOGIN_MAX_FAILURES_PER_USER
    for i in range(limit):
        r = admin_login(client, MANAGER, BAD)
        assert r.status_code == 200, f"{i + 1}-urinish"
        assert THROTTLED not in page_text(r), f"{i + 1}-urinish"
    assert LoginAttempt.objects.count() == limit

    r = admin_login(client, MANAGER)  # parol TO'G'RI
    assert r.status_code == 200
    assert THROTTLED in page_text(r)
    assert redirected_to_login(client.get(ADMIN))
    # cheklov umumiy: API orqali ham to'silgan
    assert do_login(APIClient(), MANAGER).status_code == 429


def test_api_dagi_xatolar_admin_login_ni_ham_tosadi() -> None:
    """Admin login sahifasi `/api/auth/login` bilan BIR XIL cheklovdan o'tadi."""
    create_user(MANAGER, ("manager",))
    api = APIClient()
    for _ in range(settings.AKM_LOGIN_MAX_FAILURES_PER_USER):
        assert do_login(api, MANAGER, BAD).status_code == 401
    client = Client()
    r = admin_login(client, MANAGER)
    assert r.status_code == 200
    assert THROTTLED in page_text(r)
    assert redirected_to_login(client.get(ADMIN))


def test_admin_login_ip_boyicha_ham_cheklanadi() -> None:
    create_user(MANAGER, ("manager",))
    client = Client()
    for i in range(settings.AKM_LOGIN_MAX_FAILURES_PER_IP):
        assert admin_login(client, f"taxmin-{i}", BAD, REMOTE_ADDR="203.0.113.7").status_code == 200
    r = admin_login(client, MANAGER, REMOTE_ADDR="203.0.113.7")
    assert THROTTLED in page_text(r)
    # boshqa IP'dan kira oladi
    assert admin_login(Client(), MANAGER, REMOTE_ADDR="198.51.100.20").status_code == 302


# ───────────── ro'yxat, qo'shish, o'chirish ─────────────


def test_royxat_yagona_yozuv_sahifasiga_yonaltiradi() -> None:
    client = admin_client()
    r = client.get(CHANGELIST)
    assert r.status_code == 302
    assert r["Location"] == change_url()
    assert SystemSettings.objects.count() == 1  # yozuv bo'lmasa — yaratiladi
    assert the_row().validation_enabled is True  # standart


def test_royxat_mavjud_yozuvni_qayta_yaratmaydi() -> None:
    SystemSettings.objects.create(pk=1, validation_enabled=False)
    r = admin_client().get(CHANGELIST)
    assert r["Location"] == change_url()
    assert SystemSettings.objects.count() == 1
    assert the_row().validation_enabled is False


def test_yangi_yozuv_qoshib_bolmaydi() -> None:
    client = admin_client()
    client.get(CHANGELIST)
    assert client.get(ADD).status_code in (403, 404)
    assert client.post(ADD, {"validation_enabled": "on", "_save": "Saqlash"}).status_code in (403, 404)
    assert SystemSettings.objects.count() == 1


def test_ozgartirish_sahifasida_qoshish_va_ochirish_tugmasi_yoq() -> None:
    client = admin_client()
    client.get(CHANGELIST)
    context = client.get(change_url()).context
    assert context["has_add_permission"] is False
    assert context["has_delete_permission"] is False


def test_admin_orqali_ochirib_bolmaydi() -> None:
    client = admin_client()
    client.get(CHANGELIST)
    assert client.get(delete_url()).status_code in (403, 404)
    assert client.post(delete_url(), {"post": "yes"}).status_code in (403, 404)
    assert SystemSettings.objects.filter(pk=1).exists()


def test_model_delete_istisno_beradi() -> None:
    row = SystemSettings.objects.create(pk=1)
    with pytest.raises(SystemSettingsNotDeletable):
        row.delete()
    assert SystemSettings.objects.filter(pk=1).exists()


# ───────────── belgini o'zgartirish va audit ─────────────


def test_ochirish_audit_va_updated_by() -> None:
    client = admin_client()
    client.get(CHANGELIST)
    assert settings_audit() == []

    r = save_flag(client, False)
    assert r.status_code == 302
    row = the_row()
    assert row.validation_enabled is False
    manager = User.objects.get(login=MANAGER)
    assert row.updated_by_id == manager.pk

    (entry,) = settings_audit()
    assert entry.before == {"validation_enabled": True}
    assert entry.after == {"validation_enabled": False}
    assert entry.actor_id == manager.pk


def test_qayta_yoqish_ham_audit_yozadi() -> None:
    client = admin_client()
    client.get(CHANGELIST)
    save_flag(client, False)
    save_flag(client, True)
    assert the_row().validation_enabled is True
    entries = settings_audit()
    assert [(e.before, e.after) for e in entries] == [
        ({"validation_enabled": True}, {"validation_enabled": False}),
        ({"validation_enabled": False}, {"validation_enabled": True}),
    ]


def test_ozgarishsiz_saqlash_audit_yozmaydi() -> None:
    client = admin_client()
    client.get(CHANGELIST)
    assert save_flag(client, True).status_code == 302  # standart — yoqilgan, o'zgarish yo'q
    assert settings_audit() == []
    save_flag(client, False)
    save_flag(client, False)  # yana o'zgarishsiz
    assert len(settings_audit()) == 1


def test_updated_by_oxirgi_saqlagan_foydalanuvchi() -> None:
    first = admin_client("birinchi")
    first.get(CHANGELIST)
    save_flag(first, False)
    second = admin_client("ikkinchi")
    save_flag(second, True)
    assert the_row().updated_by_id == User.objects.get(login="ikkinchi").pk
    assert [e.actor_id for e in settings_audit()] == [User.objects.get(login=login).pk for login in ("birinchi", "ikkinchi")]


def test_ozgarish_darhol_api_da_korinadi() -> None:
    """Keshlanmaydi: belgi o'zgarsa, keyingi so'rovdan amal qiladi."""
    client = admin_client()
    reader = api_client("oquvchi", ("leader",))
    assert reader.get("/api/settings/system").json()["validationEnabled"] is True
    client.get(CHANGELIST)
    save_flag(client, False)
    assert reader.get("/api/settings/system").json()["validationEnabled"] is False


def test_akm_post_bilan_ozgartira_olmaydi() -> None:
    SystemSettings.objects.create(pk=1)
    client = api_client("kosonsoy", ("akm",))
    r = save_flag(client, False)
    assert redirected_to_login(r)
    assert the_row().validation_enabled is True
    assert settings_audit() == []
