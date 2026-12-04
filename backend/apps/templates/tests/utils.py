"""Shakllar (templates) testlari uchun umumiy yordamchilar: namunaviy shakl tanasi, API chaqiruvlari, audit.

Spetsifikatsiya: docs/templates-spec.md. Bu yerda kutilgan natijalar YO'Q (kalit ro'yxatlaridan tashqari) — faqat kirish
ma'lumotini qurish va qisqa chaqiruvlar. Kutilgan natijalar testlarning o'zida, spetsifikatsiyadan olinadi.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from django.utils import timezone
from rest_framework.response import Response
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.templates.models import Template

URL = "/api/templates"
TEMPLATE_TYPE = "report_templates.template"
MANAGER_LOGIN = "boshqaruvchi"
MISSING_ID = 999_999_999

#: to'liq shakl obyekti (spetsifikatsiya 2-bo'lim jadvali, «JSON» ustuni)
TEMPLATE_KEYS = frozenset(
    {
        "id",
        "familyId",
        "code",
        "title",
        "description",
        "kind",
        "periodicity",
        "version",
        "status",
        "unit",
        "appliesTo",
        "columns",
        "rows",
        "rules",
        "disabledCells",
        "scoring",
        "autoRuleOverrides",
        "sections",
        "note",
        "publishedAt",
        "archivedAt",
        "createdAt",
        "updatedAt",
        "revision",
    }
)

#: ro'yxatdagi qisqa element (4.1, `full=false`)
SUMMARY_KEYS = frozenset(
    {
        "id",
        "familyId",
        "code",
        "title",
        "description",
        "kind",
        "periodicity",
        "version",
        "status",
        "unit",
        "appliesTo",
        "scoring",
        "publishedAt",
        "archivedAt",
        "createdAt",
        "updatedAt",
        "revision",
        "rowCount",
        "columnCount",
        "ruleCount",
    }
)

#: shaklning mazmuni (JSON nomlari) — versiya e'lon qilingach o'zgarmaydigan qism (19-invariant)
CONTENT_KEYS = (
    "code",
    "title",
    "description",
    "kind",
    "periodicity",
    "unit",
    "appliesTo",
    "columns",
    "rows",
    "rules",
    "disabledCells",
    "scoring",
    "autoRuleOverrides",
    "sections",
    "note",
)

# ───────────── namunaviy shakl ─────────────
# 3 ta barg ustun (a, g.x, g.y), 4 ta qator tuguni (1 → 1.1, 1.2; 2), 1 ta qo'lda yozilgan qoida.
# Dvigatel bu shaklda hech qanday muammo topmaydi (`engine.template_precheck` → []).

ROW_COUNT = 4
COLUMN_COUNT = 3
RULE_COUNT = 1


def sample_columns() -> list[dict[str, Any]]:
    return [
        {"key": "a", "label": "A"},
        {"key": "g", "label": "Guruh", "children": [{"key": "x", "label": "X"}, {"key": "y", "label": "Y"}]},
    ]


def sample_rows() -> list[dict[str, Any]]:
    return [
        {
            "code": "1",
            "label": "Jami",
            "childrenRelation": "sum",
            "children": [{"code": "1.1", "label": "Birinchi"}, {"code": "1.2", "label": "Ikkinchi"}],
        },
        {"code": "2", "label": "Boshqa"},
    ]


def manual_rule(code: str = "T1", n: int = 1, **over: Any) -> dict[str, Any]:
    """To'g'ri (precheck'dan o'tadigan) qo'lda yozilgan qoida: 1.1-qator ≤ 2-qator."""
    rule: dict[str, Any] = {
        "id": f"{code}-R{n:02d}",
        "type": "row_compare",
        "left": "1.1",
        "op": "<=",
        "right": "2",
        "columns": "*",
        "severity": "warning",
        "message": "1.1-qator 2-qatordan oshmasligi kerak",
    }
    rule.update(over)
    return rule


def broken_rule(code: str = "T1", n: int = 99, missing_row: str = "404") -> dict[str, Any]:
    """Mavjud bo'lmagan qatorga havola qiladigan qoida (precheck xatosi)."""
    return {
        "id": f"{code}-R{n:02d}",
        "type": "row_equals",
        "left": "1",
        "right": missing_row,
        "columns": "*",
        "severity": "error",
        "message": "Qatorlar teng bo'lishi kerak",
    }


def template_body(code: str = "T1", **over: Any) -> dict[str, Any]:
    """`POST /api/templates` tanasi: kichik, lekin e'lon qilsa bo'ladigan shakl."""
    body: dict[str, Any] = {
        "code": code,
        "title": f"Sinov shakli {code}",
        "columns": sample_columns(),
        "rows": sample_rows(),
        "rules": [manual_rule(code)],
        "appliesTo": ["region"],
    }
    body.update(over)
    return body


