from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from .utils import SECRET, Tree, client_as, make_tree, patch_org


@pytest.fixture
def tree(db: None) -> Tree:
    return make_tree()


@pytest.fixture
def manager(db: None) -> APIClient:
    """Boshqaruvchi (Milliy kutubxona mas'ul xodimi)."""
    return client_as("boshqaruvchi", ["manager"])


@pytest.fixture
def leader(db: None) -> APIClient:
    """Rahbar — faqat o'qiydi."""
    return client_as("rahbar", ["leader"])


@pytest.fixture
def district_akm(tree: Tree) -> APIClient:
    """Tuman AKM: Kosonsoy."""
    return client_as("kosonsoy", ["akm"], tree.kosonsoy)


@pytest.fixture
def region_akm(tree: Tree) -> APIClient:
    """Viloyat AKM: Namangan (tumanlari — Kosonsoy va Chust)."""
    return client_as("namangan", ["akm"], tree.namangan)


@pytest.fixture
def secret_tree(tree: Tree) -> Tree:
    """Har bir tashkilot profili «maxfiy» ma'lumot bilan to'ldirilgan daraxt (boshqaruvchi API orqali)."""
    filler = client_as("tolduruvchi", ["manager"])
    for org in tree.all():
        r = patch_org(filler, org, {"profile": SECRET})
        assert r.status_code == 200, r.content
    return tree
