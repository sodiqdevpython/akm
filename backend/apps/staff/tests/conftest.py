from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.organizations.tests.utils import Tree, client_as, make_tree
from apps.staff.models import Position


@pytest.fixture
def tree(db: None) -> Tree:
    return make_tree()


@pytest.fixture
def manager(db: None) -> APIClient:
    return client_as("boshqaruvchi", ["manager"])


@pytest.fixture
def leader(db: None) -> APIClient:
    return client_as("rahbar", ["leader"])


@pytest.fixture
def district_akm(tree: Tree) -> APIClient:
    """Tuman AKM: Kosonsoy."""
    return client_as("kosonsoy", ["akm"], tree.kosonsoy)


@pytest.fixture
def chust_akm(tree: Tree) -> APIClient:
    return client_as("chust", ["akm"], tree.chust)


@pytest.fixture
def region_akm(tree: Tree) -> APIClient:
    """Viloyat AKM: Namangan (tumanlari — Kosonsoy va Chust)."""
    return client_as("namangan", ["akm"], tree.namangan)


@pytest.fixture
def director(db: None) -> Position:
    return Position.objects.get(name="Direktor")


@pytest.fixture
def librarian(db: None) -> Position:
    return Position.objects.get(name="Kutubxonachi")


def employee_body(position: Position | None = None, **over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "fullName": "Karimova Dilnoza Akmalovna",
        "birthDate": "1990-05-14",
        "gender": "female",
        "education": "higher_specialist",
        "hiredAt": "2018-09-01",
        "priorExperienceYears": 2,
        "training": {"lastCourseAt": "2025-03-10", "seminars": True, "webinars": False, "certificates": True},
        "skills": {"librarySystems": True, "excel": True, "eResources": False, "socialMedia": True},
    }
    if position is not None:
        body["positionId"] = position.pk
    body.update(over)
    return body
