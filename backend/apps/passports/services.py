"""Pasportlarni yig'ish va tahrirlash (docs/passport-spec.md 3–4-bo'limlar)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import VersionConflict
from apps.core.scope import Scope
from apps.organizations import confirmation
from apps.organizations.models import District, Organization, OrgLevel, OrgStatus, Region
from apps.organizations.payloads import iso

from . import auto
from .catalog import BLOCKS, FIELDS, FLAG, FORMULA, INT, SYSTEM
from .models import Passport

REGION, DISTRICT, ORGANIZATION = "region", "district", "organization"
MODELS: dict[str, Any] = {REGION: Region, DISTRICT: District, ORGANIZATION: Organization}
MANUAL, SUM, REGISTRY = "manual", "sum", "registry"
MAX_VALUE = 10**12


@dataclass
class Cell:
    """Bitta maydonning shu darajadagi holati."""

    value: Any = None
    auto: Any = None
    source: str | None = None
    filled: int = 0


@dataclass
class Sheet:
    """Bitta pasport: maydon → holat; `total` — unga kirgan AKMlar soni."""

    total: int
    cells: dict[str, Cell] = field(default_factory=dict)

    def value(self, key: str) -> Any:
        return self.cells[key].value


# ───────────── hisoblash ─────────────


def _with_formulas(sheet: Sheet) -> Sheet:
    for item in FIELDS.values():
        if item.kind != FORMULA or item.compute is None:
            continue
        inputs = [sheet.cells[key] for key in item.inputs]
        values = [cell.value for cell in inputs]
        cell = Cell(source=FORMULA, filled=min(c.filled for c in inputs))
        if None not in values and values[-1]:  # oxirgisi — maxraj
            cell.value = cell.auto = round(item.compute(*values), 2)
        sheet.cells[item.key] = cell
    return sheet


def _organization_sheet(values: auto.Values, manual: Mapping[str, Any]) -> Sheet:
    sheet = Sheet(total=1)
    for key, item in FIELDS.items():
        if item.kind == SYSTEM:
            sheet.cells[key] = Cell(1, 1, REGISTRY, 1)
        elif item.kind != FORMULA:
            found, source = values.get(key, (None, None))
            cell = Cell(found, found, source)
            if key in manual:
                cell.value, cell.source = manual[key], MANUAL
            cell.filled = int(cell.value is not None)
            sheet.cells[key] = cell
    return _with_formulas(sheet)


def _area_sheet(parts: list[Sheet], manual: Mapping[str, Any], population: int | None = None, own: Sheet | None = None) -> Sheet:
    """Hudud: qismlar (tumanlar, AKMlar) yig'indisi. `own` — viloyat AKMi: aholisi yig'indiga qo'shilmaydi (butun viloyat)."""
    everyone = [*parts, own] if own else parts
    sheet = Sheet(total=sum(p.total for p in everyone))
    for key, item in FIELDS.items():
        if item.kind == FORMULA:
            continue
        members = parts if key == "population" else everyone
        known = [p.cells[key] for p in members if p.cells[key].value is not None]
        # AKMdagi ha / yo'q hududda songa aylanadi (True → 1)
        total = round(sum(int(c.value) if isinstance(c.value, bool) else c.value for c in known), 2) if known else None
        cell = Cell(total, total, SUM if known else None, sum(c.filled for c in known))
        if item.kind == SYSTEM:  # AKMlar soni
            cell = Cell(sheet.total, sheet.total, REGISTRY, sheet.total)
        if key == "population" and population is not None:
            cell = Cell(population, population, REGISTRY, sheet.total)
        if key in manual:
            cell.value, cell.source, cell.filled = manual[key], MANUAL, sheet.total
        sheet.cells[key] = cell
    return _with_formulas(sheet)


# ───────────── ma'lumotni o'qish ─────────────


def _active_orgs(**filters: Any) -> list[Organization]:
    """Hudud pasportiga kiradigan AKMlar: faol, Milliy kutubxonasiz; viloyat AKM birinchi."""
    orgs = (
        Organization.objects.filter(status=OrgStatus.ACTIVE, **filters)
        .exclude(level=OrgLevel.NATIONAL)
        .select_related("district", "region")
        .order_by("short_name", "id")
    )
    return sorted(orgs, key=lambda o: o.level != OrgLevel.REGION)


def _manual(kind: str, ids: Iterable[int]) -> dict[int, dict[str, Any]]:
    rows = Passport.objects.filter(**{f"{kind}_id__in": list(ids)}).values_list(f"{kind}_id", "values")
    return {pk: values or {} for pk, values in rows}


@dataclass
class Data:
    orgs: list[Organization]
    organizations: dict[int, Sheet]
    districts: dict[int, Sheet]


