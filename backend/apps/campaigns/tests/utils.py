"""E'lonlar (campaigns) testlari uchun umumiy yordamchilar: namunaviy dunyo, so'rov tanalari, API chaqiruvlari, audit.

Spetsifikatsiya: docs/campaigns-spec.md. Bu yerda kutilgan natijalar YO'Q (kalit ro'yxatlaridan tashqari) — faqat kirish
ma'lumotini qurish va qisqa chaqiruvlar. Kutilgan natijalar testlarning o'zida, spetsifikatsiyadan olinadi.

Dunyo (`apps.organizations.tests.utils.make_tree` + ikkita e'lon qilingan shakl):

    Milliy kutubxona (Toshkent shahri)
    ├── Namangan viloyati AKM ── Kosonsoy tuman AKM, Chust tuman AKM
    └── Buxoro viloyati AKM ──── Kogon shahar AKM, Olot tuman AKM

    J1 — viloyat va tuman AKMlari to'ldiradi (`appliesTo = ["region", "district"]`);
    J2 — faqat viloyat AKMlari (`appliesTo = ["region"]`).

`apps.campaigns` modellari funksiyalar ichida import qilinadi: bu modul implementatsiyaning qaysidir qismi hali yo'q
bo'lganda ham yuklanadi.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from rest_framework.response import Response
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User
from apps.organizations.models import Organization
from apps.organizations.tests.utils import Tree, make_tree
from apps.templates.models import Template
from apps.templates.tests.utils import assert_error as assert_error
from apps.templates.tests.utils import make_template
from apps.templates.tests.utils import text_of as text_of

URL = "/api/campaigns"
SETTINGS_URL = "/api/settings/scoring"
CAMPAIGN_TYPE = "campaigns.campaign"
SETTINGS_TYPE = "report_templates.scoringsettings"
MANAGER_LOGIN = "boshqaruvchi"
MISSING_ID = 999_999_999

TASHKENT = ZoneInfo("Asia/Tashkent")
DAY = timedelta(days=1)
PERIOD = "2026-Q3"
OPENS_AT = datetime(2026, 10, 1, 9, 0, tzinfo=TASHKENT)
DEADLINE = datetime(2026, 10, 18, 18, 0, tzinfo=TASHKENT)
#: vaqtga bog'liq testlardagi «hozir» (`time_machine`): standart e'lon ochilgan, umumiy muddati hali tugamagan
NOW = datetime(2026, 10, 10, 12, 0, tzinfo=TASHKENT)
REASON = "Texnik nosozlik tufayli"

#: e'lon obyekti (spetsifikatsiya 2.1-jadval, «JSON» ustuni + 2.2, 2.3, 2.4)
CAMPAIGN_KEYS = frozenset(
    {
        "id",
        "title",
        "period",
        "status",
        "opensAt",
        "deadline",
        "reminders",
        "latePolicy",
        "scoringSnapshot",
        "createdBy",
        "publishedAt",
        "publishedBy",
        "closedAt",
        "closedBy",
        "createdAt",
        "updatedAt",
        "version",
        "templateIds",
        "audience",
        "extensions",
    }
)
#: `templateIds` elementi (2.2)
TEMPLATE_REF_KEYS = frozenset({"templateId", "version", "code", "title", "status"})
#: `audience` (2.3)
AUDIENCE_KEYS = frozenset({"levels", "regionIds", "orgIds"})
#: `extensions` elementi (2.4)
EXTENSION_KEYS = frozenset({"id", "orgId", "deadline", "previousDeadline", "reason", "at", "by"})
#: `createdBy` / `publishedBy` / `closedBy` / `by`
PERSON_KEYS = frozenset({"id", "fullName"})
#: global ball sozlamalarining to'qqiz kaliti (4-bo'lim jadvali)
SETTINGS_KEYS = frozenset(
    {
        "base",
        "severity",
        "perRuleCap",
        "emptyRequiredCell",
        "late",
        "returnedForRevision",
        "justification",
        "templateWeights",
        "qualityIndex",
    }
)
#: yopish oldi xulosasi (5.7)
CLOSE_PREVIEW_KEYS = frozenset(
    {"organizations", "expectedReports", "deadlinePending", "extendedOrgs", "unsent", "returned", "awaitingReview"}
)
#: monitoring (5.10)
MONITORING_KEYS = frozenset({"campaignId", "status", "summary", "templates", "regions", "organizations"})
MONITORING_SUMMARY_KEYS = frozenset({"organizations", "expectedReports", "statusCounts"})
MONITORING_TEMPLATE_KEYS = frozenset({"templateId", "code", "title", "version", "expectedReports"})
MONITORING_REGION_KEYS = frozenset({"regionId", "organizations", "expectedReports"})
MONITORING_ORG_KEYS = frozenset(
    {
        "orgId",
        "name",
        "shortName",
        "level",
        "regionId",
        "parentId",
        "deadline",
        "extended",
        "templateCodes",
        "expectedReports",
        "statusCounts",
    }
)


# ───────────── dunyo ─────────────


@dataclass(frozen=True)
class World:
    tree: Tree
    j1: Template  # viloyat va tuman AKMlari
    j2: Template  # faqat viloyat AKMlari


def published_template(code: str, applies_to: Iterable[str] = ("region", "district"), **over: Any) -> Template:
    """E'lon qilingan shakl versiyasi — to'g'ridan-to'g'ri bazada (shakllar API'siga bog'lanmaslik uchun)."""
    return make_template(code, status="published", applies_to=list(applies_to), **over)


