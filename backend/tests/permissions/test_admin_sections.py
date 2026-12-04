# 2026-11-23: loyiha egasi admin'da HAMMA jadval uchun to'liq CRUD talab qildi (docs/admin-spec.md yangilandi) —
# «o'chirish yo'q / faqat o'qish / tashkilot qo'shish yo'q» ni tekshiradigan testlar olib tashlandi.
"""Django admin (`/admin/`) — bo'limlar, foydalanuvchilar, tashkilotlar, faqat o'qish bo'limlari va e'lon amallari.

Spetsifikatsiya: docs/admin-spec.md, 0–4-bo'limlar:
- §0: kirish faqat faol boshqaruvchiga; bo'limlar ro'yxati («Groups» yo'q); hech narsa admin orqali o'chirilmaydi
  (o'chirish sahifasi 403, «Delete selected» amali yo'q) — yagona istisno qoralama e'lonni o'chirish amali;
- §1: foydalanuvchilar — qo'shish (rollar, parol + takror, parol siyosati, audit `user.create`), tahrirlash (audit
  `user.update` — faqat o'zgargan maydonlar, login o'zgarmaydi), parolni almashtirish (audit `user.password_change`,
  parol matnisiz; eski sessiyalar yaroqsiz), faolsizlantirish;
- §2: tashkilotlar — tahrirlash (audit `organization.update`, tur darajaga mos), faqat o'qish maydonlari, qo'shish yo'q,
  «Arxivlash» / «Faollashtirish» amallari (`services.set_status` qoidalari bilan);
- §3: hududlar, shakllar, e'lonlar, hisobotlar, bildirishnomalar, audit jurnali — faqat ro'yxat va ko'rish;
- §4: e'lon amallari — qoralamani o'chirish, yopish, uzaytirilgan muddatlilar bilan yopish.

Admin sahifalari (URL) — Django admin qoidasi bo'yicha: `/admin/<app_label>/<model>/...`.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from django import forms
from django.contrib.admin.widgets import RelatedFieldWidgetWrapper
from django.contrib.messages import constants as message_levels
from django.contrib.messages import get_messages
from django.test import Client
from rest_framework.test import APIClient

from apps.core.models import AuditLog, SystemSettings, User
from apps.core.tests.utils import PASSWORD, create_user, do_login
from apps.organizations.models import Organization
from apps.organizations.tests.utils import Tree, client_as, make_tree
from apps.submissions.tests.utils import (
    DAY,
    MANAGER_LOGIN,
    World,
    create_draft,
    extend,
    make_world,
    open_campaign,
    open_dates,
    submissions_of,
)
from tests.permissions.test_admin import admin_login, page_text, redirected_to_login

pytestmark = pytest.mark.django_db

ADMIN = "/admin/"

#: §0 — admin'dagi bo'limlar (app_label, model): Tizim sozlamalari; Foydalanuvchilar; Tashkilotlar; Hududlar; Hisobot
#: shakllari, E'lonlar, Hisobotlar, Bildirishnomalar, Audit jurnali. «Groups» yo'q.
SECTIONS = {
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

#: §3 — faqat o'qish bo'limlari
READ_ONLY = ("region", "template", "campaign", "submission", "notification", "auditlog")

PATHS = {
    "systemsettings": "core/systemsettings",
    "user": "core/user",
    "organization": "organizations/organization",
    "region": "organizations/region",
    "template": "report_templates/template",
    "campaign": "campaigns/campaign",
    "submission": "submissions/submission",
    "notification": "notifications/notification",
    "auditlog": "core/auditlog",
}

NEW_PASSWORD = "Yangi-Kutubxona-2027"


# ───────────── yordamchilar ─────────────


def changelist(section: str) -> str:
    return f"{ADMIN}{PATHS[section]}/"


def add_url(section: str) -> str:
    return f"{ADMIN}{PATHS[section]}/add/"


def change_url(section: str, pk: Any) -> str:
    return f"{ADMIN}{PATHS[section]}/{pk}/change/"


def delete_url(section: str, pk: Any) -> str:
    return f"{ADMIN}{PATHS[section]}/{pk}/delete/"


def password_url(pk: Any) -> str:
    return f"{ADMIN}core/user/{pk}/password/"


def form_data(response: Any) -> dict[str, Any]:
    """Tahrir sahifasidagi formaning joriy qiymatlari — o'zgarishsiz qayta yuborish uchun POST tanasi."""
    form = response.context["adminform"].form
    data: dict[str, Any] = {}
    for bf in form:
        if bf.field.disabled:
            continue
        widget = bf.field.widget
        if isinstance(widget, RelatedFieldWidgetWrapper):
            widget = widget.widget
        value = bf.value()
        if isinstance(widget, forms.CheckboxInput):
            if value:
                data[bf.html_name] = "on"
            continue
        if isinstance(widget, (forms.CheckboxSelectMultiple, forms.SelectMultiple)):
            data[bf.html_name] = [str(v) for v in (value or [])]
            continue
        if value is None:
            data[bf.html_name] = ""
            continue
        formatted = widget.format_value(value)
        if isinstance(formatted, list):
            formatted = formatted[0] if formatted else ""
        data[bf.html_name] = "" if formatted is None else formatted
    data["_save"] = "Saqlash"
    return data


