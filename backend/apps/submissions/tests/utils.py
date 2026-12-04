"""Hisobotlar (submissions) testlari uchun umumiy yordamchilar: namunaviy dunyo, qiymatlar, API chaqiruvlari, baza, audit.

Spetsifikatsiya: docs/submissions-spec.md. Bu yerda kutilgan natijalar YO'Q (kalit ro'yxatlaridan tashqari) — faqat kirish
ma'lumotini qurish va qisqa chaqiruvlar. Kutilgan natijalar testlarning o'zida, spetsifikatsiyadan olinadi.

Dunyo (`apps.organizations.tests.utils.make_tree` + ikkita e'lon qilingan shakl):

    Milliy kutubxona (Toshkent shahri)
    ├── Namangan viloyati AKM ── Kosonsoy tuman AKM, Chust tuman AKM
    └── Buxoro viloyati AKM ──── Kogon shahar AKM, Olot tuman AKM

    J1 — viloyat va tuman AKMlari to'ldiradi; J2 — faqat viloyat AKMlari. Ikkalasi bir xil tuzilmada:
    ustunlar `a`, `g.x`, `g.y`; qatorlar `1` (Σ) → `1.1`, `1.2`; `2`. Dvigatel topilmalari (`engine/` bilan tekshirilgan):

      • bo'sh shakl                       → `J1-G-EMPTY@*`      (block — yuborilmaydi, ball 0)
      • `1` ≠ `1.1` + `1.2`               → `J1-AUTO-SUM-1@1/a` (error, −5)
      • `1.1` > `2`                       → `J1-R01@1.1/a`      (warning, −2 — asoslanadi)
      • `1.2` > `2` (`a` ustunida)        → `J1-R02@1.2/a`      (block — qo'lda yozilgan bloklovchi qoida)
      • sonli katakda matn                → `J1-G-NUM@2/a`      (block)

`apps.submissions` modellari va modullari funksiyalar ichida import qilinadi: bu modul implementatsiyaning qaysidir qismi
hali yo'q bo'lganda ham yuklanadi.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable
from datetime import timedelta
from typing import Any

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.test import APIClient

import engine
from apps.campaigns.tests import utils as campaign_utils
from apps.campaigns.tests.utils import DAY as DAY
from apps.campaigns.tests.utils import DEADLINE as DEADLINE
from apps.campaigns.tests.utils import MANAGER_LOGIN as MANAGER_LOGIN
from apps.campaigns.tests.utils import MISSING_ID as MISSING_ID
from apps.campaigns.tests.utils import NOW as NOW
from apps.campaigns.tests.utils import OPENS_AT as OPENS_AT
from apps.campaigns.tests.utils import PERIOD as PERIOD
from apps.campaigns.tests.utils import TASHKENT as TASHKENT
from apps.campaigns.tests.utils import World as World
from apps.campaigns.tests.utils import assert_error as assert_error
from apps.campaigns.tests.utils import campaign_obj as campaign_obj
from apps.campaigns.tests.utils import change_settings as change_settings
from apps.campaigns.tests.utils import create_draft as create_draft
from apps.campaigns.tests.utils import create_published as create_published
from apps.campaigns.tests.utils import extend as extend
from apps.campaigns.tests.utils import get_settings as get_settings
from apps.campaigns.tests.utils import iso as iso
from apps.campaigns.tests.utils import parse_time as parse_time
from apps.campaigns.tests.utils import person as person
from apps.campaigns.tests.utils import text_of as text_of
from apps.campaigns.tests.utils import written_by as written_by
from apps.core.models import AuditLog, User
from apps.organizations.models import Organization
from apps.organizations.tests.utils import Tree, make_tree
from apps.templates.models import Template
from apps.templates.tests.utils import make_template, manual_rule

#: e'lon amallari — boshqa nom bilan (hisobot yordamchilari bilan adashmaslik uchun)
close_campaign = campaign_utils.close
publish_campaign = campaign_utils.publish
post_close_campaign = campaign_utils.post_close
post_remind = campaign_utils.post_remind
close_preview = campaign_utils.close_preview
monitoring = campaign_utils.monitoring
fetch_campaign = campaign_utils.fetch

URL = "/api/submissions"
SUBMIT_URL = f"{URL}/submit"
ORG_RESULT_URL = f"{URL}/org-result"
SUBMISSION_TYPE = "submissions.submission"
MINUTE = timedelta(minutes=1)

STATUSES = ("not_started", "draft", "submitted", "in_review", "returned", "accepted", "missed")
#: tahrir holatlari (1-bo'lim)
EDITABLE = ("not_started", "draft", "returned")
#: qulflangan holatlar
LOCKED = ("submitted", "in_review", "accepted")
#: tahrir holatida bo'lmaganlar
NOT_EDITABLE = (*LOCKED, "missed")
SEVERITIES = ("block", "error", "warning", "info")
ZERO_COUNTS = dict.fromkeys(SEVERITIES, 0)

#: qisqa hisobot (4.1)
SUMMARY_KEYS = frozenset(
    {
        "id",
        "campaignId",
        "period",
        "orgId",
        "regionId",
        "templateId",
        "templateCode",
        "templateVersion",
        "status",
        "fill",
        "findingCounts",
        "frozenScore",
        "lateDays",
        "returnCount",
        "firstSubmittedAt",
        "submittedAt",
        "acceptedAt",
        "deadline",
        "openComments",
        "attachmentCount",
        "createdAt",
        "updatedAt",
        "version",
    }
)
#: to'liq hisobot (4.2)
SUBMISSION_KEYS = SUMMARY_KEYS | {
    "values",
    "dynamicRows",
    "findings",
    "score",
    "comments",
    "attachments",
    "justifications",
    "history",
    "versions",
    "editable",
}
FILL_KEYS = frozenset({"rows", "filledRows", "cells", "filledCells"})
PERSON_KEYS = frozenset({"id", "fullName"})
#: `versions` elementi (2.2) va yuborish nusxasi (4.9)
VERSION_REF_KEYS = frozenset({"version", "at", "score", "by"})
VERSION_KEYS = VERSION_REF_KEYS | {"values", "dynamicRows"}
#: `history` elementi (2.3)
EVENT_KEYS = frozenset({"id", "from", "to", "at", "by", "byRole", "note", "cells", "score"})
#: `comments` elementi (2.4)
COMMENT_KEYS = frozenset({"id", "cell", "kind", "text", "at", "author", "authorRole", "resolved", "resolvedAt"})
#: `attachments` elementi (2.5)
ATTACHMENT_KEYS = frozenset({"id", "name", "size", "mime", "rowCode", "uploadedAt", "uploadedBy", "url"})
#: `justifications` elementi (2.6)
JUSTIFICATION_KEYS = frozenset(
    {"id", "findingKey", "ruleId", "text", "author", "createdAt", "status", "valueStamp", "decidedAt", "decidedBy", "decisionNote"}
)
#: tekshiruv natijasi (4.4) — `include` siz
VALIDATE_KEYS = frozenset(
    {
        "submissionId",
        "status",
        "templateCode",
        "findings",
        "score",
        "impacts",
        "counts",
        "ruleErrors",
        "fill",
        "justifications",
        "canSubmit",
        "problems",
        "engine",
    }
)
SCORE_KEYS = frozenset({"base", "deductions", "emptyRequired", "blockers", "total"})
#: tashkilotning e'lon bo'yicha bali (4.10)
ORG_RESULT_KEYS = frozenset(
    {"campaignId", "orgId", "parts", "score", "lateDays", "returnCount", "submitted", "total", "onTime", "completeness"}
)
ORG_RESULT_PART_KEYS = frozenset({"code", "weight", "submissionId", "status", "score", "findings", "errors", "warnings", "blockers"})
CAMPAIGN_SCORE_KEYS = frozenset({"weighted", "latePenalty", "returnPenalty", "total", "parts"})

#: fayl mazmunlari (4.6: fayl boshi tekshiriladi)
PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< >>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01" + b"\x00" * 32 + b"\xff\xd9"
ZIP = b"PK\x03\x04\x14\x00\x06\x00" + b"\x00" * 64  # docx / xlsx — ZIP konteyner
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64  # doc / xls — OLE konteyner


# ───────────── dunyo va shakllar ─────────────


def block_rule(code: str = "J1", n: int = 2) -> dict[str, Any]:
    """Qo'lda yozilgan BLOKLOVCHI qoida: `a` ustunida 1.2-qator ≤ 2-qator."""
    return manual_rule(code, n, left="1.2", columns="a", severity="block", message="1.2-qator 2-qatordan oshmasligi kerak")


