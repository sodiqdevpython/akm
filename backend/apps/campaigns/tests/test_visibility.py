"""Ko'rinish: qoralama kimga ko'rinadi va AKM qaysi muddat uzaytirishlarini ko'radi.

Spetsifikatsiya: docs/campaigns-spec.md — 5-bo'lim «Ko'rinish» (qoralama faqat boshqaruvchiga: ro'yxatda yo'q, `GET` va
`…/monitoring` — `404`; e'lon qilingan va yopilgan e'lonlar hammaga, o'z tashkiloti qamrovda bo'lmagan AKMga ham;
`extensions`: boshqaruvchi va rahbar — hammasi, AKM — umumiy va o'z qamrovidagilar: tuman AKM — o'ziniki, viloyat AKM —
o'ziniki va tumanlariniki; boshqalarniki sababi bilan olib tashlanadi), 5.1 (`status=draft` — boshqaruvchi bo'lmagan rolga
bo'sh ro'yxat).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.organizations.tests.utils import client_as

from .utils import (
    DAY,
    DEADLINE,
    MISSING_ID,
    World,
    assert_error,
    close,
    create_closed,
    create_draft,
    create_published,
    extend,
    fetch,
    listing,
    monitoring,
    publish,
    text_of,
    url_of,
)

pytestmark = pytest.mark.django_db

NOT_MANAGERS = ["leader", "district_akm", "region_akm", "other_region_akm"]


# ───────────── qoralama faqat boshqaruvchiga ─────────────


@pytest.mark.parametrize("role", NOT_MANAGERS)
def test_qoralama_boshqaruvchidan_boshqaga_korinmaydi(request: pytest.FixtureRequest, manager: APIClient, world: World, role: str) -> None:
    client: APIClient = request.getfixturevalue(role)
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    active = create_published(manager, [world.j1], period="2026-Q2")
    closed = create_closed(manager, [world.j1], period="2026-Q3")

    assert [c["id"] for c in listing(client)] == [closed["id"], active["id"]]  # qoralama ro'yxatda yo'q
    assert [c["id"] for c in listing(client, "?year=2026")] == [closed["id"], active["id"]]
    assert listing(client, "?period=2026-Q1") == []
    assert_error(client.get(url_of(draft["id"])), 404, "not_found")
    assert_error(client.get(url_of(draft["id"], "monitoring")), 404, "not_found")
    # javob mavjud bo'lmagan id bilan bir xil — qoralama borligi bilinmaydi
    assert client.get(url_of(draft["id"])).json() == client.get(url_of(MISSING_ID)).json()

    # boshqaruvchi uchun esa hammasi joyida
    assert [c["id"] for c in listing(manager)] == [closed["id"], active["id"], draft["id"]]
    assert fetch(manager, draft["id"]) == draft
    assert monitoring(manager, draft["id"])["status"] == "draft"


@pytest.mark.parametrize("role", NOT_MANAGERS)
def test_status_draft_filtri_boshqaruvchi_bolmagan_rolga_bosh_royxat(
    request: pytest.FixtureRequest, manager: APIClient, world: World, role: str
) -> None:
    client: APIClient = request.getfixturevalue(role)
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    create_published(manager, [world.j1], period="2026-Q2")

    r = client.get("/api/campaigns?status=draft")
    assert r.status_code == 200, r.content
    assert r.json() == {"results": []}
    assert listing(client, "?status=draft&period=2026-Q1") == []
    assert [c["id"] for c in listing(manager, "?status=draft")] == [draft["id"]]


@pytest.mark.parametrize("role", NOT_MANAGERS)
def test_qoralama_elon_qilingach_hammaga_korinadi(request: pytest.FixtureRequest, manager: APIClient, world: World, role: str) -> None:
    client: APIClient = request.getfixturevalue(role)
    draft = create_draft(manager, [world.j1])
    assert_error(client.get(url_of(draft["id"])), 404, "not_found")

    published = publish(manager, draft["id"])
    assert fetch(client, draft["id"]) == published
    assert [c["id"] for c in listing(client)] == [draft["id"]]
    assert monitoring(client, draft["id"])["status"] == "published"


@pytest.mark.parametrize("role", ["leader", "district_akm", "region_akm"])
def test_elon_qilingan_va_yopilgan_elon_qamrovda_bolmagan_akmga_ham_korinadi(
    request: pytest.FixtureRequest, manager: APIClient, world: World, role: str
) -> None:
    """E'lonlar faqat Buxoro viloyati uchun: Namangan va Kosonsoy AKMlari ham ularni (uzaytirishlarsiz bir xil ko'rinishda) ko'radi."""
    client: APIClient = request.getfixturevalue(role)
    audience = {"levels": ["region", "district"], "regionIds": [world.tree.bu.pk]}
    active = create_published(manager, [world.j1], period="2026-Q2", audience=audience)
    closed = create_closed(manager, [world.j1], period="2026-Q3", audience=audience)

    assert listing(client) == [closed, active]
    assert fetch(client, active["id"]) == active
    assert fetch(client, closed["id"]) == closed
    assert listing(client, "?status=closed") == [closed]