def form_errors(response: Any) -> dict[str, Any]:
    assert response.status_code == 200, response.status_code
    return dict(response.context["adminform"].form.errors)


def messages_of(response: Any) -> list[tuple[int, str]]:
    return [(m.level, str(m)) for m in get_messages(response.wsgi_request)]


def run_action(client: Client, section: str, action: str, objects: list[Any]) -> Any:
    data = {"action": action, "index": 0, "_selected_action": [str(o.pk if hasattr(o, "pk") else o) for o in objects]}
    return client.post(changelist(section), data)


def audit_of(action: str) -> list[AuditLog]:
    return list(AuditLog.objects.filter(action=action).order_by("id"))


def manager_user() -> User:
    return User.objects.get(login=MANAGER_LOGIN)


def action_names(response: Any) -> list[str]:
    action_form = response.context.get("action_form")
    if not action_form:
        return []
    return [name for name, _ in action_form.fields["action"].choices if name]


# ───────────── fikstura ─────────────


@pytest.fixture
def tree(db: None) -> Tree:
    return make_tree()


@pytest.fixture
def world(tree: Tree) -> World:
    return make_world(tree)


@pytest.fixture
def manager(db: None) -> APIClient:
    """Boshqaruvchi (API orqali) — e'lonlarni yaratadi va e'lon qiladi."""
    return client_as(MANAGER_LOGIN, ["manager"])


@pytest.fixture
def admin(manager: APIClient) -> Client:
    """O'sha boshqaruvchi — admin login sahifasi orqali kirgan mijoz."""
    client = Client()
    r = admin_login(client, MANAGER_LOGIN)
    assert r.status_code == 302, page_text(r)
    return client


@pytest.fixture
def objects(world: World, manager: APIClient) -> dict[str, Any]:
    """Har bir bo'limda kamida bitta yozuv: bo'lim → obyekt."""
    from apps.campaigns.models import Campaign
    from apps.notifications.services import notify

    campaign = open_campaign(manager, [world.j1])
    notification = notify(role="manager", kind="reminder", title="Sinov bildirishnomasi")
    akm = create_user("kosonsoy", ("akm",), organization=world.tree.kosonsoy)
    return {
        "systemsettings": SystemSettings.objects.get_or_create(pk=1)[0],
        "user": akm,
        "organization": world.tree.kosonsoy,
        "region": world.tree.nm,
        "template": world.j1,
        "campaign": Campaign.objects.get(pk=campaign["id"]),
        "submission": submissions_of(campaign)[0],
        "notification": notification,
        "auditlog": AuditLog.objects.order_by("id").first(),
    }


# ───────────── §0: kirish va bo'limlar ─────────────


def test_admin_bolimlari_spetsifikatsiyadagidek() -> None:
    create_user("bolimlar", ("manager",))
    client = Client()
    assert admin_login(client, "bolimlar").status_code == 302
    r = client.get(ADMIN)
    assert r.status_code == 200
    models = {(app["app_label"], model["object_name"]) for app in r.context["app_list"] for model in app["models"]}
    assert models >= SECTIONS  # 2026-11-23: hamma jadval admin'da (to'liq CRUD) — asosiy bo'limlar albatta bor
    assert not any(label == "auth" for label, _ in models)  # «Groups» yo'q


@pytest.mark.parametrize("section", sorted(PATHS))
def test_boshqaruvchi_har_bir_bolim_royxatini_ochadi(admin: Client, objects: dict[str, Any], section: str) -> None:
    r = admin.get(changelist(section), follow=True)  # tizim sozlamalari — yagona yozuv sahifasiga yo'naltiradi
    assert r.status_code == 200


