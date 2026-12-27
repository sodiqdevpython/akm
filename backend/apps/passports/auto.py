"""AKM pasportining avtomatik qiymatlari: qabul qilingan hisobotlar, bino ma'lumotlari, «Xodimlar» moduli, profil.

Natija: `{tashkilot id: {maydon kaliti: (qiymat, manba)}}` — topilmagan maydon lug'atda bo'lmaydi (docs/passport-spec.md 2–3).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db.models import Count, Q, Sum

from apps.organizations.building import MANUAL_SOURCE
from apps.organizations.models import BuildingQuestionnaire, Organization, OrganizationFormData
from apps.staff.models import Education, Employee, StaffUnits
from apps.staff.payloads import course_recent
from apps.staff.services import today
from apps.submissions.models import ACCEPTED, Submission

Values = dict[str, tuple[Any, str]]
REPORT, BUILDING, STAFF, PROFILE = "report", "building", "staff", "profile"
FORMS = ("BINO", "MTB", "FOND", "KADR", "FOYD", "XIZMAT")
XIZMAT_COLUMNS = ("anana", "kochma", "masofa")


def number(value: Any) -> int | float | None:
    """Hisobot katagidagi son (bo'sh yoki son bo'lmasa — `None`)."""
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed != parsed or parsed in (float("inf"), float("-inf")):
        return None
    return int(parsed) if parsed.is_integer() else round(parsed, 2)


def cells(values: dict[str, Any], *paths: str) -> int | float | None:
    """`"qator/ustun"` kataklari yig'indisi; hammasi bo'sh bo'lsa — `None`."""
    found = []
    for path in paths:
        row, column = path.split("/")
        value = number((values.get(row) or {}).get(column))
        if value is not None:
            found.append(value)
    return round(sum(found), 2) if found else None


def first(*values: Any) -> Any:
    return next((v for v in values if v is not None), None)


# ───────────── bino savolnomasi (hujjat) ─────────────

NEGATIVE = re.compile(r"^(?:yo.?[qk]|yuq|yuk|mavjud\s+emas|bor\s+emas|ulanmagan)\b", re.IGNORECASE)
POSITIVE = re.compile(r"^(?:[hx]a|mavjud|bor)\b|\bbor\b", re.IGNORECASE)


def yes_no(text: str) -> bool | None:
    """«ha», «Xa», «yo'q», «Mavjud emas» … Tushunarsiz javob («0», bo'sh) — `None` (taxmin qilinmaydi)."""
    text = text.strip()
    if NEGATIVE.search(text):
        return False
    return True if POSITIVE.search(text) else None


def technical_state(text: str) -> tuple[bool, bool] | None:
    """«Binoning texnik holati» → (kapital ta'mir talab, avariya holatida)."""
    text = text.strip().lower()
    if not re.search(r"[a-z]", text) or NEGATIVE.search(text):
        return None
    return bool(re.search(r"kapital|mukammal", text)), "avari" in text


def document_facts(questionnaires: Iterable[list[dict[str, Any]]]) -> dict[str, Any]:
    """Savolnoma mazmunidan: binolar soni, texnik holat, nogironlar uchun sharoit, internet."""
    buildings = 0
    states: list[tuple[bool, bool]] = []
    accessible: list[bool] = []
    internet: list[bool] = []
    for sections in questionnaires:
        for section in sections:
            title = str(section.get("title") or "").strip().lower()
            if title.startswith("bino ma") and "mavjud emas" not in title:
                buildings += 1
            for label, value in section.get("rows") or []:
                name = str(label).strip().lower().rstrip(":")
                text = str(value).strip()
                if name == "binoning texnik holati":
                    if (state := technical_state(text)) is not None:
                        states.append(state)
                elif name.startswith("nogironligi") and name.endswith("mavjudligi"):
                    if (answer := yes_no(text)) is not None:
                        accessible.append(answer)
                elif name == "internet turi" and re.search(r"[a-z]", text.lower()):
                    internet.append(not NEGATIVE.search(text))
    facts: dict[str, Any] = {}
    if buildings:
        facts["buildings"] = buildings
    if states:
        facts["overhaul"], facts["emergency"] = any(s[0] for s in states), any(s[1] for s in states)
    if accessible:
        facts["accessible"] = any(accessible)
    if internet:
        facts["internet"] = any(internet)
    return facts


# ───────────── manbalar ─────────────


def _reports(org_ids: list[int]) -> dict[int, dict[str, dict[str, Any]]]:
    """Har AKM va shakl bo'yicha eng oxirgi davrdagi qabul qilingan hisobot qiymatlari."""
    rows = (
        Submission.objects.filter(status=ACCEPTED, organization_id__in=org_ids, template__code__in=FORMS)
        .order_by("organization_id", "template__code", "-campaign__deadline", "-id")
        .distinct("organization_id", "template__code")
        .values_list("organization_id", "template__code", "values")
    )
    out: dict[int, dict[str, dict[str, Any]]] = defaultdict(dict)
    for org_id, code, values in rows:
        out[org_id][code] = values or {}
    return out


