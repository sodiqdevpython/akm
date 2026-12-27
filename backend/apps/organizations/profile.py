"""Tashkilot profili: API ko'rinishi (ichma-ich JSON) ↔ model maydonlari, yassi «yo'l → qiymat» lug'ati orqali.

Yo'l — `profile.director.phone` kabi (prototipdagi `orgsApi.updateProfile` yo'llari bilan bir xil). Yassi ko'rinish
uch joyda ishlatiladi: farqni topish (nima o'zgardi), moderatsiya so'rovi (`changes`), audit (`before` / `after`).

Qiymatlar doim «kanonik» (API javobidagi) ko'rinishda: ixtiyoriy matn bo'sh bo'lsa `null`, sana — ISO matn,
ro'yxat elementlari — qat'iy kalitli lug'atlar. Shuning uchun ikki qiymatni oddiy `==` bilan solishtirish mumkin.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime
from typing import Any

from django.db import models

from .models import MobilePoint, Organization, OrganizationPhoto

SOCIAL_KEYS = ("website", "facebook", "instagram", "telegramChannel", "telegramGroup", "youtube", "x", "whatsapp")

TEXT = "text"  # majburiy matn: bo'sh bo'lsa ""
OPTIONAL = "optional"  # ixtiyoriy matn: bo'sh bo'lsa null
VALUE = "value"  # son / mantiqiy / null
DATE = "date"  # sana ↔ ISO matn
LIST = "list"  # JSON ro'yxat (kanonik ko'rinishda saqlanadi)

#: yo'l → (model maydoni, tur). Tartib — API javobidagi tartib.
FIELDS: dict[str, tuple[str, str]] = {
    "name": ("name", TEXT),
    "shortName": ("short_name", TEXT),
    "type": ("type", TEXT),
    "profile.fullName": ("full_name", TEXT),
    "profile.stir": ("stir", OPTIONAL),
    "profile.foundedYear": ("founded_year", VALUE),
    "profile.director.fullName": ("director_name", TEXT),
    "profile.director.position": ("director_position", TEXT),
    "profile.director.photoUrl": ("director_photo_url", OPTIONAL),
    "profile.director.phone": ("director_phone", OPTIONAL),
    "profile.director.email": ("director_email", OPTIONAL),
    "profile.director.appointedAt": ("director_appointed_at", DATE),
    "profile.directorHistory": ("director_history", LIST),
    "profile.address.region": ("address_region", TEXT),
    "profile.address.district": ("address_district", TEXT),
    "profile.address.street": ("address_street", TEXT),
    "profile.address.landmark": ("address_landmark", OPTIONAL),
    "profile.contacts.phones": ("phones", LIST),
    "profile.contacts.email": ("email", OPTIONAL),
    "profile.contacts.website": ("website", OPTIONAL),
    "profile.workingHours": ("working_hours", LIST),
    "profile.building.areaM2": ("area_m2", VALUE),
    "profile.building.readingRooms": ("reading_rooms", VALUE),
    "profile.building.seats": ("seats", VALUE),
    "profile.building.computers": ("computers", VALUE),
    "profile.building.wifi": ("wifi", VALUE),
    "profile.population": ("population", VALUE),
}

LOCATION = "profile.location"
PHOTOS = "profile.photos"
MOBILE_POINTS = "profile.mobilePoints"
SOCIAL_PREFIX = "profile.social."
SOCIAL_PATHS = tuple(SOCIAL_PREFIX + key for key in SOCIAL_KEYS)

#: reestr maydonlari — faqat boshqaruvchi o'zgartiradi (AKM faqat `profile.*`)
REGISTRY_PATHS = ("name", "shortName", "type")

#: barcha yo'llar API javobidagi tartibda
ORDER: tuple[str, ...] = (
    *REGISTRY_PATHS,
    "profile.fullName",
    "profile.stir",
    "profile.foundedYear",
    "profile.director.fullName",
    "profile.director.position",
    "profile.director.photoUrl",
    "profile.director.phone",
    "profile.director.email",
    "profile.director.appointedAt",
    "profile.directorHistory",
    "profile.address.region",
    "profile.address.district",
    "profile.address.street",
    "profile.address.landmark",
    LOCATION,
    "profile.contacts.phones",
    "profile.contacts.email",
    "profile.contacts.website",
    "profile.workingHours",
    PHOTOS,
    "profile.building.areaM2",
    "profile.building.readingRooms",
    "profile.building.seats",
    "profile.building.computers",
    "profile.building.wifi",
    *SOCIAL_PATHS,
    MOBILE_POINTS,
    "profile.population",
)
_RANK = {path: i for i, path in enumerate(ORDER)}
assert set(FIELDS) | {LOCATION, PHOTOS, MOBILE_POINTS, *SOCIAL_PATHS} == set(ORDER)

#: qamrovdan tashqaridagi tashkilot uchun ko'rinadigan profil maydonlari (qolgani bo'shatiladi)
PUBLIC_PATHS = frozenset({"profile.fullName", "profile.address.region", "profile.address.district"})


def rank(path: str) -> int:
    return _RANK.get(path, len(_RANK))


# ───────────── model → yassi ko'rinish ─────────────


def _photo(p: OrganizationPhoto) -> dict[str, Any]:
    return {"id": p.pk, "url": p.url, "caption": p.caption, "kind": p.kind, "isMain": p.is_main}


def _point(p: MobilePoint) -> dict[str, Any]:
    return {"id": p.pk, "name": p.name, "address": p.address, "kind": p.kind}


def _active(org: Organization, relation: str, cache: str) -> list[Any]:
    """Olib tashlanmagan elementlar. Ro'yxat so'rovida oldindan yuklangan bo'ladi (`with_profile()`)."""
    cached = getattr(org, cache, None)
    if cached is not None:
        return list(cached)
    return list(getattr(org, relation).filter(removed_at__isnull=True).order_by("position", "id"))


