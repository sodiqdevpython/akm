"""Audit jurnali: bitta yordamchi funksiya orqali yoziladi, faqat yoziladi, `/api/audit` — faqat boshqaruvchiga.

Spetsifikatsiya: DRF-BACKEND-REJA.md 4.0 (`AuditLog`: kim, qachon, qaysi rol, amal, obyekt, oldingi va keyingi
qiymat, IP; «faqat yoziladi: o'zgartirish va o'chirish yo'q»), 2.2 (audit jurnali — faqat boshqaruvchi),
6-bo'lim 24-invariant («Audit jurnaliga faqat yoziladi»).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import RequestFactory
from rest_framework.test import APIClient

from apps.core import audit
from apps.core.models import AuditLog, AuditLogImmutableError, User

from .utils import create_user, do_login, logged_in

pytestmark = pytest.mark.django_db

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=ZoneInfo("Asia/Tashkent"))


# ───────────── yozish: bitta yordamchi funksiya ─────────────


def test_record_stores_who_when_role_action_object_values_and_ip() -> None:
    manager = create_user("boshqaruvchi", ["manager"])
    target = create_user("kosonsoy")
    with time_machine.travel(T0, tick=False):
        entry = audit.record(
            "user.update",
            actor=manager,
            role="manager",
            obj=target,
            before={"position": "Kutubxonachi"},
            after={"position": "Direktor"},
            ip="203.0.113.7",
        )
    entry.refresh_from_db()
    assert entry.created_at == T0
    assert (entry.actor_id, entry.role, entry.action) == (manager.pk, "manager", "user.update")
    assert (entry.object_type, entry.object_id) == ("core.user", str(target.pk))
    assert (entry.before, entry.after) == ({"position": "Kutubxonachi"}, {"position": "Direktor"})
    assert entry.ip == "203.0.113.7"


def test_record_accepts_explicit_object_reference_and_system_actor() -> None:
    # rejali ish (scheduler) yoki buyruq satri: foydalanuvchi ham, IP ham yo'q
    entry = audit.record("campaign.remind", object_type="campaign", object_id=42, after={"sent": 17})
    entry.refresh_from_db()
    assert (entry.actor_id, entry.role, entry.ip) == (None, "", None)
    assert (entry.object_type, entry.object_id, entry.after) == ("campaign", "42", {"sent": 17})
    assert entry.before is None


def test_record_takes_actor_role_and_ip_from_request() -> None:
    client = logged_in("admin", ["manager", "leader"], role="leader")
    user = User.objects.get(login="admin")
    request = RequestFactory().post("/api/whatever", REMOTE_ADDR="198.51.100.20")
    request.user = user
    request.session = client.session
    entry = audit.record("export.create", request=request, object_type="export", object_id="x1")
    assert (entry.actor_id, entry.role, entry.ip) == (user.pk, "leader", "198.51.100.20")


def test_record_serializes_dates_and_decimals() -> None:
    entry = audit.record(
        "campaign.extend",
        object_type="campaign",
        object_id="1",
        before={"deadline": date(2026, 11, 20)},
        after={"deadline": T0, "weight": Decimal("0.3"), "orgs": (1, 2)},
    )
    entry.refresh_from_db()
    assert entry.before == {"deadline": "2026-11-20"}
    assert entry.after["weight"] == "0.3" and entry.after["orgs"] == [1, 2]
    assert entry.after["deadline"].startswith("2026-11-18T")


def test_record_never_stores_secrets() -> None:
    entry = audit.record(
        "user.update",
        object_type="core.user",
        object_id="1",
        before={"password": "eski-parol", "profile": {"apiToken": "abc", "phone": "+998"}},
        after={"password": "yangi-parol", "parol": "x", "secretKey": "y"},
    )
    entry.refresh_from_db()
    dump = str(entry.before) + str(entry.after)
    for secret in ("eski-parol", "yangi-parol", "abc"):
        assert secret not in dump
    assert entry.before["profile"]["phone"] == "+998"  # oddiy maydonlar joyida
    assert set(entry.after) == {"password", "parol", "secretKey"}  # nima o'zgargani ko'rinadi, qiymati emas


@pytest.mark.parametrize("kwargs", [{"role": "admin"}, {"action": ""}])
def test_record_rejects_bad_arguments(kwargs: dict) -> None:
    args = {"action": "x.y", **kwargs}
    with pytest.raises(ValueError):
        audit.record(args.pop("action"), **args)
    assert AuditLog.objects.count() == 0


def test_record_is_part_of_the_callers_transaction() -> None:
    """Amal bekor bo'lsa — audit yozuvi ham yo'q (bitta tranzaksiya)."""
    with pytest.raises(RuntimeError), transaction.atomic():
        audit.record("submission.accept", object_type="submission", object_id="1")
        raise RuntimeError("amal bekor bo'ldi")
    assert AuditLog.objects.count() == 0


# ───────────── faqat yoziladi (24-invariant) ─────────────


@pytest.fixture
def entry() -> AuditLog:
    return audit.record("user.update", actor=create_user("boshqaruvchi", ["manager"]), role="manager", after={"a": 1})


def test_entry_cannot_be_changed(entry: AuditLog) -> None:
    entry.action = "soxta.amal"
    with pytest.raises(AuditLogImmutableError):
        entry.save()
    with pytest.raises(AuditLogImmutableError):
        entry.save(update_fields=["action"])
    with pytest.raises(AuditLogImmutableError):
        AuditLog.objects.filter(pk=entry.pk).update(action="soxta.amal")
    with pytest.raises(AuditLogImmutableError):
        AuditLog.objects.bulk_update([entry], ["action"])
    assert AuditLog.objects.get(pk=entry.pk).action == "user.update"


def test_entry_cannot_be_deleted(entry: AuditLog) -> None:
    with pytest.raises(AuditLogImmutableError):
        entry.delete()
    with pytest.raises(AuditLogImmutableError):
        AuditLog.objects.filter(pk=entry.pk).delete()
    with pytest.raises(AuditLogImmutableError):
        AuditLog.objects.all().delete()
    assert AuditLog.objects.filter(pk=entry.pk).exists()


def test_user_with_audit_trail_cannot_be_deleted(entry: AuditLog) -> None:
    with pytest.raises((ProtectedError, AuditLogImmutableError)):
        entry.actor.delete()
    assert AuditLog.objects.filter(pk=entry.pk).exists()
    assert User.objects.filter(pk=entry.actor_id).exists()


def test_existing_row_cannot_be_overwritten_by_reusing_pk(entry: AuditLog) -> None:
    clone = AuditLog(pk=entry.pk, action="soxta.amal")
    # AuditLogImmutableError yoki IntegrityError: muhimi — mavjud yozuv o'zgarmaydi
    with pytest.raises((AuditLogImmutableError, IntegrityError)), transaction.atomic():
        clone.save()
    assert AuditLog.objects.get(pk=entry.pk).action == "user.update"


# ───────────── GET /api/audit — faqat boshqaruvchi ─────────────


def test_audit_requires_login() -> None:
    r = APIClient().get("/api/audit")
    assert r.status_code == 401
    assert r.json()["code"] == "not_authenticated"


@pytest.mark.parametrize("role", ["akm", "leader"])
def test_audit_is_forbidden_for_akm_and_leader(role: str) -> None:
    r = logged_in("kimdir", [role]).get("/api/audit")
    assert r.status_code == 403
    assert r.json() == {"detail": "Bu amal uchun ruxsat yo'q", "code": "permission_denied"}


def test_audit_is_forbidden_for_multi_role_user_acting_as_leader() -> None:
    client = logged_in("admin", ["manager", "leader"], role="leader")
    assert client.get("/api/audit").status_code == 403
    client.post("/api/auth/role", {"role": "manager"}, format="json")
    assert client.get("/api/audit").status_code == 200


def test_manager_reads_audit_newest_first() -> None:
    client = logged_in("boshqaruvchi", ["manager"])
    manager = User.objects.get(login="boshqaruvchi")
    target = create_user("kosonsoy", full_name="Kosonsoy tuman AKM")
    with time_machine.travel(T0, tick=False):
        audit.record("user.update", actor=manager, role="manager", obj=target, before={"phone": ""}, after={"phone": "+998"}, ip="10.0.0.1")

    r = client.get("/api/audit")
    assert r.status_code == 200
    assert r["Cache-Control"] == "no-store"
    body = r.json()
    assert set(body) == {"results", "nextBefore"}
    first, second = body["results"]
    assert first["id"] > second["id"]
    assert second["action"] == "auth.login"
    assert set(first) == {"id", "createdAt", "actor", "role", "action", "objectType", "objectId", "before", "after", "ip"}
    assert first["action"] == "user.update"
    assert first["actor"] == {"id": manager.pk, "login": "boshqaruvchi", "fullName": manager.full_name}
    assert (first["role"], first["objectType"], first["objectId"], first["ip"]) == ("manager", "core.user", str(target.pk), "10.0.0.1")
    assert (first["before"], first["after"]) == ({"phone": ""}, {"phone": "+998"})
    assert datetime.fromisoformat(first["createdAt"]) == T0
    assert body["nextBefore"] is None


def test_audit_entry_without_actor_is_listed() -> None:
    client = logged_in("boshqaruvchi", ["manager"])
    do_login(APIClient(), "yoq-odam", "x")
    entry = client.get("/api/audit").json()["results"][0]
    assert (entry["action"], entry["actor"], entry["role"]) == ("auth.login_failed", None, "")


def test_audit_pagination_and_filters() -> None:
    client = logged_in("boshqaruvchi", ["manager"])
    with time_machine.travel(T0, tick=False) as t:
        for i in range(5):
            t.shift(timedelta(minutes=1))
            audit.record("campaign.remind", object_type="campaign", object_id=i % 2)

    page = client.get("/api/audit?limit=2").json()
    assert [e["action"] for e in page["results"]] == ["campaign.remind"] * 2
    assert page["nextBefore"] == page["results"][-1]["id"]

    seen = [e["id"] for e in page["results"]]
    while page["nextBefore"] is not None:
        page = client.get(f"/api/audit?limit=2&before={page['nextBefore']}").json()
        seen += [e["id"] for e in page["results"]]
    assert seen == sorted(seen, reverse=True)
    assert len(seen) == len(set(seen)) == 6  # 5 ta eslatma + boshqaruvchining kirishi

    only = client.get("/api/audit?action=auth.login").json()["results"]
    assert [e["action"] for e in only] == ["auth.login"]
    by_object = client.get("/api/audit?objectType=campaign&objectId=1").json()["results"]
    assert len(by_object) == 2 and {e["objectId"] for e in by_object} == {"1"}
    manager = User.objects.get(login="boshqaruvchi")
    assert len(client.get(f"/api/audit?actorId={manager.pk}").json()["results"]) == 1


def test_audit_default_page_size_is_50() -> None:
    client = logged_in("boshqaruvchi", ["manager"])
    for i in range(60):
        audit.record("campaign.remind", object_type="campaign", object_id=i)
    page = client.get("/api/audit").json()
    assert len(page["results"]) == 50
    assert page["nextBefore"] is not None


@pytest.mark.parametrize("query", ["limit=0", "limit=-5", "limit=1000", "limit=abc", "before=abc", "before=-1", "actorId=x"])
def test_audit_rejects_bad_query(query: str) -> None:
    r = logged_in("boshqaruvchi", ["manager"]).get(f"/api/audit?{query}")
    assert r.status_code == 400, query
    assert r.json()["code"] == "validation_error"


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_audit_has_no_write_api(method: str) -> None:
    client = logged_in("boshqaruvchi", ["manager"])
    before = AuditLog.objects.count()
    r = getattr(client, method)("/api/audit", {"action": "soxta"}, format="json")
    assert r.status_code == 405
    assert getattr(client, method)("/api/audit/1", {"action": "soxta"}, format="json").status_code == 404
    assert AuditLog.objects.count() == before