def make_world(tree: Tree | None = None) -> World:
    return World(
        tree=tree or make_tree(),
        j1=published_template("J1", ["region", "district"]),
        j2=published_template("J2", ["region"]),
    )


def archive_org(org: Organization) -> None:
    """Tashkilotni to'g'ridan-to'g'ri bazada arxivlaydi (reestr API'sining «ostida faol tumanlari bor» qoidasiga bog'lanmaslik uchun)."""
    Organization.objects.filter(pk=org.pk).update(status="archived")


def person(login: str = MANAGER_LOGIN) -> dict[str, Any]:
    """Foydalanuvchining javoblardagi ko'rinishi: `{"id", "fullName"}`."""
    user = User.objects.get(login=login)
    return {"id": user.pk, "fullName": user.full_name}


REPORT_STATUSES = ("not_started", "draft", "submitted", "in_review", "returned", "accepted", "missed")


def counts(**given: int) -> dict[str, int]:
    """`statusCounts` — yetti holatning hammasi (berilmaganlari 0)."""
    return {**dict.fromkeys(REPORT_STATUSES, 0), **given}


# ───────────── vaqt ─────────────


def iso(value: datetime) -> str:
    return value.isoformat()


def parse_time(value: str) -> datetime:
    """ISO satr → vaqt (audit jurnalidagi «Z» qo'shimchali ko'rinish bilan ham)."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# ───────────── so'rov tanalari ─────────────


def refs(templates: Iterable[Template | int]) -> list[dict[str, Any]]:
    """`templateIds` — shakl yozuvlari (yoki id'lari) ro'yxatidan."""
    return [{"templateId": t if isinstance(t, int) else t.pk} for t in templates]


def campaign_body(templates: Iterable[Template | int], **over: Any) -> dict[str, Any]:
    """`POST /api/campaigns` tanasi: barcha viloyat va tuman AKMlari uchun 2026-yil 3-chorak e'loni."""
    body: dict[str, Any] = {
        "title": "2026-yil 3-chorak hisoboti",
        "period": PERIOD,
        "templateIds": refs(templates),
        "audience": {"levels": ["region", "district"]},
        "opensAt": iso(OPENS_AT),
        "deadline": iso(DEADLINE),
    }
    body.update(over)
    return body


def without(body: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {key: value for key, value in body.items() if key not in keys}


def extension_body(org_id: int | None, deadline: datetime, reason: str = REASON) -> dict[str, Any]:
    return {"orgId": org_id, "deadline": iso(deadline), "reason": reason}


# ───────────── API chaqiruvlari ─────────────


def url_of(pk: int, action: str | None = None) -> str:
    return f"{URL}/{pk}/{action}" if action else f"{URL}/{pk}"


def create_draft(client: APIClient, templates: Iterable[Template | int], **over: Any) -> dict[str, Any]:
    r = client.post(URL, campaign_body(templates, **over), format="json")
    assert r.status_code == 201, r.content
    return r.json()


def publish(client: APIClient, pk: int, **body: Any) -> dict[str, Any]:
    r = client.post(url_of(pk, "publish"), body, format="json")
    assert r.status_code == 200, r.content
    return r.json()


def create_published(client: APIClient, templates: Iterable[Template | int], **over: Any) -> dict[str, Any]:
    return publish(client, create_draft(client, templates, **over)["id"])


def post_extend(client: APIClient, pk: int, org_id: int | None, deadline: datetime, reason: str = REASON) -> Response:
    return client.post(url_of(pk, "extend"), extension_body(org_id, deadline, reason), format="json")


def extend(client: APIClient, pk: int, org_id: int | None, deadline: datetime, reason: str = REASON) -> dict[str, Any]:
    r = post_extend(client, pk, org_id, deadline, reason)
    assert r.status_code == 200, r.content
    return r.json()


def post_close(client: APIClient, pk: int, body: dict[str, Any] | None = None) -> Response:
    return client.post(url_of(pk, "close"), body or {}, format="json")


def close(client: APIClient, pk: int, **body: Any) -> dict[str, Any]:
    r = post_close(client, pk, body)
    assert r.status_code == 200, r.content
    return r.json()


def create_closed(client: APIClient, templates: Iterable[Template | int], **over: Any) -> dict[str, Any]:
    """E'lon qilingan va darhol yopilgan e'lon (alohida uzaytirishlari yo'q — tasdiq so'ralmaydi)."""
    return close(client, create_published(client, templates, **over)["id"])


def post_remind(client: APIClient, pk: int, org_ids: Iterable[int]) -> Response:
    return client.post(url_of(pk, "remind"), {"orgIds": list(org_ids)}, format="json")


def fetch(client: APIClient, pk: int) -> dict[str, Any]:
    r = client.get(url_of(pk))
    assert r.status_code == 200, r.content
    return r.json()


def listing(client: APIClient, query: str = "") -> list[dict[str, Any]]:
    r = client.get(URL + query)
    assert r.status_code == 200, r.content
    return r.json()["results"]


def patch(client: APIClient, pk: int, body: dict[str, Any]) -> Response:
    return client.patch(url_of(pk), body, format="json")


def save(client: APIClient, campaign: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """Qoralamani tahrirlaydi (`version` — berilgan obyektdagi qiymat) va yangilangan e'lonni qaytaradi."""
    r = patch(client, campaign["id"], {"version": campaign["version"], **fields})
    assert r.status_code == 200, r.content
    return r.json()


def close_preview(client: APIClient, pk: int) -> dict[str, Any]:
    r = client.get(url_of(pk, "close-preview"))
    assert r.status_code == 200, r.content
    return r.json()


def monitoring(client: APIClient, pk: int) -> dict[str, Any]:
    r = client.get(url_of(pk, "monitoring"))
    assert r.status_code == 200, r.content
    return r.json()


# ───────────── global ball sozlamalari ─────────────


def get_settings(client: APIClient) -> dict[str, Any]:
    r = client.get(SETTINGS_URL)
    assert r.status_code == 200, r.content
    return r.json()


def change_settings(client: APIClient, **over: Any) -> dict[str, Any]:
    """Joriy sozlamalarni o'qiydi, berilgan yuqori darajadagi kalitlarni almashtirib saqlaydi va yangi obyektni qaytaradi."""
    current = get_settings(client)
    body = {**{key: current[key] for key in SETTINGS_KEYS}, "version": current["version"], **over}
    r = client.put(SETTINGS_URL, body, format="json")
    assert r.status_code == 200, r.content
    return r.json()


# ───────────── baza (API'siz) ─────────────


def row(pk: int) -> dict[str, Any]:
    """Bazadagi e'lon yozuvining barcha maydonlari (o'zgarmaganini solishtirish uchun)."""
    from apps.campaigns.models import Campaign

    return Campaign.objects.filter(pk=pk).values().get()


def campaign_obj(pk: int) -> Any:
    """`Campaign` obyekti — `coverage.plan()` va ilgaklarga berish uchun."""
    from apps.campaigns.models import Campaign

    return Campaign.objects.get(pk=pk)


def database_state() -> tuple[list[tuple[Any, ...]], int, int]:
    """E'lonlar, uzaytirishlar soni va audit jurnali hajmi — rad etilgan so'rov hech birini o'zgartirmasligi kerak."""
    from apps.campaigns.models import Campaign, DeadlineExtension

    rows = sorted(Campaign.objects.values_list("pk", "title", "period", "status", "deadline", "version"))
    return rows, DeadlineExtension.objects.count(), AuditLog.objects.count()


# ───────────── audit ─────────────


def campaign_audit() -> list[AuditLog]:
    """E'lonlarga tegishli barcha audit yozuvlari, yozilish tartibida."""
    return list(AuditLog.objects.filter(action__startswith="campaign.").order_by("id"))


def audit_actions(pk: int | None = None) -> list[str]:
    entries = campaign_audit()
    if pk is not None:
        entries = [entry for entry in entries if entry.object_id == str(pk)]
    return [entry.action for entry in entries]


def written_by(action: Callable[[], Any]) -> tuple[Any, list[AuditLog]]:
    """Amalni bajaradi va shu davrda yozilgan (istalgan) audit yozuvlarini qaytaradi."""
    seen = set(AuditLog.objects.values_list("pk", flat=True))
    result = action()
    return result, [entry for entry in AuditLog.objects.order_by("id") if entry.pk not in seen]