def _from_model(kind: str, value: Any) -> Any:
    if kind == TEXT:
        return value or ""
    if kind == OPTIONAL:
        return value or None
    if kind == DATE:
        return value.isoformat() if value else None
    if kind == LIST:
        return list(value or [])
    return value


def flatten(org: Organization) -> dict[str, Any]:
    """Tashkilotning barcha o'zgartiriladigan maydonlari: yo'l → kanonik qiymat (`ORDER` tartibida)."""
    flat: dict[str, Any] = {path: _from_model(kind, getattr(org, attr)) for path, (attr, kind) in FIELDS.items()}
    has_location = org.latitude is not None and org.longitude is not None
    flat[LOCATION] = {"lat": org.latitude, "lng": org.longitude} if has_location else None
    social = org.social or {}
    for key in SOCIAL_KEYS:
        flat[SOCIAL_PREFIX + key] = social.get(key) or None
    flat[PHOTOS] = [_photo(p) for p in _active(org, "photos", "active_photos")]
    flat[MOBILE_POINTS] = [_point(p) for p in _active(org, "mobile_points", "active_mobile_points")]
    return {path: flat[path] for path in ORDER}


def _empty(path: str) -> Any:
    if path in FIELDS:
        kind = FIELDS[path][1]
        return "" if kind == TEXT else [] if kind == LIST else None
    return [] if path in (PHOTOS, MOBILE_POINTS) else None


def redact(flat: Mapping[str, Any]) -> dict[str, Any]:
    """Qamrovdan tashqaridagi tashkilot: faqat to'liq nomi va hududi; direktor, telefon, manzil va h.k. — bo'sh."""
    return {path: (value if path in PUBLIC_PATHS or path in REGISTRY_PATHS else _empty(path)) for path, value in flat.items()}


def nest(flat: Mapping[str, Any]) -> dict[str, Any]:
    """Yassi ko'rinishdan API javobidagi `profile` obyekti."""
    profile: dict[str, Any] = {}
    for path, value in flat.items():
        if not path.startswith("profile."):
            continue
        node = profile
        *parents, leaf = path.split(".")[1:]
        for key in parents:
            node = node.setdefault(key, {})
        node[leaf] = value
    return profile


# ───────────── so'rov → yassi ko'rinish ─────────────


def _iso(value: Any) -> Any:
    return value.isoformat() if isinstance(value, (date, datetime)) else value


_CANONICAL_LISTS: dict[str, Callable[[Mapping[str, Any]], dict[str, Any]]] = {
    "profile.workingHours": lambda x: {"day": x["day"], "open": x["open"], "close": x["close"]},
    "profile.directorHistory": lambda x: {"fullName": x["fullName"], "from": _iso(x["from"]), "to": _iso(x["to"])},
    PHOTOS: lambda x: {
        "id": x.get("id"),
        "url": x["url"],
        "caption": x.get("caption") or "",
        "kind": x["kind"],
        "isMain": bool(x.get("isMain")),
    },
    MOBILE_POINTS: lambda x: {"id": x.get("id"), "name": x["name"], "address": x.get("address") or "", "kind": x["kind"]},
}


def _canonical(path: str, value: Any) -> Any:
    if path in _CANONICAL_LISTS:
        return [_CANONICAL_LISTS[path](item) for item in value or []]
    if path == LOCATION:
        return {"lat": float(value["lat"]), "lng": float(value["lng"])} if value else None
    if path in SOCIAL_PATHS:
        return value or None
    kind = FIELDS[path][1]
    if kind == TEXT:
        return value or ""
    if kind == OPTIONAL:
        return value or None
    if kind == DATE:
        return _iso(value) if value else None
    if kind == LIST:
        return list(value or [])
    return value