def _load(orgs: list[Organization]) -> Data:
    values = auto.organization_values(orgs)
    manual = _manual(ORGANIZATION, values)
    sheets = {o.pk: _organization_sheet(values[o.pk], manual.get(o.pk, {})) for o in orgs}
    groups: dict[int, list[Sheet]] = defaultdict(list)
    for org in orgs:
        if org.level == OrgLevel.DISTRICT and org.district_id:
            groups[org.district_id].append(sheets[org.pk])
    district_manual = _manual(DISTRICT, groups)
    return Data(orgs, sheets, {pk: _area_sheet(parts, district_manual.get(pk, {})) for pk, parts in groups.items()})


def _region_sheet(region: Region, data: Data, manual: Mapping[str, Any]) -> Sheet:
    orgs = [o for o in data.orgs if o.region_id == region.pk]
    parts = [data.districts[pk] for pk in dict.fromkeys(o.district_id for o in orgs if o.level == OrgLevel.DISTRICT) if pk]
    own = [data.organizations[o.pk] for o in orgs if o.level == OrgLevel.REGION]
    return _area_sheet(parts, manual, region.population, own[0] if own else None)


# ───────────── javoblar ─────────────


def _org_row(org: Organization, sheet: Sheet) -> dict[str, Any]:
    return {
        "id": org.pk,
        "name": org.name,
        "shortName": org.short_name,
        "type": org.type,
        "level": org.level,
        "sigla": org.sigla,
        "regionId": org.region_id,
        "districtId": org.district_id,
        "districtName": org.district.name if org.district else None,
        "address": org.address_street or org.address_district,
        "location": {"lat": org.latitude, "lng": org.longitude} if org.latitude is not None and org.longitude is not None else None,
        "mapUrl": org.map_url or None,
        "summary": _summary(sheet),
    }


def _summary(sheet: Sheet) -> dict[str, Any]:
    return {key: sheet.value(key) for key in ("population", "fund", "users", "computers", "area")}


def _blocks(kind: str, sheet: Sheet) -> list[dict[str, Any]]:
    out = []
    for key, title, names in BLOCKS:
        fields = []
        for name in names:
            item, cell = FIELDS[name], sheet.cells[name]
            if item.kind == SYSTEM and kind == ORGANIZATION:
                continue
            fields.append(
                {
                    "key": name,
                    "label": item.label,
                    "kind": item.kind,
                    # hududda «ha / yo'q» maydoni — nechta AKM
                    "unit": "AKM" if item.kind == FLAG and kind != ORGANIZATION else item.unit,
                    "value": cell.value,
                    "auto": cell.auto,
                    "source": cell.source if cell.value is not None else None,
                    "filled": cell.filled,
                    "total": sheet.total,
                    "formula": item.formula or None,
                    "editable": item.editable,
                }
            )
        out.append({"key": key, "title": title, "fields": fields})
    return out


def _region_ref(region: Region) -> dict[str, Any]:
    return {"id": region.pk, "code": region.code, "name": region.name, "shortName": region.short_name}


def _can_read_region(scope: Scope, region_id: int) -> bool:
    """Hudud pasporti: boshqaruvchi va rahbar — hammasi, viloyat AKM — faqat o'z viloyati va uning tumanlari."""
    return scope.unrestricted or Organization.objects.filter(pk=scope.org_id, level=OrgLevel.REGION, region_id=region_id).exists()


def payload(kind: str, pk: int, scope: Scope) -> dict[str, Any]:
    """`GET /api/passports/<kind>s/<pk>`."""
    districts: list[dict[str, Any]] = []
    if kind == ORGANIZATION:
        org = Organization.objects.select_related("region", "district").filter(pk=pk).first()
        if org is None or not scope.can_read_org(pk):
            raise NotFound()
        name, region, district, orgs = org.name, org.region, org.district, [org]
        data = _load(orgs)
        sheet = data.organizations[pk]
    elif kind == DISTRICT:
        district = District.objects.select_related("region").filter(pk=pk).first()
        if district is None or not _can_read_region(scope, district.region_id):
            raise NotFound()
        name, region = district.name, district.region
        data = _load(_active_orgs(district=district))
        sheet = data.districts.get(pk) or _area_sheet([], _manual(DISTRICT, [pk]).get(pk, {}))
    else:
        region, district = Region.objects.filter(pk=pk).first(), None
        if region is None or not _can_read_region(scope, region.pk):
            raise NotFound()
        name = region.name
        data = _load(_active_orgs(region=region))
        sheet = _region_sheet(region, data, _manual(REGION, [pk]).get(pk, {}))
        by_district: dict[District, list[Organization]] = defaultdict(list)
        for org in data.orgs:
            if org.level == OrgLevel.DISTRICT and org.district:
                by_district[org.district].append(org)
        districts = [
            {"id": d.pk, "name": d.name, "orgIds": [o.pk for o in members], "summary": _summary(data.districts[d.pk])}
            for d, members in sorted(by_district.items(), key=lambda item: item[0].name.lower())
        ]
    record = Passport.objects.select_related("updated_by").filter(**{f"{kind}_id": pk}).first()
    return {
        "kind": kind,
        "id": pk,
        "name": name,
        "region": _region_ref(region),
        "district": {"id": district.pk, "name": district.name} if district else None,
        "version": record.version if record else 0,
        "updatedAt": iso(record.updated_at) if record else None,
        "updatedBy": record.updated_by.full_name if record and record.updated_by else None,
        "confirmation": confirmation.payload(pk) if kind == ORGANIZATION else None,
        "blocks": _blocks(kind, sheet),
        "districts": districts,
        "organizations": [_org_row(o, data.organizations[o.pk]) for o in data.orgs],
    }