@pytest.mark.parametrize("role", ["akm", "leader"])
@pytest.mark.parametrize("section", sorted(PATHS))
def test_boshqa_rollar_admin_bolimlarini_ochmaydi(objects: dict[str, Any], tree: Tree, role: str, section: str) -> None:
    client = client_as(f"oddiy-{role}", [role], tree.chust if role == "akm" else None)
    assert client.get("/api/auth/me").status_code == 200  # tizimga kirgan
    obj = objects[section]
    for url in (changelist(section), change_url(section, obj.pk), add_url(section)):
        assert redirected_to_login(client.get(url)), url
    assert redirected_to_login(client.post(delete_url(section, obj.pk), {"post": "yes"}))
    assert type(obj).objects.filter(pk=obj.pk).exists()


def test_kirmagan_mijoz_bolimlarni_ochmaydi(objects: dict[str, Any]) -> None:
    client = Client()
    for section, obj in objects.items():
        assert redirected_to_login(client.get(changelist(section))), section
        assert redirected_to_login(client.get(change_url(section, obj.pk))), section


# ───────────── §1: foydalanuvchilar — qo'shish ─────────────


def user_add_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "login": "yangi-akm",
        "full_name": "Yangi Foydalanuvchi",
        "position": "Bosh kutubxonachi",
        "phone": "+998 90 123 45 67",
        "roles": ["akm"],
        "organization": "",
        "password1": NEW_PASSWORD,
        "password2": NEW_PASSWORD,
        "_save": "Saqlash",
    }
    body.update(over)
    return {k: v for k, v in body.items() if v is not None}


def test_foydalanuvchi_qoshish(admin: Client, tree: Tree) -> None:
    r = admin.post(add_url("user"), user_add_body(organization=str(tree.kosonsoy.pk)))
    assert r.status_code == 302, form_errors(r)
    user = User.objects.get(login="yangi-akm")
    assert user.full_name == "Yangi Foydalanuvchi"
    assert user.position == "Bosh kutubxonachi"
    assert user.phone == "+998 90 123 45 67"
    assert list(user.roles) == ["akm"]
    assert user.organization_id == tree.kosonsoy.pk
    assert user.is_active is True
    assert user.has_usable_password()
    assert user.check_password(NEW_PASSWORD)

    (entry,) = audit_of("user.create")
    assert entry.after == {
        "login": "yangi-akm",
        "fullName": "Yangi Foydalanuvchi",
        "position": "Bosh kutubxonachi",
        "phone": "+998 90 123 45 67",
        "roles": ["akm"],
        "orgId": tree.kosonsoy.pk,
    }
    assert entry.object_id == str(user.pk)
    assert entry.actor_id == manager_user().pk
    assert NEW_PASSWORD not in json.dumps([entry.before, entry.after], ensure_ascii=False)

    # yangi foydalanuvchi API orqali kira oladi
    assert do_login(APIClient(), "yangi-akm", NEW_PASSWORD).status_code == 200


def test_bir_nechta_rolli_tashkilotsiz_foydalanuvchi(admin: Client) -> None:
    r = admin.post(add_url("user"), user_add_body(login="rahbar-boshqaruvchi", roles=["manager", "leader"]))
    assert r.status_code == 302, form_errors(r)
    user = User.objects.get(login="rahbar-boshqaruvchi")
    assert set(user.roles) == {"manager", "leader"}
    assert user.organization_id is None
    (entry,) = audit_of("user.create")
    assert set(entry.after["roles"]) == {"manager", "leader"}
    assert entry.after["orgId"] is None


def assert_add_rejected(admin: Client, body: dict[str, Any], field: str | None = None) -> dict[str, Any]:
    users_before = User.objects.count()
    r = admin.post(add_url("user"), body)
    errors = form_errors(r)
    assert errors, "forma xatosiz o'tdi"
    if field is not None:
        assert field in errors, errors
    assert User.objects.count() == users_before
    assert audit_of("user.create") == []
    return errors


def test_qoshish_rolsiz_rad_etiladi(admin: Client) -> None:
    assert_add_rejected(admin, user_add_body(roles=None))


def test_qoshish_akm_tashkilotsiz_rad_etiladi(admin: Client) -> None:
    assert_add_rejected(admin, user_add_body(roles=["akm"], organization=""))