def flatten_input(data: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    """Tekshirilgan (serializerdan o'tgan) qisman so'rov → yo'l → kanonik qiymat. Faqat so'rovda bor yo'llar."""
    out: dict[str, Any] = {}
    for key, value in data.items():
        path = prefix + key
        if path in _RANK:
            out[path] = _canonical(path, value)
        elif isinstance(value, Mapping):
            out.update(flatten_input(value, path + "."))
        else:
            raise KeyError(path)
    return out


def unflatten(flat: Mapping[str, Any]) -> dict[str, Any]:
    """`flatten_input` ning teskarisi: yo'llardan ichma-ich so'rov tanasi (moderatsiya so'rovini qayta tekshirish uchun)."""
    body: dict[str, Any] = {}
    for path, value in flat.items():
        node = body
        *parents, leaf = path.split(".")
        for key in parents:
            node = node.setdefault(key, {})
        node[leaf] = value
    return body


def diff(current: Mapping[str, Any], wanted: Mapping[str, Any]) -> dict[str, tuple[Any, Any]]:
    """Haqiqatan o'zgaradigan yo'llar: yo'l → (hozirgi, yangi), `ORDER` tartibida."""
    changed = {path: (current[path], value) for path, value in wanted.items() if current[path] != value}
    return dict(sorted(changed.items(), key=lambda item: rank(item[0])))


# ───────────── yassi ko'rinish → model ─────────────


def _to_model(kind: str, value: Any) -> Any:
    if kind in (TEXT, OPTIONAL):
        return value or ""
    if kind == DATE:
        return date.fromisoformat(value) if value else None
    if kind == LIST:
        return list(value or [])
    return value


def apply(org: Organization, values: Mapping[str, Any]) -> set[str]:
    """Qiymatlarni model maydonlariga yozadi (saqlamaydi). Qaytaradi: o'zgargan model maydonlari nomlari.

    Ro'yxatlar (`profile.photos`, `profile.mobilePoints`) alohida jadvallarda — ularni `sync_items` yozadi."""
    touched: set[str] = set()
    for path, value in values.items():
        if path in FIELDS:
            attr, kind = FIELDS[path]
            setattr(org, attr, _to_model(kind, value))
            touched.add(attr)
        elif path == LOCATION:
            org.latitude, org.longitude = (value["lat"], value["lng"]) if value else (None, None)
            org.map_url = ""  # havola eski joyga olib boradi
            touched.update({"latitude", "longitude", "map_url"})
        elif path in SOCIAL_PATHS:
            social = dict(org.social or {})
            key = path[len(SOCIAL_PREFIX) :]
            if value:
                social[key] = value
            else:
                social.pop(key, None)
            org.social = social
            touched.add("social")
        elif path not in (PHOTOS, MOBILE_POINTS):
            raise KeyError(path)
    return touched


def _sync(
    model: type[models.Model],
    org: Organization,
    items: list[dict[str, Any]],
    to_fields: Callable[[dict[str, Any]], dict[str, Any]],
    now: datetime,
) -> None:
    existing = {obj.pk: obj for obj in model._default_manager.filter(organization=org, removed_at__isnull=True)}
    kept: set[Any] = set()
    for position, item in enumerate(items):
        values = {**to_fields(item), "position": position}
        obj = existing.get(item.get("id"))
        if obj is None or obj.pk in kept:
            # yangi element (yoki eskirgan so'rovdagi allaqachon olib tashlangan id) — yangidan yaratiladi
            model._default_manager.create(organization=org, **values)
            continue
        kept.add(obj.pk)
        changed = [name for name, value in values.items() if getattr(obj, name) != value]
        if changed:
            for name in changed:
                setattr(obj, name, values[name])
            obj.save(update_fields=changed)
    for pk, obj in existing.items():
        if pk not in kept:
            obj.removed_at = now  # jismonan o'chirilmaydi
            obj.save(update_fields=["removed_at"])


def sync_items(org: Organization, values: Mapping[str, Any], now: datetime) -> None:
    """`profile.photos` va `profile.mobilePoints` ni bazadagi ro'yxat bilan moslaydi: id bo'yicha yangilaydi,
    yangilarini qo'shadi, ro'yxatda qolmaganlarini «olib tashlangan» deb belgilaydi."""
    if PHOTOS in values:
        _sync(
            OrganizationPhoto,
            org,
            values[PHOTOS],
            lambda x: {"url": x["url"], "caption": x["caption"], "kind": x["kind"], "is_main": x["isMain"]},
            now,
        )
        org.__dict__.pop("active_photos", None)
    if MOBILE_POINTS in values:
        _sync(MobilePoint, org, values[MOBILE_POINTS], lambda x: {"name": x["name"], "address": x["address"], "kind": x["kind"]}, now)
        org.__dict__.pop("active_mobile_points", None)
