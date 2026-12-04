"""Eslatma yuborish: `POST /api/campaigns/<id>/remind`.

Spetsifikatsiya: docs/campaigns-spec.md — 5.9 (tana: `orgIds` 1…1000 ta; nishonlar = so'ralganlar ∩ qamrov ∩ ishi
qolganlar; javob `{"count", "orgIds", "delivered"}`; 8-bosqichgacha `delivered: false`; `count = 0` da audit yo'q; e'lon
o'zgarmaydi), 0-bo'lim jadvali (bildirishnomalar hali yo'q), 6 («Eslatma faqat faol e'londa»). Ilgaklar bilan bog'liq
qismi (`on_reminded`, `remaining_org_ids`) — `test_hooks.py`.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from .utils import (
    DAY,
    DEADLINE,
    MISSING_ID,
    World,
    archive_org,
    assert_error,
    audit_actions,
    close,
    create_draft,
    create_published,
    database_state,
    extend,
    fetch,
    post_remind,
    url_of,
)

pytestmark = pytest.mark.django_db

ONLY_ACTIVE = "Eslatma faqat faol e'lon bo'yicha yuboriladi"


@pytest.fixture
def campaign(manager: APIClient, world: World) -> dict[str, Any]:
    """Faol e'lon: barcha viloyat va tuman AKMlari (6 ta tashkilot)."""
    return create_published(manager, [world.j1, world.j2])


def reminded(client: APIClient, pk: int, org_ids: list[int]) -> dict[str, Any]:
    r = post_remind(client, pk, org_ids)
    assert r.status_code == 200, r.content
    return r.json()


# ───────────── muvaffaqiyat ─────────────


def test_eslatma_javobi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    tree = world.tree
    r = post_remind(manager, campaign["id"], [tree.kosonsoy.pk, tree.buxoro.pk])
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == {"count", "orgIds", "delivered"}
    assert body == {"count": 2, "orgIds": sorted([tree.kosonsoy.pk, tree.buxoro.pk]), "delivered": False}


def test_bildirishnomalar_moduli_yoq_delivered_false(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """8-bosqichgacha «yuborildi» deb ko'rsatilmaydi: `delivered` aniq `false`."""
    body = reminded(manager, campaign["id"], [org.pk for org in world.tree.all()])
    assert body["delivered"] is False
    assert body["count"] == 6


def test_nishonlar_osish_tartibida_va_takrorsiz(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    tree = world.tree
    asked = [tree.olot.pk, tree.namangan.pk, tree.olot.pk, tree.chust.pk, tree.namangan.pk, tree.olot.pk]
    body = reminded(manager, campaign["id"], asked)
    assert body["orgIds"] == sorted({tree.olot.pk, tree.namangan.pk, tree.chust.pk})
    assert body["count"] == 3


def test_qamrovda_bolmagan_va_mavjud_bolmagan_idlar_jim_otkazib_yuboriladi(
    manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    tree = world.tree
    archive_org(tree.chust)  # qamrov qotgan: arxivlangan tashkilot hisobotlari bilan qamrovda qoladi
    asked = [tree.national.pk, MISSING_ID, tree.chust.pk, tree.kosonsoy.pk, MISSING_ID - 1]
    expected = sorted([tree.chust.pk, tree.kosonsoy.pk])
    assert reminded(manager, campaign["id"], asked) == {"count": 2, "orgIds": expected, "delivered": False}


def test_nishonlar_elon_qamrovi_bilan_cheklanadi(manager: APIClient, world: World) -> None:
    tree = world.tree
    namangan_only = create_published(manager, [world.j1], audience={"levels": ["district"], "regionIds": [tree.nm.pk]})
    body = reminded(manager, namangan_only["id"], [org.pk for org in tree.all()])
    assert body == {"count": 2, "orgIds": sorted([tree.kosonsoy.pk, tree.chust.pk]), "delivered": False}


def test_hech_bir_shakl_mos_kelmagan_tashkilot_nishon_emas(manager: APIClient, world: World) -> None:
    """J2 ni faqat viloyat AKMlari to'ldiradi: tumanlar rejaga kirmaydi (3-bo'lim) — eslatma ham olmaydi."""
    tree = world.tree
    regions_only = create_published(manager, [world.j2])
    body = reminded(manager, regions_only["id"], [tree.kosonsoy.pk, tree.namangan.pk, tree.kogon.pk, tree.buxoro.pk])
    assert body["orgIds"] == sorted([tree.namangan.pk, tree.buxoro.pk])


def test_nishon_qolmasa_count_nol_va_audit_yoq(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    before = database_state()
    body = reminded(manager, campaign["id"], [world.tree.national.pk, MISSING_ID])
    assert body == {"count": 0, "orgIds": [], "delivered": False}
    assert database_state() == before  # audit ham yozilmagan
    assert "campaign.remind" not in audit_actions()


def test_eslatma_elonni_ozgartirmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    current = extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + DAY)
    for _ in range(3):
        reminded(manager, campaign["id"], [world.tree.kosonsoy.pk, world.tree.chust.pk])
    assert fetch(manager, campaign["id"]) == current  # `version` ham oshmagan
    assert audit_actions(campaign["id"]).count("campaign.remind") == 3


# ───────────── tana ─────────────


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"orgIds": []},
        {"orgIds": None},
        {"orgIds": 5},
        {"orgIds": "hammasi"},
        {"orgIds": ["kosonsoy"]},
        {"orgIds": [None]},
        {"orgIds": [1.5]},
    ],
    ids=["bosh-tana", "bosh-royxat", "null", "son", "satr", "matnli-royxat", "null-element", "kasr"],
)
def test_org_ids_bosh_bolmagan_sonlar_royxati_bolishi_shart(manager: APIClient, campaign: dict[str, Any], body: dict[str, Any]) -> None:
    before = database_state()
    assert_error(manager.post(url_of(campaign["id"], "remind"), body, format="json"), 400, "validation_error")
    assert database_state() == before