def _staff(org_ids: list[int]) -> dict[int, dict[str, Any]]:
    """«Xodimlar» moduli: faqat xodimi yoki shtat birligi kiritilgan tashkilotlar."""
    now = today()
    units = dict(StaffUnits.objects.filter(organization_id__in=org_ids).values_list("organization_id", "approved"))
    active = Employee.objects.filter(organization_id__in=org_ids, hired_at__lte=now).filter(
        Q(dismissed_at__isnull=True) | Q(dismissed_at__gt=now)
    )
    library = Q(education__in=(Education.HIGHER_SPECIALIST, Education.SECONDARY_SPECIALIST))
    counts = {
        r["organization_id"]: r
        for r in active.order_by().values("organization_id").annotate(n=Count("id"), rate=Sum("rate"), educated=Count("id", filter=library))
    }
    trained: dict[int, int] = defaultdict(int)
    for employee in active.filter(last_course_at__isnull=False):
        trained[employee.organization_id] += bool(course_recent(employee, now))
    out: dict[int, dict[str, Any]] = {}
    for org_id in {*units, *counts}:
        row, approved = counts.get(org_id), units.get(org_id)
        values: dict[str, Any] = {}
        if approved is not None:
            values["staffUnits"] = number(approved)
            values["vacancies"] = number(max(approved - ((row or {}).get("rate") or Decimal(0)), Decimal(0)))
        if row:
            values.update(staffActual=row["n"], libraryEducated=row["educated"], trained=trained[org_id])
        out[org_id] = values
    return out


def _report_values(forms: dict[str, dict[str, Any]]) -> dict[str, Any]:
    mtb, fond, kadr, foyd, xizmat = (forms.get(code, {}) for code in FORMS[1:])
    net = (mtb.get("2") or {}).get("internet")
    return {
        "computers": cells(mtb, "1/jami"),
        "internet": net != "Internet yo'q" if net else None,
        "fund": cells(fond, "1/nusxada"),
        "newItems": cells(fond, "2.1/soni", "2.2/soni", "2.3/soni"),
        "purchased": cells(fond, "2.2/soni"),
        "fundBudget": cells(fond, "3.1/mablag", "3.2/mablag", "3.3/mablag"),
        "staffUnits": cells(kadr, "1/soni"),
        "staffActual": cells(kadr, "2/soni"),
        "vacancies": cells(kadr, "3/soni"),
        "libraryEducated": cells(kadr, "5.1/soni", "5.3/soni"),
        "trained": cells(kadr, "7.1/soni"),
        "users": first(
            cells(foyd, "3.1/soni", "3.2/soni"),
            cells(foyd, *(f"1.{i}/soni" for i in range(1, 6))),
            cells(foyd, "4.1/jami", "4.2/jami"),
        ),
        "visits": cells(xizmat, *(f"1/{c}" for c in XIZMAT_COLUMNS)),
        "issued": cells(xizmat, *(f"2.{i}/{c}" for i in range(1, 5) for c in XIZMAT_COLUMNS)),
    }


def _bino_values(bino: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    state = str((bino.get("10.6") or {}).get("texnik") or "")
    access = str((bino.get("10.7") or {}).get("nogiron") or "")
    suited = str((bino.get("5") or {}).get("moslashgan") or "")
    buildings = first(cells(bino, "2/son"), facts.get("buildings"))
    return {
        "population": cells(bino, "1/son"),
        "buildings": buildings,
        "mainBuildings": min(buildings, 1) if buildings is not None else None,
        "extraBuildings": max(buildings - 1, 0) if buildings is not None else None,
        "overhaul": state.startswith("Mukammal ta'mir") if state else facts.get("overhaul"),
        "emergency": state.startswith("Bino avariya") if state else facts.get("emergency"),
        "adapted": suited == "Moslashgan" if suited else None,
        "accessible": access != "Hech qanday sharoit yo'q" if access else facts.get("accessible"),
        "area": cells(bino, "7.1/maydon"),
        "seats": cells(bino, "9/son"),
        "internet": facts.get("internet"),
    }


def _profile_values(org: Organization) -> dict[str, Any]:
    return {"population": org.population, "area": org.area_m2, "seats": org.seats, "computers": org.computers}


def organization_values(orgs: Iterable[Organization]) -> dict[int, Values]:
    orgs = list(orgs)
    ids = [o.pk for o in orgs]
    reports, staff = _reports(ids), _staff(ids)
    bino = {r.organization_id: r.values or {} for r in OrganizationFormData.objects.filter(organization_id__in=ids, form_code="BINO")}
    documents: dict[int, list[list[dict[str, Any]]]] = defaultdict(list)
    for org_id, sections in (
        BuildingQuestionnaire.objects.filter(organization_id__in=ids)
        .exclude(source=MANUAL_SOURCE)
        .values_list("organization_id", "sections")
    ):
        documents[org_id].append(sections or [])
    out: dict[int, Values] = {}
    for org in orgs:
        forms = reports.get(org.pk, {})
        #: ustunlik tartibida: birinchi topilgan qiymat olinadi
        layers = (
            (STAFF, staff.get(org.pk, {})),
            (REPORT, _report_values(forms)),
            (BUILDING, _bino_values(bino.get(org.pk) or forms.get("BINO", {}), document_facts(documents.get(org.pk, [])))),
            (PROFILE, _profile_values(org)),
        )
        values: Values = {}
        for source, layer in layers:
            for key, value in layer.items():
                if value is not None and key not in values:
                    values[key] = (value, source)
        out[org.pk] = values
    return out