def test_qoshish_band_login_rad_etiladi_katta_kichik_harfdan_qatiy_nazar(admin: Client, tree: Tree) -> None:
    create_user("kosonsoy", ("akm",), organization=tree.kosonsoy)
    for login in ("kosonsoy", "Kosonsoy", "KOSONSOY"):
        assert_add_rejected(admin, user_add_body(login=login, organization=str(tree.kosonsoy.pk)), "login")
    assert User.objects.filter(login__iexact="kosonsoy").count() == 1


@pytest.mark.parametrize("login", ["ab", "bo sh joy", "-boshlanish", "kirill-логин"])
def test_qoshish_notogri_login_formati_rad_etiladi(admin: Client, tree: Tree, login: str) -> None:
    assert_add_rejected(admin, user_add_body(login=login, organization=str(tree.kosonsoy.pk)), "login")


def test_qoshish_parollar_mos_kelmasa_rad_etiladi(admin: Client, tree: Tree) -> None:
    assert_add_rejected(admin, user_add_body(organization=str(tree.kosonsoy.pk), password2=NEW_PASSWORD + "x"))


def test_qoshish_bosh_parol_rad_etiladi(admin: Client, tree: Tree) -> None:
    assert_add_rejected(admin, user_add_body(organization=str(tree.kosonsoy.pk), password1="", password2=""))


def test_qoshish_bosh_parol_siyosat_ochiq_bolsa_ham_rad_etiladi(admin: Client, tree: Tree, settings: Any) -> None:
    settings.AUTH_PASSWORD_VALIDATORS = []
    assert_add_rejected(admin, user_add_body(organization=str(tree.kosonsoy.pk), password1="", password2=""))


@pytest.mark.parametrize("password", ["1234", "password123", "12345678901"])
def test_qoshish_parol_siyosati_standart_holatda(admin: Client, tree: Tree, password: str) -> None:
    """Standart sozlama: qisqa, keng tarqalgan yoki faqat raqamli parol rad etiladi."""
    assert_add_rejected(admin, user_add_body(organization=str(tree.kosonsoy.pk), password1=password, password2=password))


def test_qoshish_parol_siyosati_ochirilganda_qisqa_parol_qabul_qilinadi(admin: Client, tree: Tree, settings: Any) -> None:
    """`AKM_PASSWORD_VALIDATION=0` → `AUTH_PASSWORD_VALIDATORS = []`."""
    settings.AUTH_PASSWORD_VALIDATORS = []
    r = admin.post(add_url("user"), user_add_body(organization=str(tree.kosonsoy.pk), password1="1234", password2="1234"))
    assert r.status_code == 302, form_errors(r)
    assert User.objects.get(login="yangi-akm").check_password("1234")
    assert do_login(APIClient(), "yangi-akm", "1234").status_code == 200


# ───────────── §1: foydalanuvchilar — ro'yxat va tahrirlash ─────────────


def test_foydalanuvchilar_royxati_va_qidiruv(admin: Client, tree: Tree) -> None:
    create_user("kosonsoy", ("akm",), organization=tree.kosonsoy, full_name="Kosonsoy Kutubxonachi")
    create_user("chust", ("akm",), organization=tree.chust, full_name="Chust Kutubxonachi")
    r = admin.get(changelist("user"))
    assert r.status_code == 200
    assert {u.login for u in r.context["cl"].result_list} == {MANAGER_LOGIN, "kosonsoy", "chust"}
    r = admin.get(changelist("user") + "?q=kosonsoy")
    assert [u.login for u in r.context["cl"].result_list] == ["kosonsoy"]
    r = admin.get(changelist("user") + "?q=Chust+Kutubxonachi")
    assert [u.login for u in r.context["cl"].result_list] == ["chust"]


@pytest.fixture
def akm_user(tree: Tree) -> User:
    return create_user("kosonsoy", ("akm",), organization=tree.kosonsoy, full_name="Kosonsoy Kutubxonachi", position="Direktor")


def edit_page(admin: Client, user: User) -> dict[str, Any]:
    r = admin.get(change_url("user", user.pk))
    assert r.status_code == 200
    return form_data(r)


def test_tahrirlash_ozgarishsiz_saqlash_audit_yozmaydi(admin: Client, akm_user: User) -> None:
    data = edit_page(admin, akm_user)
    r = admin.post(change_url("user", akm_user.pk), data)
    assert r.status_code == 302, form_errors(r)
    assert audit_of("user.update") == []


