from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.organizations.tests.utils import Tree, client_as, make_tree

from .utils import MANAGER_LOGIN, World, make_world, open_campaign, sub_id


@pytest.fixture(autouse=True)
def media_root(settings: Any, tmp_path: Path) -> Path:
    """Yuklangan fayllar har bir testda alohida vaqtinchalik papkaga yoziladi."""
    settings.MEDIA_ROOT = str(tmp_path / "media")
    return tmp_path / "media"


@pytest.fixture
def tree(db: None) -> Tree:
    return make_tree()


@pytest.fixture
def world(tree: Tree) -> World:
    """Daraxt + ikkita e'lon qilingan shakl: J1 (viloyat va tuman), J2 (faqat viloyat)."""
    return make_world(tree)


@pytest.fixture
def manager(db: None) -> APIClient:
    """Boshqaruvchi — e'lonlarni e'lon qiladi, uzaytiradi, yopadi; hisobot qiymatlarini tahrirlamaydi."""
    return client_as(MANAGER_LOGIN, ["manager"])


@pytest.fixture
def leader(db: None) -> APIClient:
    """Rahbar — faqat o'qiydi (barcha tashkilotlar)."""
    return client_as("rahbar", ["leader"])


@pytest.fixture
def district_akm(tree: Tree) -> APIClient:
    """Tuman AKM: Kosonsoy (Namangan viloyati) — testlarning asosiy «egasi»."""
    return client_as("kosonsoy", ["akm"], tree.kosonsoy)


@pytest.fixture
def neighbour_akm(tree: Tree) -> APIClient:
    """Qo'shni tuman AKM: Chust (o'sha viloyat, boshqa tashkilot)."""
    return client_as("chust", ["akm"], tree.chust)


@pytest.fixture
def region_akm(tree: Tree) -> APIClient:
    """Viloyat AKM: Namangan (tumanlari — Kosonsoy va Chust)."""
    return client_as("namangan", ["akm"], tree.namangan)


@pytest.fixture
def other_region_akm(tree: Tree) -> APIClient:
    """Boshqa viloyat AKMi: Buxoro (tumanlari — Kogon va Olot)."""
    return client_as("buxoro", ["akm"], tree.buxoro)


@pytest.fixture
def orgless_akm(db: None) -> APIClient:
    """Tashkilotga bog'lanmagan AKM — hech narsani ko'rmaydi."""
    return client_as("tashkilotsiz", ["akm"])


@pytest.fixture
def anonymous() -> APIClient:
    """Tizimga kirmagan mijoz."""
    return APIClient()


@pytest.fixture
def campaign(manager: APIClient, world: World) -> dict[str, Any]:
    """Faol, hozir ochiq e'lon: 6 ta tashkilot, J1 (hammasi) + J2 (viloyat AKMlari) — 8 ta hisobot."""
    return open_campaign(manager, [world.j1, world.j2])


@pytest.fixture
def own(campaign: dict[str, Any], world: World) -> int:
    """Kosonsoy tuman AKMning J1 hisoboti (id) — `district_akm` ning o'z hisoboti."""
    return sub_id(campaign, world.tree.kosonsoy, world.j1)


@pytest.fixture
def chust_sub(campaign: dict[str, Any], world: World) -> int:
    """Chust tuman AKMning J1 hisoboti (id) — Kosonsoy uchun begona, Namangan viloyat AKMi uchun «tumanniki»."""
    return sub_id(campaign, world.tree.chust, world.j1)


@pytest.fixture
def region_sub(campaign: dict[str, Any], world: World) -> int:
    """Namangan viloyat AKMning J1 hisoboti (id)."""
    return sub_id(campaign, world.tree.namangan, world.j1)


@pytest.fixture
def foreign_sub(campaign: dict[str, Any], world: World) -> int:
    """Olot tuman AKMning (Buxoro viloyati) J1 hisoboti (id) — Namangan tomoni uchun qamrovdan tashqarida."""
    return sub_id(campaign, world.tree.olot, world.j1)
