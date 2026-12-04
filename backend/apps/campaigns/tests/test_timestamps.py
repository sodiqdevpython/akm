"""Vaqt belgilari: `createdAt`, `updatedAt`, `publishedAt`, `closedAt`, uzaytirishning `at` i, `scoringSnapshot.updatedAt`.

Spetsifikatsiya: docs/campaigns-spec.md — 2.1 (`publishedAt`, `closedAt`, `createdAt`, `updatedAt` — ISO vaqt, Toshkent
`+05:00`), 2.4 (`extensions[].at`), 4.2 (sozlamalar saqlanganda `updatedAt` yangilanadi), 5.5 (`scoringSnapshot` —
`current()` natijasi: to'qqiz kalit + `updatedAt`).

Soat `NOW` (2026-10-10 12:00, Toshkent) da to'xtatilgan (`time_machine`) va testlar uni daqiqalab suradi (sessiya
faoliyatsizlik chegarasi — 30 daqiqa — ichida). `deadlinePending` / `extendedOrgs` — `test_close_and_preview.py` da.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
import time_machine
from rest_framework.test import APIClient

from .utils import (
    DAY,
    DEADLINE,
    NOW,
    World,
    change_settings,
    close,
    create_draft,
    extend,
    fetch,
    get_settings,
    parse_time,
    publish,
    row,
    save,
)

pytestmark = pytest.mark.django_db

MINUTE = timedelta(minutes=1)


@pytest.fixture(autouse=True)
def clock() -> Iterator[Any]:
    """Soat `NOW` da to'xtatilgan; mijozlar ham shu vaqtda tizimga kiradi (fixture'lar bundan keyin yaratiladi)."""
    with time_machine.travel(NOW, tick=False) as traveller:
        yield traveller


def test_yaratilgan_va_ozgartirilgan_vaqt(manager: APIClient, world: World, clock: Any) -> None:
    draft = create_draft(manager, [world.j1])
    assert parse_time(draft["createdAt"]) == NOW
    assert parse_time(draft["updatedAt"]) == NOW
    for key in ("createdAt", "updatedAt"):
        assert draft[key].endswith("+05:00"), key  # Toshkent vaqti

    clock.shift(5 * MINUTE)
    saved = save(manager, draft, title="Besh daqiqadan keyin tahrirlangan")
    assert parse_time(saved["createdAt"]) == NOW
    assert parse_time(saved["updatedAt"]) == NOW + 5 * MINUTE

    clock.shift(5 * MINUTE)
    assert fetch(manager, draft["id"]) == saved  # o'qish vaqt belgilarini o'zgartirmaydi


def test_ozgarishsiz_saqlash_updated_at_ni_surmaydi(manager: APIClient, world: World, clock: Any) -> None:
    draft = create_draft(manager, [world.j1])
    clock.shift(5 * MINUTE)
    same = save(manager, draft, title=draft["title"])
    assert same == draft
    assert row(draft["id"])["updated_at"] == NOW


def test_elon_qilingan_vaqt(manager: APIClient, world: World, clock: Any) -> None:
    draft = create_draft(manager, [world.j1])
    assert draft["publishedAt"] is None

    clock.shift(10 * MINUTE)
    published = publish(manager, draft["id"])
    assert parse_time(published["publishedAt"]) == NOW + 10 * MINUTE
    assert published["publishedAt"].endswith("+05:00")
    assert parse_time(published["createdAt"]) == NOW
    assert parse_time(published["updatedAt"]) == NOW + 10 * MINUTE
    assert published["closedAt"] is None
    assert row(draft["id"])["published_at"] == NOW + 10 * MINUTE


def test_yopilgan_vaqt(manager: APIClient, world: World, clock: Any) -> None:
    campaign = publish(manager, create_draft(manager, [world.j1])["id"])
    clock.shift(15 * MINUTE)
    closed = close(manager, campaign["id"])
    assert parse_time(closed["closedAt"]) == NOW + 15 * MINUTE
    assert closed["closedAt"].endswith("+05:00")
    assert parse_time(closed["publishedAt"]) == NOW  # e'lon qilingan vaqt o'zgarmaydi
    assert row(campaign["id"])["closed_at"] == NOW + 15 * MINUTE


def test_uzaytirish_vaqti(manager: APIClient, world: World, clock: Any) -> None:
    campaign = publish(manager, create_draft(manager, [world.j1])["id"])
    clock.shift(3 * MINUTE)
    first = extend(manager, campaign["id"], None, DEADLINE + DAY)
    clock.shift(4 * MINUTE)
    second = extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 2 * DAY)

    assert [parse_time(e["at"]) for e in second["extensions"]] == [NOW + 3 * MINUTE, NOW + 7 * MINUTE]
    assert all(e["at"].endswith("+05:00") for e in second["extensions"])
    assert second["extensions"][0] == first["extensions"][0]  # avvalgi yozuv o'zgarmagan
    assert parse_time(second["updatedAt"]) == NOW + 7 * MINUTE
    assert parse_time(second["publishedAt"]) == NOW


def test_uzaytirish_muddatlari_toshkent_vaqti_bilan(manager: APIClient, world: World) -> None:
    campaign = publish(manager, create_draft(manager, [world.j1])["id"])
    body = extend(manager, campaign["id"], None, DEADLINE + DAY)
    (extension,) = body["extensions"]
    assert extension["deadline"] == body["deadline"]
    assert parse_time(extension["previousDeadline"]) == DEADLINE
    for value in (body["deadline"], extension["deadline"], extension["previousDeadline"]):
        assert value.endswith("+05:00")


def test_sozlamalar_saqlanganda_updated_at_yangilanadi(manager: APIClient, clock: Any) -> None:
    before = get_settings(manager)
    clock.shift(5 * MINUTE)
    changed = change_settings(manager, perRuleCap=before["perRuleCap"] + 1)
    assert parse_time(changed["updatedAt"]) == NOW + 5 * MINUTE
    assert changed["version"] == before["version"] + 1

    clock.shift(5 * MINUTE)
    same = change_settings(manager)  # o'zgarishsiz saqlash — vaqt ham, version ham joyida
    assert (same["updatedAt"], same["version"]) == (changed["updatedAt"], changed["version"])
    assert get_settings(manager) == changed


def test_snapshotdagi_updated_at_sozlamalar_oxirgi_ozgargan_vaqt(manager: APIClient, world: World, clock: Any) -> None:
    """`scoringSnapshot.updatedAt` — sozlamalar yozuvining vaqti (e'lon qilingan vaqt emas) va keyin o'zgarmaydi."""
    draft = create_draft(manager, [world.j1])
    clock.shift(5 * MINUTE)
    settings = change_settings(manager, perRuleCap=get_settings(manager)["perRuleCap"] + 1)

    clock.shift(5 * MINUTE)
    published = publish(manager, draft["id"])
    assert parse_time(published["scoringSnapshot"]["updatedAt"]) == NOW + 5 * MINUTE == parse_time(settings["updatedAt"])
    assert parse_time(published["publishedAt"]) == NOW + 10 * MINUTE

    clock.shift(5 * MINUTE)
    change_settings(manager, perRuleCap=settings["perRuleCap"] + 1)
    assert parse_time(fetch(manager, draft["id"])["scoringSnapshot"]["updatedAt"]) == NOW + 5 * MINUTE