def test_tahrirlash_faqat_ozgargan_maydonlar_auditda(admin: Client, akm_user: User, tree: Tree) -> None:
    data = edit_page(admin, akm_user)
    data.update(full_name="Kosonsoy Yangi Ism", phone="+998 91 000 00 00", organization=str(tree.chust.pk))
    r = admin.post(change_url("user", akm_user.pk), data)
    assert r.status_code == 302, form_errors(r)

    user = User.objects.get(pk=akm_user.pk)
    assert user.full_name == "Kosonsoy Yangi Ism"
    assert user.phone == "+998 91 000 00 00"
    assert user.organization_id == tree.chust.pk
    assert user.position == "Direktor"  # tegilmagan

    (entry,) = audit_of("user.update")
    assert entry.before == {"fullName": "Kosonsoy Kutubxonachi", "phone": "", "orgId": tree.kosonsoy.pk}
    assert entry.after == {"fullName": "Kosonsoy Yangi Ism", "phone": "+998 91 000 00 00", "orgId": tree.chust.pk}
    assert entry.object_id == str(akm_user.pk)
    assert entry.actor_id == manager_user().pk


def test_tahrirlash_rollar_va_faollik(admin: Client, tree: Tree) -> None:
    leader = create_user("rahbar", ("leader",))
    data = edit_page(admin, leader)
    data["roles"] = ["manager"]
    data.pop("is_active", None)  # belgi olib tashlandi — faolsizlantirish
    r = admin.post(change_url("user", leader.pk), data)
    assert r.status_code == 302, form_errors(r)
    user = User.objects.get(pk=leader.pk)
    assert list(user.roles) == ["manager"]
    assert user.is_active is False
    (entry,) = audit_of("user.update")
    assert entry.before == {"roles": ["leader"], "isActive": True}
    assert entry.after == {"roles": ["manager"], "isActive": False}


def test_tahrirlash_lavozim(admin: Client, akm_user: User) -> None:
    data = edit_page(admin, akm_user)
    data["position"] = "Bo'lim mudiri"
    assert admin.post(change_url("user", akm_user.pk), data).status_code == 302
    (entry,) = audit_of("user.update")
    assert entry.before == {"position": "Direktor"}
    assert entry.after == {"position": "Bo'lim mudiri"}


def test_tahrirlashda_login_ozgarmaydi(admin: Client, akm_user: User) -> None:
    data = edit_page(admin, akm_user)
    assert "login" not in data  # formada login maydoni yo'q
    data["login"] = "boshqa-login"
    data["position"] = "Bo'lim mudiri"
    r = admin.post(change_url("user", akm_user.pk), data)
    assert r.status_code in (200, 302)
    assert User.objects.get(pk=akm_user.pk).login == "kosonsoy"
    assert not User.objects.filter(login="boshqa-login").exists()


def test_tahrirlash_rolsiz_rad_etiladi(admin: Client, akm_user: User) -> None:
    data = edit_page(admin, akm_user)
    data.pop("roles")
    data["position"] = "Bo'lim mudiri"
    assert form_errors(admin.post(change_url("user", akm_user.pk), data))
    user = User.objects.get(pk=akm_user.pk)
    assert list(user.roles) == ["akm"]
    assert user.position == "Direktor"
    assert audit_of("user.update") == []


def test_tahrirlash_akm_tashkilotsiz_rad_etiladi(admin: Client, akm_user: User, tree: Tree) -> None:
    data = edit_page(admin, akm_user)
    data["organization"] = ""
    assert form_errors(admin.post(change_url("user", akm_user.pk), data))
    assert User.objects.get(pk=akm_user.pk).organization_id == tree.kosonsoy.pk

    leader = create_user("rahbar", ("leader",))
    data = edit_page(admin, leader)
    data["roles"] = ["leader", "akm"]
    assert form_errors(admin.post(change_url("user", leader.pk), data))
    assert list(User.objects.get(pk=leader.pk).roles) == ["leader"]
    assert audit_of("user.update") == []