def test_bir_nechta_qoralama_ham_yashirin(manager: APIClient, leader: APIClient, district_akm: APIClient, world: World) -> None:
    drafts = [create_draft(manager, [world.j1], title=f"{n}-qoralama") for n in (1, 2, 3)]
    for client in (leader, district_akm):
        assert listing(client) == []
        for draft in drafts:
            assert_error(client.get(url_of(draft["id"])), 404, "not_found")
    assert len(listing(manager)) == 3


# ───────────── uzaytirishlar (`extensions`) ─────────────

#: har bir alohida uzaytirish sababida shu tashkilotning belgisi — boshqalarga sizib chiqmasligini tekshirish uchun
MARKERS = {
    "kosonsoy": "KOSONSOY-BELGISI",
    "chust": "CHUST-BELGISI",
    "namangan": "NAMANGAN-BELGISI",
    "kogon": "KOGON-BELGISI",
    "buxoro": "BUXORO-BELGISI",
}


@pytest.fixture
def extended(manager: APIClient, world: World) -> dict[str, Any]:
    """Faol e'lon: bitta umumiy va beshta alohida uzaytirish (Kosonsoy, Chust, Namangan, Kogon, Buxoro)."""
    tree = world.tree
    campaign = create_published(manager, [world.j1, world.j2])
    extend(manager, campaign["id"], None, DEADLINE + DAY, "Hammaga: bayram kunlari")
    for days, name in enumerate(MARKERS, start=3):
        campaign = extend(manager, campaign["id"], getattr(tree, name).pk, DEADLINE + days * DAY, f"Sabab: {MARKERS[name]}")
    return campaign


def visible_org_ids(campaign: dict[str, Any]) -> list[int | None]:
    return [extension["orgId"] for extension in campaign["extensions"]]


def without_extensions(campaign: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in campaign.items() if key != "extensions"}


def assert_sees(client: APIClient, full: dict[str, Any], org_ids: list[int | None], hidden: list[str]) -> None:
    """Mijoz e'londa aynan `org_ids` ga berilgan uzaytirishlarni ko'radi (bitta e'londa ham, ro'yxatda ham)."""
    expected = [extension for extension in full["extensions"] if extension["orgId"] in org_ids]
    assert len(expected) == len(org_ids)
    for seen in (fetch(client, full["id"]), next(c for c in listing(client) if c["id"] == full["id"])):
        assert seen["extensions"] == expected  # yaratilish tartibida, boshqaruvchi ko'radigan ko'rinishda
        assert without_extensions(seen) == without_extensions(full)  # qolgan hamma narsa bir xil
        for name in hidden:
            assert MARKERS[name] not in text_of(seen), name