def form(code: str, applies_to: Iterable[str] = ("region", "district"), **over: Any) -> Template:
    """E'lon qilingan shakl versiyasi — to'g'ridan-to'g'ri bazada. Standart: namunaviy ustun / qatorlar, qoidasiz."""
    over.setdefault("rules", [])
    return make_template(code, status="published", applies_to=list(applies_to), **over)


def dynamic_form(code: str = "Y1") -> Template:
    """`1`-qator ostiga dinamik qator qo'shsa bo'ladigan shakl (`allowDynamicRows`), `2` — oddiy qator."""
    rows = [
        {"code": "1", "label": "Bo'lim", "childrenRelation": "none", "allowDynamicRows": True},
        {"code": "2", "label": "Boshqa"},
    ]
    return form(code, ["district"], rows=rows)


def extra_row(code: str = "1.d1", label: str = "AKM qo'shgan qator") -> dict[str, Any]:
    return {"code": code, "label": label}


def make_world(tree: Tree | None = None) -> World:
    """Daraxt + J1 (viloyat va tuman; ogohlantirish va bloklovchi qoidali) + J2 (faqat viloyat; ogohlantirish qoidali)."""
    return World(
        tree=tree or make_tree(),
        j1=form("J1", ["region", "district"], rules=[manual_rule("J1"), block_rule("J1")]),
        j2=form("J2", ["region"], rules=[manual_rule("J2")]),
    )


