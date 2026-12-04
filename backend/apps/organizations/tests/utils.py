"""Tashkilotlar testlari uchun umumiy yordamchilar: namunaviy daraxt, rol bo'yicha mijozlar, «maxfiy» profil.

Daraxt (reja 2-bo'lim: tuman AKM / viloyat AKM × o'ziniki / tumanniki / boshqa viloyatniki):

    Milliy kutubxona (Toshkent shahri)
    ├── Namangan viloyati AKM ── Kosonsoy tuman AKM, Chust tuman AKM
    └── Buxoro viloyati AKM ──── Kogon shahar AKM, Olot tuman AKM
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from rest_framework.test import APIClient

from apps.core.tests.utils import create_user, do_login
from apps.organizations.models import Organization, Region

NATIONAL, REGION, DISTRICT = "national", "region", "district"
T_NATIONAL, T_REGION, T_DISTRICT, T_CITY = "Milliy kutubxona", "Viloyat AKM", "Tuman AKM", "Shahar AKM"

ORG_TYPE = "organizations.organization"
REQUEST_TYPE = "organizations.profilechangerequest"


@dataclass
class Tree:
    ts: Region
    nm: Region
    bu: Region
    national: Organization
    namangan: Organization
    kosonsoy: Organization
    chust: Organization
    buxoro: Organization
    kogon: Organization
    olot: Organization

    def all(self) -> list[Organization]:
        return [self.national, self.namangan, self.kosonsoy, self.chust, self.buxoro, self.kogon, self.olot]


def make_org(
    name: str, short_name: str, type: str, level: str, region: Region, parent: Organization | None = None, **extra: Any
) -> Organization:
    return Organization.objects.create(name=name, short_name=short_name, type=type, level=level, region=region, parent=parent, **extra)


def make_tree() -> Tree:
    ts = Region.objects.create(code="ts", name="Toshkent shahri", short_name="Toshkent sh.", population=3_100_000)
    nm = Region.objects.create(code="nm", name="Namangan viloyati", short_name="Namangan", population=3_000_000)
    bu = Region.objects.create(code="bu", name="Buxoro viloyati", short_name="Buxoro", population=2_030_000)
    national = make_org("O'zbekiston Milliy kutubxonasi", "Milliy kutubxona", T_NATIONAL, NATIONAL, ts)
    namangan = make_org("Nodirabegim nomidagi Namangan viloyati AKM", "Nodirabegim AKM", T_REGION, REGION, nm, national)
    kosonsoy = make_org("Kosonsoy tuman axborot-kutubxona markazi", "Kosonsoy TAKM", T_DISTRICT, DISTRICT, nm, namangan)
    chust = make_org("Chust tuman axborot-kutubxona markazi", "Chust TAKM", T_DISTRICT, DISTRICT, nm, namangan)
    buxoro = make_org("Buxoro viloyati axborot-kutubxona markazi", "Buxoro AKM", T_REGION, REGION, bu, national)
    kogon = make_org("Kogon shahar axborot-kutubxona markazi", "Kogon SHAKM", T_CITY, DISTRICT, bu, buxoro)
    olot = make_org("Olot tuman axborot-kutubxona markazi", "Olot TAKM", T_DISTRICT, DISTRICT, bu, buxoro)
    return Tree(ts, nm, bu, national, namangan, kosonsoy, chust, buxoro, kogon, olot)


def client_as(
    login: str, roles: tuple[str, ...] | list[str] = ("akm",), org: Organization | None = None, role: str | None = None
) -> APIClient:
    """Foydalanuvchi yaratadi (AKM uchun — tashkilotga bog'lab) va uning nomidan kirgan mijozni qaytaradi."""
    create_user(login, roles, organization=org)
    client = APIClient()
    r = do_login(client, login)
    assert r.status_code == 200, r.content
    if role is not None:
        r = client.post("/api/auth/role", {"role": role}, format="json")
        assert r.status_code == 200, r.content
    return client


def version_of(org: Organization) -> int:
    return Organization.objects.get(pk=org.pk).version


def patch_org(client: APIClient, org: Organization, body: dict[str, Any], version: int | None = None):
    """`PATCH /api/organizations/<id>` — `version` berilmasa bazadagi joriy versiya yuboriladi."""
    payload = {"version": version_of(org) if version is None else version, **body}
    return client.patch(f"/api/organizations/{org.pk}", payload, format="json")


def card(client: APIClient, org: Organization) -> dict[str, Any]:
    r = client.get(f"/api/organizations/{org.pk}")
    assert r.status_code == 200, r.content
    return r.json()


# ───────────── «maxfiy» profil: qamrovdan tashqaridagi foydalanuvchiga chiqmasligi kerak bo'lgan ma'lumot ─────────────

SECRET: dict[str, Any] = {
    "fullName": "To'liq rasmiy nomi",
    "stir": "301234567",
    "foundedYear": 1968,
    "director": {
        "fullName": "Maxfiy Direktorov",
        "position": "Direktor",
        "phone": "+998 (69) 555-01-01",
        "email": "direktor@maxfiy.uz",
        "appointedAt": "2021-03-15",
    },
    "directorHistory": [{"fullName": "Maxfiy Sobiqov", "from": "2015-01-10", "to": "2021-03-14"}],
    "address": {
        "region": "Ko'rinadigan viloyat",
        "district": "Ko'rinadigan tuman",
        "street": "Maxfiy ko'chasi, 7-uy",
        "landmark": "Maxfiy bozor",
    },
    "location": {"lat": 41.07, "lng": 71.55},
    "contacts": {"phones": ["+998 (69) 555-02-02"], "email": "aloqa@maxfiy.uz", "website": "https://maxfiy.akm.uz"},
    "workingHours": [{"day": "Du", "open": "09:00", "close": "18:00"}, {"day": "Ya", "open": None, "close": None}],
    "photos": [{"url": "/media/maxfiy-bino.jpg", "caption": "Maxfiy bino", "kind": "exterior", "isMain": True}],
    "building": {"areaM2": 640, "readingRooms": 3, "seats": 60, "computers": 12, "wifi": True},
    "social": {"telegramChannel": "https://t.me/maxfiy_akm"},
    "mobilePoints": [{"name": "Maxfiy ko'chma punkt", "address": "Maxfiy mahalla", "kind": "ko'chma punkt"}],
    "population": 215432,
}
#: shu bo'laklar qamrovdan tashqaridagi javobda uchramasligi kerak
LEAK_MARKERS = ("axfiy", "555-01-01", "555-02-02", "301234567", "2021-03-15")

SOCIAL_KEYS = ("website", "facebook", "instagram", "telegramChannel", "telegramGroup", "youtube", "x", "whatsapp")


def redacted_profile(full_name: str, region: str, district: str) -> dict[str, Any]:
    """Qamrovdan tashqaridagi tashkilot profili: faqat to'liq nomi va hududi (prototip: `redactOrg`)."""
    return {
        "fullName": full_name,
        "stir": None,
        "foundedYear": None,
        "director": {"fullName": "", "position": "", "photoUrl": None, "phone": None, "email": None, "appointedAt": None},
        "directorHistory": [],
        "address": {"region": region, "district": district, "street": "", "landmark": None},
        "location": None,
        "contacts": {"phones": [], "email": None, "website": None},
        "workingHours": [],
        "photos": [],
        "building": {"areaM2": None, "readingRooms": None, "seats": None, "computers": None, "wifi": None},
        "social": dict.fromkeys(SOCIAL_KEYS),
        "mobilePoints": [],
        "population": None,
    }


def leaks(payload: Any) -> list[str]:
    text = json.dumps(payload, ensure_ascii=False)
    return [m for m in LEAK_MARKERS if m in text]
