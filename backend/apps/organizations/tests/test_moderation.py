"""Profil o'zgarishlari moderatsiyasi: so'rov → boshqaruvchi qarori (tasdiqlash / rad etish).

Spetsifikatsiya: DRF-BACKEND-REJA.md 2.1 (AKM profilini o'zgartira oladi, lekin o'zgarish boshqaruvchi
moderatsiyasidan o'tadi; boshqaruvchi profil o'zgarishlarini tasdiqlaydi), 2.3 («moderatsiya qarori» — faqat
boshqaruvchi), 4.2 (`ProfileChangeRequest`: maydonlar, holat, qaror, izoh), 4.0 (audit);
`docs/backend.md`: moderatsiya so'rovlarini AKM — faqat o'z tashkilotiniki, boshqaruvchi va rahbar — hammasini ko'radi.

Qoidalar: bitta tashkilotda bir vaqtda bitta kutilayotgan so'rov bo'ladi — AKM yana o'zgartirsa, eski so'rov bekor
qilinib (`cancelled`), o'rniga birlashtirilgan yangisi yaratiladi. Qaror berilgan so'rov o'zgarmaydi.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User
from apps.organizations.models import OrganizationPhoto, ProfileChangeRequest

from .utils import ORG_TYPE, REQUEST_TYPE, Tree, card, client_as, patch_org, version_of

pytestmark = pytest.mark.django_db

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=ZoneInfo("Asia/Tashkent"))
URL = "/api/organizations/profile-requests"
PHONE = {"profile": {"director": {"phone": "+998 (69) 555-01-01"}}}


def ask(client: APIClient, org, body: dict | None = None) -> dict:
    r = patch_org(client, org, body or PHONE)
    assert r.status_code == 200, r.content
    request = r.json()["request"]
    assert request is not None and request["status"] == "pending"
    return request


def decide(client: APIClient, request_id: int, decision: str, note: str | None = None):
    body = {"decision": decision} if note is None else {"decision": decision, "note": note}
    return client.post(f"{URL}/{request_id}/decision", body, format="json")


def listed(client: APIClient, query: str = "") -> list[dict]:
    r = client.get(f"{URL}?{query}" if query else URL)
    assert r.status_code == 200, r.content
    assert set(r.json()) == {"results"}
    return r.json()["results"]


# ───────────── kim ko'radi ─────────────


def test_requests_visibility(district_akm: APIClient, region_akm: APIClient, manager: APIClient, leader: APIClient, tree: Tree) -> None:
    chust_akm = client_as("chust", ["akm"], tree.chust)
    first = ask(district_akm, tree.kosonsoy)
    second = ask(chust_akm, tree.chust, {"profile": {"population": 90_000}})

    # boshqaruvchi va rahbar — hammasini (yangisi birinchi)
    for client in (manager, leader):
        assert [r["id"] for r in listed(client)] == [second["id"], first["id"]]
    # AKM — faqat o'z tashkilotinikini; viloyat AKM ham tumanlarinikini ko'rmaydi
    assert [r["id"] for r in listed(district_akm)] == [first["id"]]
    assert [r["id"] for r in listed(chust_akm)] == [second["id"]]
    assert listed(region_akm) == []
    own = ask(region_akm, tree.namangan)
    assert [r["id"] for r in listed(region_akm)] == [own["id"]]
    assert listed(client_as("yetim", ["akm"])) == []


def test_requests_filters(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    chust_akm = client_as("chust", ["akm"], tree.chust)
    first = ask(district_akm, tree.kosonsoy)
    second = ask(chust_akm, tree.chust)
    assert decide(manager, first["id"], "rejected").status_code == 200

    assert [r["id"] for r in listed(manager, "status=pending")] == [second["id"]]
    assert [r["id"] for r in listed(manager, "status=rejected")] == [first["id"]]
    assert [r["id"] for r in listed(manager, f"orgId={tree.kosonsoy.pk}")] == [first["id"]]
    assert listed(manager, f"orgId={tree.kogon.pk}") == []
    # filtr qamrovni kengaytirmaydi
    assert listed(district_akm, f"orgId={tree.chust.pk}") == []
    for bad in ("status=done", "orgId=abc"):
        assert manager.get(f"{URL}?{bad}").status_code == 400, bad


def test_requests_require_login() -> None:
    assert APIClient().get(URL).status_code == 401
    assert APIClient().post(f"{URL}/1/decision", {"decision": "approved"}, format="json").status_code == 401


# ───────────── tasdiqlash ─────────────


def test_approve_applies_changes(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    with time_machine.travel(T0, tick=False):
        request = ask(district_akm, tree.kosonsoy, {"profile": {"director": {"phone": "+998 (69) 555-01-01"}, "population": 215_000}})
    assert datetime.fromisoformat(request["requestedAt"]) == T0

    with time_machine.travel(T0.replace(hour=15), tick=False):
        r = decide(manager, request["id"], "approved", "Hujjat bilan tasdiqlandi")
    assert r.status_code == 200, r.content
    assert r["Cache-Control"] == "no-store"
    body = r.json()
    assert set(body) == {"request", "organization"}
    decided = body["request"]
    approver = User.objects.get(login="boshqaruvchi")
    assert (decided["id"], decided["status"], decided["note"]) == (request["id"], "approved", "Hujjat bilan tasdiqlandi")
    assert decided["decidedBy"] == {"id": approver.pk, "fullName": approver.full_name}
    assert datetime.fromisoformat(decided["decidedAt"]) == T0.replace(hour=15)
    assert decided["changes"] == request["changes"]

    org = body["organization"]
    assert (org["profile"]["director"]["phone"], org["profile"]["population"], org["version"]) == ("+998 (69) 555-01-01", 215_000, 2)
    # AKM ham yangi profilni va qarorni ko'radi
    assert card(district_akm, tree.kosonsoy)["profile"]["population"] == 215_000
    assert [(r["id"], r["status"]) for r in listed(district_akm)] == [(request["id"], "approved")]


def test_approve_applies_photos_and_mobile_points(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    request = ask(
        district_akm,
        tree.kosonsoy,
        {
            "profile": {
                "photos": [{"url": "/media/bino.jpg", "caption": "Bino", "kind": "exterior", "isMain": True}],
                "mobilePoints": [{"name": "Mahalla punkti", "address": "Bog'ishamol MFY", "kind": "ko'chma punkt"}],
                "workingHours": [{"day": "Du", "open": "09:00", "close": "18:00"}],
            }
        },
    )
    assert not OrganizationPhoto.objects.exists()  # tasdiqlanmaguncha hech narsa yozilmaydi
    profile = decide(manager, request["id"], "approved").json()["organization"]["profile"]
    (photo,) = profile["photos"]
    assert (photo["url"], photo["caption"], photo["kind"], photo["isMain"]) == ("/media/bino.jpg", "Bino", "exterior", True)
    assert [(p["name"], p["kind"]) for p in profile["mobilePoints"]] == [("Mahalla punkti", "ko'chma punkt")]
    assert profile["workingHours"] == [{"day": "Du", "open": "09:00", "close": "18:00"}]


def test_approve_is_audited(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    request = ask(district_akm, tree.kosonsoy)
    decide(manager, request["id"], "approved", "Ma'qul")
    approver = User.objects.get(login="boshqaruvchi")

    decision = AuditLog.objects.get(action="profile_request.approve")
    assert (decision.object_type, decision.object_id, decision.actor_id, decision.role) == (
        REQUEST_TYPE,
        str(request["id"]),
        approver.pk,
        "manager",
    )
    assert decision.before == {"status": "pending"}
    assert decision.after == {"status": "approved", "note": "Ma'qul", "orgId": tree.kosonsoy.pk}

    applied = AuditLog.objects.get(object_type=ORG_TYPE, object_id=str(tree.kosonsoy.pk))
    assert applied.action == "organization.update_moderated"
    assert (applied.actor_id, applied.role) == (approver.pk, "manager")
    assert applied.before == {"profile.director.phone": None}
    assert applied.after == {"profile.director.phone": "+998 (69) 555-01-01"}
    # kartadagi tarixda — moderatsiya orqali o'zgargani ko'rinadi
    (entry,) = card(district_akm, tree.kosonsoy)["history"]
    assert (entry["field"], entry["to"]) == ("profile.director.phone", "+998 (69) 555-01-01")
    assert "oderatsiya" in entry["note"]


def test_requested_value_wins_over_a_later_direct_edit(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    request = ask(district_akm, tree.kosonsoy)
    patch_org(manager, tree.kosonsoy, {"profile": {"director": {"phone": "+998 (69) 555-09-09", "fullName": "Aziz Karimov"}}})
    org = decide(manager, request["id"], "approved").json()["organization"]
    assert org["profile"]["director"]["phone"] == "+998 (69) 555-01-01"
    assert org["profile"]["director"]["fullName"] == "Aziz Karimov"  # so'rovda bo'lmagan maydonga tegilmaydi
    assert org["version"] == 3
    applied = AuditLog.objects.get(action="organization.update_moderated")
    assert applied.before == {"profile.director.phone": "+998 (69) 555-09-09"}  # qaror paytidagi haqiqiy qiymat


# ───────────── rad etish ─────────────


def test_reject_leaves_profile_untouched(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    request = ask(district_akm, tree.kosonsoy)
    r = decide(manager, request["id"], "rejected", "Telefon raqami tasdiqlanmadi")
    assert r.status_code == 200, r.content
    body = r.json()
    assert (body["request"]["status"], body["request"]["note"]) == ("rejected", "Telefon raqami tasdiqlanmadi")
    assert body["request"]["decidedBy"]["id"] == User.objects.get(login="boshqaruvchi").pk
    assert body["organization"]["profile"]["director"]["phone"] is None
    assert version_of(tree.kosonsoy) == 1

    entry = AuditLog.objects.get(action="profile_request.reject")
    assert (entry.object_type, entry.object_id) == (REQUEST_TYPE, str(request["id"]))
    assert entry.after == {"status": "rejected", "note": "Telefon raqami tasdiqlanmadi", "orgId": tree.kosonsoy.pk}
    assert not AuditLog.objects.filter(object_type=ORG_TYPE).exists()
    # rad etilgandan keyin AKM qaytadan so'ray oladi
    again = ask(district_akm, tree.kosonsoy)
    assert again["id"] != request["id"]


def test_note_is_optional(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    request = ask(district_akm, tree.kosonsoy)
    assert decide(manager, request["id"], "rejected").json()["request"]["note"] == ""


# ───────────── kim qaror beradi ─────────────


@pytest.mark.parametrize("viewer", ["district_akm", "region_akm", "leader"])
@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_only_manager_decides(request: pytest.FixtureRequest, district_akm: APIClient, tree: Tree, viewer: str, decision: str) -> None:
    pending = ask(district_akm, tree.kosonsoy)
    r = decide(request.getfixturevalue(viewer), pending["id"], decision)
    assert r.status_code == 403
    assert r.json() == {"detail": "Bu amal uchun ruxsat yo'q", "code": "permission_denied"}
    assert ProfileChangeRequest.objects.get(pk=pending["id"]).status == "pending"
    assert version_of(tree.kosonsoy) == 1


def test_decision_can_be_made_only_once(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    request = ask(district_akm, tree.kosonsoy)
    assert decide(manager, request["id"], "rejected", "Yo'q").status_code == 200
    for decision in ("approved", "rejected"):
        r = decide(client_as("ikkinchi", ["manager"]) if decision == "approved" else manager, request["id"], decision)
        assert r.status_code == 409, r.content
        assert r.json()["code"] == "invalid_state"
    fresh = ProfileChangeRequest.objects.get(pk=request["id"])
    assert (fresh.status, fresh.note) == ("rejected", "Yo'q")
    assert version_of(tree.kosonsoy) == 1
    assert AuditLog.objects.filter(action__startswith="profile_request.").count() == 2  # create + reject


@pytest.mark.parametrize(
    "body", [{}, {"decision": "maybe"}, {"decision": "pending"}, {"decision": "cancelled"}, {"decision": "approved", "note": "x" * 2001}]
)
def test_bad_decision_body(district_akm: APIClient, manager: APIClient, tree: Tree, body: dict) -> None:
    request = ask(district_akm, tree.kosonsoy)
    r = manager.post(f"{URL}/{request['id']}/decision", body, format="json")
    assert r.status_code == 400
    assert r.json()["code"] == "validation_error"
    assert ProfileChangeRequest.objects.get(pk=request["id"]).status == "pending"


def test_missing_request_is_404(manager: APIClient) -> None:
    assert decide(manager, 99999999, "approved").status_code == 404


@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
def test_request_cannot_be_edited_or_deleted(district_akm: APIClient, manager: APIClient, tree: Tree, method: str) -> None:
    request = ask(district_akm, tree.kosonsoy)
    assert getattr(manager, method)(f"{URL}/{request['id']}/decision", {"decision": "approved"}, format="json").status_code == 405
    assert getattr(manager, method)(f"{URL}/{request['id']}", {"status": "approved"}, format="json").status_code == 404
    assert ProfileChangeRequest.objects.get(pk=request["id"]).status == "pending"


# ───────────── bitta tashkilot — bitta kutilayotgan so'rov ─────────────


def test_new_request_replaces_the_pending_one_and_keeps_its_fields(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    first = ask(district_akm, tree.kosonsoy)
    second = ask(district_akm, tree.kosonsoy, {"profile": {"contacts": {"email": "kosonsoy@akm.uz"}}})
    assert second["id"] != first["id"]
    assert {c["field"]: c["to"] for c in second["changes"]} == {
        "profile.director.phone": "+998 (69) 555-01-01",
        "profile.contacts.email": "kosonsoy@akm.uz",
    }
    assert [(r["id"], r["status"]) for r in listed(manager)] == [(second["id"], "pending"), (first["id"], "cancelled")]
    assert ProfileChangeRequest.objects.filter(organization=tree.kosonsoy, status="pending").count() == 1
    assert AuditLog.objects.get(action="profile_request.cancel").object_id == str(first["id"])

    # eski (bekor qilingan) so'rov bo'yicha qaror berib bo'lmaydi
    r = decide(manager, first["id"], "approved")
    assert r.status_code == 409 and r.json()["code"] == "invalid_state"
    assert card(manager, tree.kosonsoy)["profile"]["director"]["phone"] is None

    profile = decide(manager, second["id"], "approved").json()["organization"]["profile"]
    assert (profile["director"]["phone"], profile["contacts"]["email"]) == ("+998 (69) 555-01-01", "kosonsoy@akm.uz")


def test_later_value_for_the_same_field_wins(district_akm: APIClient, tree: Tree) -> None:
    ask(district_akm, tree.kosonsoy)
    second = ask(district_akm, tree.kosonsoy, {"profile": {"director": {"phone": "+998 (69) 555-07-07"}}})
    assert [(c["field"], c["from"], c["to"]) for c in second["changes"]] == [("profile.director.phone", None, "+998 (69) 555-07-07")]


def test_same_request_twice_is_not_duplicated(district_akm: APIClient, tree: Tree) -> None:
    first = ask(district_akm, tree.kosonsoy)
    again = ask(district_akm, tree.kosonsoy)
    assert again["id"] == first["id"]
    assert ProfileChangeRequest.objects.count() == 1
    assert AuditLog.objects.filter(action__startswith="profile_request.").count() == 1


def test_reverting_everything_cancels_the_pending_request(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    first = ask(district_akm, tree.kosonsoy)
    r = patch_org(district_akm, tree.kosonsoy, {"profile": {"director": {"phone": None}}})
    assert r.status_code == 200
    assert r.json()["request"] is None
    assert [(x["id"], x["status"]) for x in listed(manager)] == [(first["id"], "cancelled")]
    assert decide(manager, first["id"], "approved").status_code == 409


def test_database_allows_only_one_pending_request_per_organization(district_akm: APIClient, tree: Tree) -> None:
    ask(district_akm, tree.kosonsoy)
    author = User.objects.get(login="kosonsoy")
    with pytest.raises(IntegrityError), transaction.atomic():
        ProfileChangeRequest.objects.create(organization=tree.kosonsoy, requested_by=author, changes=[], status="pending")
    # boshqa tashkilotga — mumkin
    ProfileChangeRequest.objects.create(organization=tree.chust, requested_by=author, changes=[], status="pending")


def test_manager_direct_edit_does_not_touch_pending_request(district_akm: APIClient, manager: APIClient, tree: Tree) -> None:
    request = ask(district_akm, tree.kosonsoy)
    patch_org(manager, tree.kosonsoy, {"profile": {"population": 10}})
    assert [(r["id"], r["status"]) for r in listed(manager)] == [(request["id"], "pending")]