# ───────────── API chaqiruvlari ─────────────


def url_of(pk: int, action: str | None = None) -> str:
    return f"{URL}/{pk}/{action}" if action else f"{URL}/{pk}"


def create_draft(client: APIClient, code: str = "T1", **over: Any) -> dict[str, Any]:
    r = client.post(URL, template_body(code, **over), format="json")
    assert r.status_code == 201, r.content
    return r.json()


def publish(client: APIClient, pk: int, **body: Any) -> dict[str, Any]:
    r = client.post(url_of(pk, "publish"), body, format="json")
    assert r.status_code == 200, r.content
    return r.json()


def create_published(client: APIClient, code: str = "T1", **over: Any) -> dict[str, Any]:
    return publish(client, create_draft(client, code, **over)["id"])


def new_version(client: APIClient, pk: int) -> dict[str, Any]:
    """Yangi qoralama versiya (yangi yozuv yaratilishi kutiladi — 201)."""
    r = client.post(url_of(pk, "new-version"))
    assert r.status_code == 201, r.content
    return r.json()


def archive(client: APIClient, pk: int) -> dict[str, Any]:
    r = client.post(url_of(pk, "archive"))
    assert r.status_code == 200, r.content
    return r.json()


def fetch(client: APIClient, pk: int) -> dict[str, Any]:
    r = client.get(url_of(pk))
    assert r.status_code == 200, r.content
    return r.json()


def patch(client: APIClient, pk: int, body: dict[str, Any]) -> Response:
    return client.patch(url_of(pk), body, format="json")


def save(client: APIClient, template: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """Qoralamani saqlaydi (`revision` — berilgan obyektdagi qiymat) va `{"template", "precheck"}` ni qaytaradi."""
    r = patch(client, template["id"], {"revision": template["revision"], **fields})
    assert r.status_code == 200, r.content
    return r.json()


def listing(client: APIClient, query: str = "") -> list[dict[str, Any]]:
    r = client.get(URL + query)
    assert r.status_code == 200, r.content
    return r.json()["results"]


def precheck(client: APIClient, pk: int) -> dict[str, Any]:
    r = client.get(url_of(pk, "precheck"))
    assert r.status_code == 200, r.content
    return r.json()


def assert_error(r: Response, status: int, code: str) -> dict[str, Any]:
    """Xato javobi: holat kodi, `code` va bo'sh bo'lmagan `detail`."""
    assert r.status_code == status, r.content
    body = r.json()
    assert body["code"] == code, body
    assert body["detail"]
    return body


def text_of(value: Any) -> str:
    """Xato tuzilmasi (ro'yxat / lug'at) ichidagi matnni qidirish uchun bitta satrga keltiradi."""
    return json.dumps(value, ensure_ascii=False)


def content_of(template: dict[str, Any]) -> dict[str, Any]:
    return {key: template[key] for key in CONTENT_KEYS}


# ───────────── baza (API'siz) ─────────────


def make_template(code: str = "T1", *, status: str = "draft", number: int = 1, family: uuid.UUID | None = None, **over: Any) -> Template:
    """Shaklni to'g'ridan-to'g'ri bazaga yozadi — API orqali hosil qilib bo'lmaydigan holatlarni tayyorlash uchun."""
    now = timezone.now()
    fields: dict[str, Any] = {
        "family": family or uuid.uuid4(),
        "code": code,
        "title": f"Sinov shakli {code}",
        "number": number,
        "status": status,
        "columns": sample_columns(),
        "rows": sample_rows(),
        "rules": [manual_rule(code)],
        "applies_to": ["region"],
        "published_at": None if status == "draft" else now,
        "archived_at": now if status == "archived" else None,
    }
    fields.update(over)
    return Template.objects.create(**fields)


def snapshot(pk: int) -> dict[str, Any]:
    """Bazadagi yozuvning barcha maydonlari (o'zgarmaganini solishtirish uchun)."""
    return Template.objects.filter(pk=pk).values().get()


# ───────────── audit ─────────────


def template_audit() -> list[AuditLog]:
    """Shakllarga tegishli barcha audit yozuvlari, yozilish tartibida."""
    return list(AuditLog.objects.filter(action__startswith="template.").order_by("id"))


def audit_actions(pk: int | None = None) -> list[str]:
    entries = template_audit()
    if pk is not None:
        entries = [e for e in entries if e.object_id == str(pk)]
    return [e.action for e in entries]