def test_faolsizlantirilgan_foydalanuvchi_kira_olmaydi_va_sessiyasi_yopiladi(admin: Client, akm_user: User) -> None:
    session = APIClient()
    assert do_login(session, "kosonsoy").status_code == 200
    assert session.get("/api/auth/me").status_code == 200

    data = edit_page(admin, akm_user)
    data.pop("is_active", None)
    assert admin.post(change_url("user", akm_user.pk), data).status_code == 302
    assert User.objects.get(pk=akm_user.pk).is_active is False

    assert session.get("/api/auth/me").status_code in (401, 403)  # ochiq sessiya keyingi so'rovda yopiladi
    assert do_login(APIClient(), "kosonsoy").status_code != 200


def test_faolsizlantirilgan_foydalanuvchini_qayta_faollashtirish(admin: Client, tree: Tree) -> None:
    user = create_user("kosonsoy", ("akm",), organization=tree.kosonsoy, is_active=False)
    data = edit_page(admin, user)
    data["is_active"] = "on"
    assert admin.post(change_url("user", user.pk), data).status_code == 302
    assert User.objects.get(pk=user.pk).is_active is True
    (entry,) = audit_of("user.update")
    assert entry.before == {"isActive": False}
    assert entry.after == {"isActive": True}
    assert do_login(APIClient(), "kosonsoy").status_code == 200


# ───────────── §1: parolni almashtirish ─────────────


def password_body(password: str, again: str | None = None) -> dict[str, str]:
    return {"usable_password": "true", "password1": password, "password2": password if again is None else again}


def test_tahrir_sahifasida_parol_havolasi_bor(admin: Client, akm_user: User) -> None:
    r = admin.get(change_url("user", akm_user.pk))
    assert "password/" in page_text(r)
    assert admin.get(password_url(akm_user.pk)).status_code == 200


def test_parolni_almashtirish(admin: Client, akm_user: User) -> None:
    old_session = APIClient()
    assert do_login(old_session, "kosonsoy").status_code == 200

    r = admin.post(password_url(akm_user.pk), password_body(NEW_PASSWORD))
    assert r.status_code == 302, page_text(r)
    user = User.objects.get(pk=akm_user.pk)
    assert user.check_password(NEW_PASSWORD)
    assert not user.check_password(PASSWORD)

    (entry,) = audit_of("user.password_change")
    assert entry.object_id == str(akm_user.pk)
    assert entry.actor_id == manager_user().pk
    stored = json.dumps([entry.before, entry.after, entry.object_id, entry.object_type], ensure_ascii=False)
    assert NEW_PASSWORD not in stored
    assert PASSWORD not in stored

    # eski sessiya yaroqsiz; yangi parol bilan kiradi, eskisi bilan — yo'q
    assert old_session.get("/api/auth/me").status_code in (401, 403)
    assert do_login(APIClient(), "kosonsoy", PASSWORD).status_code == 401
    assert do_login(APIClient(), "kosonsoy", NEW_PASSWORD).status_code == 200


def test_parol_almashtirishda_mos_kelmasa_rad_etiladi(admin: Client, akm_user: User) -> None:
    r = admin.post(password_url(akm_user.pk), password_body(NEW_PASSWORD, NEW_PASSWORD + "x"))
    assert r.status_code == 200
    assert User.objects.get(pk=akm_user.pk).check_password(PASSWORD)
    assert audit_of("user.password_change") == []


def test_parol_almashtirishda_siyosat_standart_holatda(admin: Client, akm_user: User) -> None:
    r = admin.post(password_url(akm_user.pk), password_body("1234"))
    assert r.status_code == 200
    assert User.objects.get(pk=akm_user.pk).check_password(PASSWORD)
    assert audit_of("user.password_change") == []


def test_parol_almashtirishda_siyosat_ochirilgan(admin: Client, akm_user: User, settings: Any) -> None:
    settings.AUTH_PASSWORD_VALIDATORS = []
    r = admin.post(password_url(akm_user.pk), password_body("1234"))
    assert r.status_code == 302, page_text(r)
    assert User.objects.get(pk=akm_user.pk).check_password("1234")
    assert len(audit_of("user.password_change")) == 1
    assert do_login(APIClient(), "kosonsoy", "1234").status_code == 200


# ───────────── §2: tashkilotlar ─────────────