def next_version(template: Template, **over: Any) -> Template:
    """Shaklning yangi e'lon qilingan versiyasi (avvalgisi arxivga o'tadi) — to'g'ridan-to'g'ri bazada."""
    Template.objects.filter(pk=template.pk).update(status="archived", archived_at=timezone.now())
    fields: dict[str, Any] = {
        "number": template.number + 1,
        "family": template.family,
        "applies_to": list(template.applies_to),
        "columns": template.columns,
        "rows": template.rows,
        "rules": template.rules,
    }
    fields.update(over)
    return make_template(template.code, status="published", **fields)


def move_org(org: Organization, parent: Organization) -> None:
    """Tumanni boshqa viloyat AKMi ostiga (va hududiga) ko'chiradi — to'g'ridan-to'g'ri bazada."""
    Organization.objects.filter(pk=org.pk).update(parent=parent, region=parent.region)


# ───────────── qiymatlar (namunaviy shakl uchun) ─────────────


def row(value: Any) -> dict[str, Any]:
    """Bitta qatorning uchala barg ustuni bir xil qiymat bilan."""
    return {"a": value, "g.x": value, "g.y": value}


def clean_values() -> dict[str, Any]:
    """To'liq to'ldirilgan, dvigatel hech narsa topmaydigan jadval (ball 100)."""
    return {"1": row(3), "1.1": row(1), "1.2": row(2), "2": row(5)}


def with_cells(base: dict[str, Any] | None = None, **cells: Any) -> dict[str, Any]:
    """Jadval nusxasida kataklarni almashtiradi: `with_cells(r1_1__a=7)` emas — kalit `"qator/ustun"` ko'rinishida beriladi:
    `with_cells(None, **{"1/a": 9})`."""
    grid = copy.deepcopy(base if base is not None else clean_values())
    for cell, value in cells.items():
        row_code, column = cell.split("/", 1)
        grid.setdefault(row_code, {})[column] = value
    return grid


def error_values() -> dict[str, Any]:
    """`1/a` = 9, bolalari yig'indisi 3 → `J1-AUTO-SUM-1@1/a` (error)."""
    return with_cells(None, **{"1/a": 9})


def warning_values(top: int = 7) -> dict[str, Any]:
    """`1.1/a` = `top` > `2/a` = 5 (yig'indi to'g'ri) → `<KOD>-R01@1.1/a` (warning). `top` o'zgarsa topilma muhri o'zgaradi."""
    return with_cells(None, **{"1.1/a": top, "1/a": top + 2})


def block_values() -> dict[str, Any]:
    """`1.2/a` = 9 > `2/a` = 5 (yig'indi to'g'ri) → `J1-R02@1.2/a` (block) — faqat J1 da."""
    return with_cells(None, **{"1.2/a": 9, "1/a": 10})


