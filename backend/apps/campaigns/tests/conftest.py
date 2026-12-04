from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.organizations.tests.utils import Tree, client_as, make_tree

from .utils import MANAGER_LOGIN, World, make_world


@pytest.fixture
def tree(db: None) -> Tree:
    return make_tree()


@pytest.fixture
def world(tree: Tree) -> World:
    """Daraxt + ikkita e'lon qilingan shakl: J1 (viloyat va tuman), J2 (faqat viloyat)."""
    return make_world(tree)


@pytest.fixture
def manager(db: None) -> APIClient:
    """Boshqaruvchi — e'lonlarni yaratadi, e'lon qiladi, uzaytiradi, yopadi; sozlamalarni o'zgartiradi."""
    return client_as(MANAGER_LOGIN, ["manager"])


@pytest.fixture
def leader(db: None) -> APIClient:
    """Rahbar — faqat o'qiydi (barcha tashkilotlar)."""
    return client_as("rahbar", ["leader"])


@pytest.fixture
def district_akm(tree: Tree) -> APIClient:
    """Tuman AKM: Kosonsoy (Namangan viloyati)."""
    return client_as("kosonsoy", ["akm"], tree.kosonsoy)


@pytest.fixture
def region_akm(tree: Tree) -> APIClient:
    """Viloyat AKM: Namangan (tumanlari — Kosonsoy va Chust)."""
    return client_as("namangan", ["akm"], tree.namangan)


@pytest.fixture
def other_region_akm(tree: Tree) -> APIClient:
    """Boshqa viloyat AKMi: Buxoro (tumanlari — Kogon va Olot)."""
    return client_as("buxoro", ["akm"], tree.buxoro)


@pytest.fixture
def anonymous() -> APIClient:
    """Tizimga kirmagan mijoz."""
    return APIClient()