def test_tashkilotlar_royxati_qidiruv_va_filtr(admin: Client, tree: Tree) -> None:
    r = admin.get(changelist("organization"))
    assert r.status_code == 200
    assert {o.pk for o in r.context["cl"].result_list} == {o.pk for o in tree.all()}

    r = admin.get(changelist("organization") + "?q=Kosonsoy")
    assert [o.pk for o in r.context["cl"].result_list] == [tree.kosonsoy.pk]
    Organization.objects.filter(pk=tree.olot.pk).update(code="d-bu-02")  # daraxtda kod bo'sh — qidiruv uchun beriladi
    r = admin.get(changelist("organization") + "?q=d-bu-02")
    assert [o.pk for o in r.context["cl"].result_list] == [tree.olot.pk]

    r = admin.get(changelist("organization") + "?level__exact=region")
    assert {o.pk for o in r.context["cl"].result_list} == {tree.namangan.pk, tree.buxoro.pk}
    r = admin.get(changelist("organization") + f"?region__id__exact={tree.bu.pk}")
    assert {o.pk for o in r.context["cl"].result_list} == {tree.buxoro.pk, tree.kogon.pk, tree.olot.pk}
    r = admin.get(changelist("organization") + "?status__exact=archived")
    assert list(r.context["cl"].result_list) == []


def org_page(admin: Client, org: Organization) -> dict[str, Any]:
    r = admin.get(change_url("organization", org.pk))
    assert r.status_code == 200
    return form_data(r)


def test_tashkilot_ozgarishsiz_saqlash_audit_yozmaydi(admin: Client, tree: Tree) -> None:
    r = admin.post(change_url("organization", tree.kosonsoy.pk), org_page(admin, tree.kosonsoy))
    assert r.status_code == 302, form_errors(r)
    assert audit_of("organization.update") == []


def test_milliy_kutubxonani_arxivlash_rad_etiladi(admin: Client, tree: Tree) -> None:
    r = run_action(admin, "organization", "archive", [tree.national])
    assert r.status_code == 302
    assert Organization.objects.get(pk=tree.national.pk).status == "active"
    assert audit_of("organization.archive") == []
    assert any(level == message_levels.ERROR for level, _ in messages_of(r)), messages_of(r)


def test_tumanni_arxivlash_va_faollashtirish(admin: Client, tree: Tree) -> None:
    r = run_action(admin, "organization", "archive", [tree.olot])
    assert r.status_code == 302
    assert Organization.objects.get(pk=tree.olot.pk).status == "archived"
    (entry,) = audit_of("organization.archive")
    assert entry.object_id == str(tree.olot.pk)
    assert entry.actor_id == manager_user().pk
    assert any(level == message_levels.SUCCESS for level, _ in messages_of(r))

    r = run_action(admin, "organization", "activate", [tree.olot])
    assert r.status_code == 302
    assert Organization.objects.get(pk=tree.olot.pk).status == "active"
    assert len(audit_of("organization.activate")) == 1


def test_arxivlashda_rad_etilgan_boshqalarini_toxtatmaydi(admin: Client, tree: Tree) -> None:
    r = run_action(admin, "organization", "archive", [tree.national, tree.olot, tree.kogon])
    assert r.status_code == 302
    statuses = dict(Organization.objects.filter(pk__in=[tree.national.pk, tree.olot.pk, tree.kogon.pk]).values_list("pk", "status"))
    assert statuses == {tree.national.pk: "active", tree.olot.pk: "archived", tree.kogon.pk: "archived"}
    assert sorted(e.object_id for e in audit_of("organization.archive")) == sorted([str(tree.olot.pk), str(tree.kogon.pk)])
    levels = [level for level, _ in messages_of(r)]
    assert message_levels.ERROR in levels
    assert message_levels.SUCCESS in levels


def test_faol_tumanlari_bor_viloyatni_arxivlash_rad_etiladi(admin: Client, tree: Tree) -> None:
    r = run_action(admin, "organization", "archive", [tree.namangan])
    assert r.status_code == 302
    assert Organization.objects.get(pk=tree.namangan.pk).status == "active"
    assert audit_of("organization.archive") == []
    assert any(level == message_levels.ERROR for level, _ in messages_of(r))


# ───────────── §3: faqat o'qish bo'limlari ─────────────


def snapshot(obj: Any) -> dict[str, Any]:
    return type(obj).objects.filter(pk=obj.pk).values().get()


# ───────────── §4: e'lon amallari ─────────────


@pytest.fixture
def draft(manager: APIClient, world: World) -> dict[str, Any]:
    return create_draft(manager, [world.j1], period="2026-Q4", **open_dates())


@pytest.fixture
def published(manager: APIClient, world: World) -> dict[str, Any]:
    return open_campaign(manager, [world.j1])