def regions_payload() -> dict[str, Any]:
    """`GET /api/passports/regions`: viloyat kartalari va qidiruv uchun barcha AKMlar."""
    data = _load(_active_orgs())
    regions = list(Region.objects.order_by("position", "id"))
    manual = _manual(REGION, [r.pk for r in regions])
    out = []
    for region in regions:
        orgs = [o for o in data.orgs if o.region_id == region.pk]
        sheet = _region_sheet(region, data, manual.get(region.pk, {}))
        out.append(
            {
                **_region_ref(region),
                "orgCount": len(orgs),
                "districtCount": len({o.district_id for o in orgs if o.district_id}),
                "locatedCount": sum(1 for o in orgs if o.latitude is not None and o.longitude is not None),
                "summary": _summary(sheet),
            }
        )
    return {"regions": out, "organizations": [_org_row(o, data.organizations[o.pk]) for o in data.orgs]}


# ───────────── tahrir ─────────────


def _clean(kind: str, key: str, value: Any) -> Any:
    """Bitta qiymat: `None` — qo'lda kiritilgani olib tashlanadi; yaroqsiz — ValueError (xabar bilan)."""
    item = FIELDS.get(key)
    if item is None:
        raise ValueError("Bunday maydon yo'q")
    if not item.editable:
        raise ValueError("Bu maydon hisoblanadi — tahrirlanmaydi")
    if value is None:
        return None
    if item.kind == FLAG and kind == ORGANIZATION:
        if not isinstance(value, bool):
            raise ValueError("«Ha» yoki «Yo'q» bo'lishi kerak")
        return value
    if isinstance(value, bool) or not isinstance(value, int | float) or value != value:
        raise ValueError("Son kiriting")
    if value < 0 or value > MAX_VALUE:
        raise ValueError("0 dan kichik yoki juda katta son bo'lishi mumkin emas")
    if item.kind in (INT, FLAG):
        if value != int(value):
            raise ValueError("Butun son kiriting")
        return int(value)
    return auto.number(value)


def ensure_exists(kind: str, pk: int) -> None:
    """Mavjudlik (404) tana tekshiruvidan (400) oldin aniqlanadi."""
    if not MODELS[kind].objects.filter(pk=pk).exists():
        raise NotFound()


@transaction.atomic
@transaction.atomic
def edit(request: Request, scope: Scope, kind: str, pk: int, version: int, values: Mapping[str, Any]) -> None:
    """`PATCH`: faqat yuborilgan kalitlar; versiya mos kelmasa — 409, hech narsa yozilmaydi."""
    cleaned: dict[str, Any] = {}
    errors: dict[str, list[str]] = {}
    for key, value in values.items():
        try:
            cleaned[key] = _clean(kind, key, value)
        except ValueError as e:
            errors[key] = [str(e)]
    if errors:
        raise serializers.ValidationError({"values": errors})

    record = Passport.objects.filter(**{f"{kind}_id": pk}).first()
    if version != (record.version if record else 0):
        raise VersionConflict()
    before = dict(record.values or {}) if record else {}
    after = {k: v for k, v in {**before, **cleaned}.items() if v is not None}
    if kind == ORGANIZATION:
        confirmation.after_edit(request, scope, pk, after != before)
    if after == before:
        return
    if record is None:
        record = Passport(**{f"{kind}_id": pk}, values=after, updated_by=request.user)
        try:
            with transaction.atomic():
                record.save()
        except IntegrityError as e:
            raise VersionConflict() from e
    else:
        record.values, record.updated_by = after, request.user
        record.save_versioned(expected_version=version, update_fields=["values", "updated_by"])
    changed = sorted(k for k in {*before, *after} if before.get(k) != after.get(k))
    audit.record(
        "passport.update",
        request=request,
        object_type=f"passports.{kind}",
        object_id=pk,
        before={k: before.get(k) for k in changed},
        after={k: after.get(k) for k in changed},
    )