WARNING_KEY = "J1-R01@1.1/a"
ERROR_KEY = "J1-AUTO-SUM-1@1/a"
BLOCK_KEY = "J1-R02@1.2/a"
EMPTY_KEY = "J1-G-EMPTY@*"


# ───────────── dvigatel «orakuli» ─────────────


def engine_input(template: Template, values: dict[str, Any], period: str = PERIOD, **extra: Any) -> engine.TemplateInput:
    return engine.TemplateInput(template=template.to_engine_dict(), values=values, period=period, **extra)


def oracle(
    template: Template,
    values: dict[str, Any],
    settings: dict[str, Any],
    period: str = PERIOD,
    *,
    justifications: list[dict[str, Any]] | None = None,
    dynamic_rows: dict[str, Any] | None = None,
    attachments: list[dict[str, Any]] | None = None,
    **context: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Dvigatelning o'zi bergan natija: (topilmalar, ball). `context` — `previous` / `sub_periods` / `related`."""
    current = engine_input(template, values, period, dynamic_rows=dynamic_rows, attachments=attachments)
    found = engine.validate(current, settings, **context).findings
    return found, engine.template_score(found, settings, justifications or [])


# ───────────── e'lonlar ─────────────


def open_dates() -> dict[str, str]:
    """Hozir ochiq, muddati hali tugamagan e'lon sanalari («hozir» ga nisbatan — `time_machine` bilan ham ishlaydi)."""
    now = timezone.now().replace(microsecond=0)
    return {"opensAt": iso(now - 10 * DAY), "deadline": iso(now + 20 * DAY)}


def open_campaign(manager: APIClient, templates: Iterable[Template | int], **over: Any) -> dict[str, Any]:
    """E'lon qilingan, hozir ochiq e'lon (barcha viloyat va tuman AKMlari uchun, agar `audience` berilmasa)."""
    return create_published(manager, templates, **{**open_dates(), **over})


def schedule_open(campaign: Any, opens_at: str) -> None:
    """E'lon qilingan e'lonning ochilish vaqtini kelajakka qo'yadi (bazada, API'siz).

    2026-12-04 dan beri `publish` e'lonni darhol ochadi (kelajakdagi `opensAt` e'lon qilish paytiga tushiriladi), shuning
    uchun «hali ochilmagan» holat API orqali hosil bo'lmaydi — faqat eski (oldin rejalashtirilgan) yozuvlarda qoladi.
    Yuborish himoyasi (6-invariant) shu holat uchun saqlangan va shu yordamchi bilan tekshiriladi."""
    from apps.campaigns.models import Campaign
    from apps.core.admin_base import raw_save

    obj = Campaign.objects.get(pk=pk_of(campaign))
    obj.opens_at = parse_time(opens_at)
    raw_save(obj)


def only(*orgs: Organization) -> dict[str, Any]:
    """`audience` — faqat berilgan tashkilotlar."""
    return {"levels": [], "orgIds": [org.pk for org in orgs]}


# ───────────── baza (API'siz) ─────────────


def pk_of(value: Any) -> int:
    return value if isinstance(value, int) else value["id"] if isinstance(value, dict) else value.pk


def sub(campaign: Any, org: Any, template: Any) -> Any:
    """`Submission` obyekti: e'lon × tashkilot × shakl (id, lug'at yoki obyekt bilan)."""
    from apps.submissions.models import Submission

    return Submission.objects.get(campaign_id=pk_of(campaign), organization_id=pk_of(org), template_id=pk_of(template))


def sub_id(campaign: Any, org: Any, template: Any) -> int:
    return sub(campaign, org, template).pk


def submissions_of(campaign: Any) -> list[Any]:
    from apps.submissions.models import Submission

    return list(Submission.objects.filter(campaign_id=pk_of(campaign)).order_by("id"))


def stored(pk: int) -> dict[str, Any]:
    """Bazadagi hisobot yozuvining barcha maydonlari (o'zgarmaganini solishtirish uchun)."""
    from apps.submissions.models import Submission

    return Submission.objects.filter(pk=pk).values().get()


def force(pk: int, status: str | None = None, **fields: Any) -> None:
    """Hisobot maydonlarini (odatda holatini) to'g'ridan-to'g'ri bazada o'rnatadi — 7-bosqich amallari hali yo'q (2.7)."""
    from apps.submissions.models import Submission

    if status is not None:
        fields["status"] = status
    Submission.objects.filter(pk=pk).update(**fields)


def manager_comment(pk: int, cell: str = "2/a", text: str = "Bu qiymatni tekshiring", login: str = MANAGER_LOGIN, **over: Any) -> Any:
    """Boshqaruvchining katak izohi (7-bosqich yaratadi) — to'g'ridan-to'g'ri bazada."""
    from apps.submissions.models import CellComment

    fields: dict[str, Any] = {
        "submission_id": pk,
        "cell": cell,
        "kind": "manager",
        "text": text,
        "author": User.objects.get(login=login),
        "author_role": "manager",
    }
    fields.update(over)
    return CellComment.objects.create(**fields)


def counts() -> dict[str, int]:
    """Hisobotlarga bog'langan yozuvlar soni."""
    from apps.submissions.models import Attachment, CellComment, Justification, Submission, SubmissionEvent, SubmissionVersion

    return {
        "submissions": Submission.objects.count(),
        "versions": SubmissionVersion.objects.count(),
        "events": SubmissionEvent.objects.count(),
        "comments": CellComment.objects.count(),
        "attachments": Attachment.objects.count(),
        "justifications": Justification.objects.count(),
    }


def database_state() -> tuple[Any, ...]:
    """Hisobotlar (holat, qiymatlar, `version` …), bog'langan yozuvlar va audit jurnali — rad etilgan so'rov hech birini
    o'zgartirmasligi kerak."""
    from apps.submissions.models import Attachment, CellComment, Justification, Submission

    rows = sorted(
        Submission.objects.values_list("pk", "status", "version", "frozen_score", "late_days", "return_count", "submitted_at"),
    )
    grids = {pk: (values, dynamic) for pk, values, dynamic in Submission.objects.values_list("pk", "values", "dynamic_rows")}
    comments = sorted(CellComment.objects.values_list("pk", "resolved"))
    attachments = sorted(Attachment.objects.values_list("pk", "removed_at"))
    justifications = sorted(Justification.objects.values_list("pk", "status", "superseded_at"))
    return rows, grids, counts(), comments, attachments, justifications, AuditLog.objects.count()


def event_pairs(pk: int) -> list[tuple[str, str]]:
    """Hisobot holat tarixi: `(from, to)` juftliklari, yozilish tartibida."""
    from apps.submissions.models import SubmissionEvent

    return list(SubmissionEvent.objects.filter(submission_id=pk).order_by("id").values_list("from_status", "to_status"))


# ───────────── API chaqiruvlari ─────────────


def url_of(pk: int, *parts: Any) -> str:
    return "/".join([URL, str(pk), *(str(part) for part in parts)])


def listing(client: APIClient, query: str = "") -> dict[str, Any]:
    """`GET /api/submissions` — to'liq javob (`results`, `nextAfter`)."""
    r = client.get(URL + query)
    assert r.status_code == 200, r.content
    return r.json()


def results(client: APIClient, query: str = "") -> list[dict[str, Any]]:
    return listing(client, query)["results"]


def fetch(client: APIClient, pk: int) -> dict[str, Any]:
    r = client.get(url_of(pk))
    assert r.status_code == 200, r.content
    return r.json()


def patch_values(client: APIClient, pk: int, values: Any, version: int | None = None, **extra: Any) -> Response:
    """`PATCH …/values` — `version` berilmasa bazadagi joriy qiymat yuboriladi."""
    body = {"version": stored(pk)["version"] if version is None else version, "values": values, **extra}
    return client.patch(url_of(pk, "values"), body, format="json")


def save(client: APIClient, pk: int, values: Any, **extra: Any) -> dict[str, Any]:
    r = patch_values(client, pk, values, **extra)
    assert r.status_code == 200, r.content
    return r.json()


def post_validate(client: APIClient, pk: int, body: dict[str, Any] | None = None) -> Response:
    return client.post(url_of(pk, "validate"), body or {}, format="json")


def validate(client: APIClient, pk: int, **body: Any) -> dict[str, Any]:
    r = post_validate(client, pk, body)
    assert r.status_code == 200, r.content
    return r.json()


def post_submit(client: APIClient, ids: Iterable[int], confirm: Any = True, **extra: Any) -> Response:
    return client.post(SUBMIT_URL, {"ids": list(ids), "confirm": confirm, **extra}, format="json")


def submit(client: APIClient, *ids: int) -> list[dict[str, Any]]:
    r = post_submit(client, ids)
    assert r.status_code == 200, r.content
    return r.json()["results"]


def fill_and_submit(client: APIClient, pk: int, values: dict[str, Any] | None = None) -> dict[str, Any]:
    """Qiymatlarni saqlaydi (standart — toza jadval) va yuboradi; yuborilgan hisobotni qaytaradi."""
    save(client, pk, clean_values() if values is None else values)
    (body,) = submit(client, pk)
    return body


def post_comment(client: APIClient, pk: int, cell: Any = "2/a", text: Any = "Izoh matni", **extra: Any) -> Response:
    return client.post(url_of(pk, "comments"), {"cell": cell, "text": text, **extra}, format="json")


def comment(client: APIClient, pk: int, cell: str = "2/a", text: str = "Izoh matni", **extra: Any) -> dict[str, Any]:
    r = post_comment(client, pk, cell, text, **extra)
    assert r.status_code == 201, r.content
    return r.json()


def post_resolve(client: APIClient, pk: int, comment_id: int) -> Response:
    return client.post(url_of(pk, "comments", comment_id, "resolve"))


def upload_file(name: str = "dalil.pdf", content: bytes = PDF, content_type: str = "application/pdf") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content, content_type=content_type)


