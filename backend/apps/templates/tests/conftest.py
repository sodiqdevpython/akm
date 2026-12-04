from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.organizations.tests.utils import client_as, make_tree

from .utils import MANAGER_LOGIN


@pytest.fixture
def manager(db: None) -> APIClient:
    """Boshqaruvchi — shakllarni yaratadi, e'lon qiladi, arxivlaydi."""
    return client_as(MANAGER_LOGIN, ["manager"])


@pytest.fixture
def leader(db: None) -> APIClient:
    """Rahbar — faqat o'qiydi."""
    return client_as("rahbar", ["leader"])


@pytest.fixture
def akm(db: None) -> APIClient:
    """Tuman AKM (Kosonsoy) — faqat e'lon qilingan va arxiv versiyalarni ko'radi."""
    return client_as("kosonsoy", ["akm"], make_tree().kosonsoy)


@pytest.fixture
def anonymous() -> APIClient:
    """Tizimga kirmagan mijoz."""
    return APIClient()