def test_tanasiz_sorov_rad_etiladi(manager: APIClient, campaign: dict[str, Any]) -> None:
    assert_error(manager.post(url_of(campaign["id"], "remind")), 400, "validation_error")


def test_mingtadan_kop_id_rad_etiladi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    kosonsoy = world.tree.kosonsoy.pk
    too_many = [kosonsoy, *range(MISSING_ID, MISSING_ID + 1000)]
    before = database_state()
    assert_error(post_remind(manager, campaign["id"], too_many), 400, "validation_error")
    assert database_state() == before

    exactly = [kosonsoy, *range(MISSING_ID, MISSING_ID + 999)]
    assert reminded(manager, campaign["id"], exactly) == {"count": 1, "orgIds": [kosonsoy], "delivered": False}


@pytest.mark.parametrize(
    "extra", [{"nomalum": 1}, {"message": "Muddat yaqin"}, {"version": 2}, {"all": True}], ids=lambda extra: next(iter(extra))
)
def test_nomalum_kalit_rad_etiladi(manager: APIClient, world: World, campaign: dict[str, Any], extra: dict[str, Any]) -> None:
    before = database_state()
    body = {"orgIds": [world.tree.kosonsoy.pk], **extra}
    assert_error(manager.post(url_of(campaign["id"], "remind"), body, format="json"), 400, "validation_error")
    assert database_state() == before


# ───────────── holat ─────────────


def test_qoralama_boyicha_eslatma_yuborilmaydi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    before = database_state()
    error = assert_error(post_remind(manager, draft["id"], [world.tree.kosonsoy.pk]), 409, "invalid_state")
    assert ONLY_ACTIVE in error["detail"]
    assert database_state() == before


def test_yopilgan_elon_boyicha_eslatma_yuborilmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    close(manager, campaign["id"])
    before = database_state()
    error = assert_error(post_remind(manager, campaign["id"], [world.tree.kosonsoy.pk]), 409, "invalid_state")
    assert ONLY_ACTIVE in error["detail"]
    assert database_state() == before
    assert "campaign.remind" not in audit_actions()


def test_mavjud_bolmagan_elon_404(manager: APIClient, world: World) -> None:
    assert_error(post_remind(manager, MISSING_ID, [world.tree.kosonsoy.pk]), 404, "not_found")