def campaign_status(pk: int) -> str | None:
    from apps.campaigns.models import Campaign

    return Campaign.objects.filter(pk=pk).values_list("status", flat=True).first()


def test_qoralamani_ochirish(admin: Client, draft: dict[str, Any]) -> None:
    r = run_action(admin, "campaign", "remove_drafts", [draft["id"]])
    assert r.status_code == 302
    assert campaign_status(draft["id"]) is None
    (entry,) = audit_of("campaign.delete")
    assert entry.object_id == str(draft["id"])
    assert entry.actor_id == manager_user().pk
    assert any(level == message_levels.SUCCESS for level, _ in messages_of(r))


def test_qoralamani_ochirish_elon_qilinganni_otkazib_yuboradi(admin: Client, draft: dict[str, Any], published: dict[str, Any]) -> None:
    subs_before = len(submissions_of(published))
    r = run_action(admin, "campaign", "remove_drafts", [draft["id"], published["id"]])
    assert r.status_code == 302
    assert campaign_status(draft["id"]) is None
    assert campaign_status(published["id"]) == "published"
    assert len(submissions_of(published)) == subs_before
    assert [e.object_id for e in audit_of("campaign.delete")] == [str(draft["id"])]
    levels = [level for level, _ in messages_of(r)]
    assert message_levels.ERROR in levels
    assert message_levels.SUCCESS in levels


def test_elon_qilinganni_ochirish_rad_etiladi(admin: Client, published: dict[str, Any]) -> None:
    r = run_action(admin, "campaign", "remove_drafts", [published["id"]])
    assert r.status_code == 302
    assert campaign_status(published["id"]) == "published"
    assert audit_of("campaign.delete") == []
    assert any(level == message_levels.ERROR for level, _ in messages_of(r))


def test_yopish(admin: Client, published: dict[str, Any]) -> None:
    assert {s.status for s in submissions_of(published)} == {"not_started"}
    r = run_action(admin, "campaign", "close_campaigns", [published["id"]])
    assert r.status_code == 302
    assert campaign_status(published["id"]) == "closed"
    assert {s.status for s in submissions_of(published)} == {"missed"}
    (entry,) = audit_of("campaign.close")
    assert entry.object_id == str(published["id"])
    assert entry.actor_id == manager_user().pk
    assert entry.after["includeExtended"] is False
    assert any(level == message_levels.SUCCESS for level, _ in messages_of(r))


def test_qoralamani_yopish_rad_etiladi(admin: Client, draft: dict[str, Any]) -> None:
    for action in ("close_campaigns", "close_campaigns_with_extended"):
        r = run_action(admin, "campaign", action, [draft["id"]])
        assert r.status_code == 302
        assert campaign_status(draft["id"]) == "draft"
        assert any(level == message_levels.ERROR for level, _ in messages_of(r)), action
    assert audit_of("campaign.close") == []


def test_yopilganni_qayta_yopish_rad_etiladi(admin: Client, published: dict[str, Any]) -> None:
    run_action(admin, "campaign", "close_campaigns", [published["id"]])
    r = run_action(admin, "campaign", "close_campaigns", [published["id"]])
    assert any(level == message_levels.ERROR for level, _ in messages_of(r))
    assert len(audit_of("campaign.close")) == 1


def test_uzaytirilgan_muddat_tugamagan_bolsa_oddiy_yopish_rad_etiladi(
    admin: Client, manager: APIClient, published: dict[str, Any], world: World
) -> None:
    from django.utils import timezone

    extend(manager, published["id"], world.tree.kosonsoy.pk, timezone.now() + 40 * DAY)
    r = run_action(admin, "campaign", "close_campaigns", [published["id"]])
    assert r.status_code == 302
    assert campaign_status(published["id"]) == "published"
    assert {s.status for s in submissions_of(published)} == {"not_started"}
    assert audit_of("campaign.close") == []
    assert any(level == message_levels.ERROR for level, _ in messages_of(r))

    r = run_action(admin, "campaign", "close_campaigns_with_extended", [published["id"]])
    assert r.status_code == 302
    assert campaign_status(published["id"]) == "closed"
    assert {s.status for s in submissions_of(published)} == {"missed"}
    (entry,) = audit_of("campaign.close")
    assert entry.after["includeExtended"] is True
    assert entry.after["extendedOrgIds"] == [world.tree.kosonsoy.pk]
    assert any(level == message_levels.SUCCESS for level, _ in messages_of(r))