def test_boshqaruvchi_va_rahbar_barcha_uzaytirishlarni_koradi(
    manager: APIClient, leader: APIClient, world: World, extended: dict[str, Any]
) -> None:
    tree = world.tree
    everything = [None, tree.kosonsoy.pk, tree.chust.pk, tree.namangan.pk, tree.kogon.pk, tree.buxoro.pk]
    assert visible_org_ids(extended) == everything
    for client in (manager, leader):
        assert fetch(client, extended["id"]) == extended
        assert_sees(client, extended, everything, hidden=[])


def test_tuman_akm_umumiy_va_ozining_uzaytirishini_koradi(district_akm: APIClient, world: World, extended: dict[str, Any]) -> None:
    assert_sees(district_akm, extended, [None, world.tree.kosonsoy.pk], hidden=["chust", "namangan", "kogon", "buxoro"])


def test_viloyat_akm_ozining_va_tumanlarining_uzaytirishlarini_koradi(
    region_akm: APIClient, world: World, extended: dict[str, Any]
) -> None:
    tree = world.tree
    assert_sees(region_akm, extended, [None, tree.kosonsoy.pk, tree.chust.pk, tree.namangan.pk], hidden=["kogon", "buxoro"])


def test_boshqa_viloyat_akm_faqat_oz_viloyatinikini_koradi(other_region_akm: APIClient, world: World, extended: dict[str, Any]) -> None:
    tree = world.tree
    assert_sees(other_region_akm, extended, [None, tree.kogon.pk, tree.buxoro.pk], hidden=["kosonsoy", "chust", "namangan"])


def test_uzaytirish_berilmagan_tuman_akm_faqat_umumiysini_koradi(world: World, extended: dict[str, Any]) -> None:
    olot = client_as("olot", ["akm"], world.tree.olot)
    assert_sees(olot, extended, [None], hidden=list(MARKERS))


def test_tashkilotsiz_akm_faqat_umumiy_uzaytirishni_koradi(world: World, extended: dict[str, Any]) -> None:
    """Tashkilotga bog'lanmagan AKM — bo'sh qamrov: xato sozlash ma'lumotni ochib yubormaydi."""
    orphan = client_as("tashkilotsiz", ["akm"])
    assert_sees(orphan, extended, [None], hidden=list(MARKERS))


def test_yopilgan_elonda_ham_uzaytirishlar_qamrov_boyicha(
    manager: APIClient, leader: APIClient, district_akm: APIClient, world: World, extended: dict[str, Any]
) -> None:
    closed = close(manager, extended["id"], includeExtended=True)
    assert len(closed["extensions"]) == 6
    assert fetch(leader, closed["id"]) == closed
    assert_sees(district_akm, closed, [None, world.tree.kosonsoy.pk], hidden=["chust", "namangan", "kogon", "buxoro"])


def test_umumiy_uzaytirishlar_hammaga_korinadi(
    manager: APIClient, district_akm: APIClient, other_region_akm: APIClient, world: World
) -> None:
    campaign = create_published(manager, [world.j1])
    extend(manager, campaign["id"], None, DEADLINE + DAY, "Birinchi umumiy uzaytirish")
    full = extend(manager, campaign["id"], None, DEADLINE + 2 * DAY, "Ikkinchi umumiy uzaytirish")
    for client in (district_akm, other_region_akm):
        assert fetch(client, campaign["id"]) == full


def test_akm_uzaytirishlar_filtri_elonni_ozgartirmaydi(manager: APIClient, district_akm: APIClient, extended: dict[str, Any]) -> None:
    """Javobdan olib tashlash — faqat ko'rinish: yozuvlar bazada joyida, boshqaruvchi hammasini ko'raveradi."""
    from apps.campaigns.models import DeadlineExtension

    for _ in range(2):
        assert len(fetch(district_akm, extended["id"])["extensions"]) == 2
        listing(district_akm)
    assert fetch(manager, extended["id"]) == extended
    assert DeadlineExtension.objects.filter(campaign_id=extended["id"]).count() == 6