def post_attachment(
    client: APIClient,
    pk: int,
    name: str = "dalil.pdf",
    content: bytes = PDF,
    row_code: str | None = None,
    content_type: str = "application/pdf",
) -> Response:
    data: dict[str, Any] = {"file": upload_file(name, content, content_type)}
    if row_code is not None:
        data["rowCode"] = row_code
    return client.post(url_of(pk, "attachments"), data, format="multipart")


def attach(client: APIClient, pk: int, name: str = "dalil.pdf", content: bytes = PDF, row_code: str | None = None) -> dict[str, Any]:
    r = post_attachment(client, pk, name, content, row_code)
    assert r.status_code == 201, r.content
    return r.json()


def download(client: APIClient, pk: int, attachment_id: int) -> Any:
    return client.get(url_of(pk, "attachments", attachment_id, "download"))


def body_of(response: Any) -> bytes:
    """Yuklab olingan fayl mazmuni (oddiy yoki oqimli javob)."""
    if getattr(response, "streaming", False):
        return b"".join(response.streaming_content)
    return response.content


def delete_attachment(client: APIClient, pk: int, attachment_id: int) -> Response:
    return client.delete(url_of(pk, "attachments", attachment_id))


def post_justify(client: APIClient, pk: int, key: Any = WARNING_KEY, text: Any = "Fond qayta hisobga olindi") -> Response:
    return client.post(url_of(pk, "justifications"), {"findingKey": key, "text": text}, format="json")


def justify(client: APIClient, pk: int, key: str = WARNING_KEY, text: str = "Fond qayta hisobga olindi") -> dict[str, Any]:
    r = post_justify(client, pk, key, text)
    assert r.status_code == 201, r.content
    return r.json()


def get_version(client: APIClient, pk: int, number: int) -> Response:
    return client.get(url_of(pk, "versions", number))


def get_org_result(client: APIClient, campaign: Any, org: Any = None) -> Response:
    query = f"?campaignId={pk_of(campaign)}"
    if org is not None:
        query += f"&orgId={pk_of(org)}"
    return client.get(ORG_RESULT_URL + query)


def org_result(client: APIClient, campaign: Any, org: Any = None) -> dict[str, Any]:
    r = get_org_result(client, campaign, org)
    assert r.status_code == 200, r.content
    return r.json()


# ───────────── audit ─────────────


def submission_audit(pk: int | None = None) -> list[AuditLog]:
    """Hisobotlarga tegishli audit yozuvlari (`submission.*`), yozilish tartibida."""
    entries = AuditLog.objects.filter(action__startswith="submission.").order_by("id")
    if pk is not None:
        entries = entries.filter(object_id=str(pk))
    return list(entries)


def audit_actions(pk: int | None = None) -> list[str]:
    return [entry.action for entry in submission_audit(pk)]


def unchanged_by(action: Callable[[], Any]) -> Any:
    """Amalni bajaradi va u bazada (hisobotlar, bog'langan yozuvlar, audit) hech narsani o'zgartirmaganini tekshiradi."""
    before = database_state()
    result = action()
    assert database_state() == before
    return result
