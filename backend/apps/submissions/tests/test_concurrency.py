"""Parallellik (docs/submissions-spec.md, 13-bo'lim; 26-invariant).

- ikki saqlash bir vaqtda (bir xil `version`): aynan bittasi `200`, ikkinchisi `409 conflict`;
- ikki yuborish bir vaqtda (bitta hisobot): aynan bittasi `200`, ikkinchisi `409 invalid_state`; nusxa va hodisa bittadan.

Haqiqiy parallel tranzaksiyalar kerak — `django_db(transaction=True)`; har bir oqim o'z mijozi (shu tashkilotning alohida
foydalanuvchisi) bilan ishlaydi va oxirida baza ulanishini yopadi.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection
from rest_framework.response import Response
from rest_framework.test import APIClient

from apps.organizations.tests.utils import client_as

from .utils import SUBMIT_URL, clean_values, make_world, open_campaign, patch_values, save, stored, sub_id

pytestmark = pytest.mark.django_db(transaction=True)

ROUNDS = 3


def race(calls: list[Callable[[], Response]]) -> list[tuple[int, dict[str, Any]]]:
    """So'rovlarni alohida oqimlarda, bir vaqtda yuboradi; (holat kodi, javob) larni qaytaradi."""
    barrier = threading.Barrier(len(calls))
    results: list[tuple[int, dict[str, Any]] | None] = [None] * len(calls)
    errors: list[Exception] = []

    def run(index: int, call: Callable[[], Response]) -> None:
        try:
            barrier.wait(timeout=30)
            r = call()
            results[index] = (r.status_code, r.json())
        except Exception as error:  # oqimdagi xato jim yo'qolmasin
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(i, call)) for i, call in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads), "so'rov 60 soniyada tugamadi (qulf?)"
    assert errors == [], errors
    return [result for result in results if result is not None]


def setup(period: str) -> tuple[APIClient, APIClient, int]:
    """Bitta tashkilotning ikki foydalanuvchisi va ularning umumiy hisoboti."""
    world = make_world()  # `transaction=True`: har test bo'sh bazadan boshlanadi
    kosonsoy = world.tree.kosonsoy
    manager = client_as("boshqaruvchi", ["manager"])
    first = client_as("kosonsoy-a", ["akm"], kosonsoy)
    second = client_as("kosonsoy-b", ["akm"], kosonsoy)
    campaign = open_campaign(manager, [world.j1], period=period)
    return first, second, sub_id(campaign, kosonsoy, world.j1)


@pytest.mark.parametrize("period", ["2026-Q1", "2026-Q2", "2026-Q3"][:ROUNDS])
def test_ikki_saqlash_bir_vaqtda_bittasi_409(period: str) -> None:
    """26-invariant: hech kimning ma'lumoti jim yo'qolmaydi."""
    first, second, pk = setup(period)
    one, two = {"2": {"a": 1}}, {"2": {"a": 2}}
    results = race([lambda: patch_values(first, pk, one, version=1), lambda: patch_values(second, pk, two, version=1)])

    assert sorted(status for status, _ in results) == [200, 409]
    winner = next(body for status, body in results if status == 200)
    loser = next(body for status, body in results if status == 409)
    assert loser["code"] == "conflict"
    row = stored(pk)
    assert row["values"] == winner["values"]
    assert row["values"] in (one, two)
    assert (row["version"], row["status"]) == (2, "draft")


@pytest.mark.parametrize("period", ["2026-Q1", "2026-Q2", "2026-Q3"][:ROUNDS])
def test_ikki_yuborish_bir_vaqtda_ikkilanmaydi(period: str) -> None:
    from apps.submissions.models import SubmissionEvent, SubmissionVersion

    first, second, pk = setup(period)
    save(first, pk, clean_values())
    body = {"ids": [pk], "confirm": True}
    results = race([lambda: first.post(SUBMIT_URL, body, format="json"), lambda: second.post(SUBMIT_URL, body, format="json")])

    assert sorted(status for status, _ in results) == [200, 409]
    loser = next(b for status, b in results if status == 409)
    assert loser["code"] == "invalid_state"
    assert [p["code"] for p in loser["problems"]] == ["not_editable"]
    assert stored(pk)["status"] == "submitted"
    assert SubmissionVersion.objects.filter(submission_id=pk).count() == 1
    assert SubmissionEvent.objects.filter(submission_id=pk, to_status="submitted").count() == 1
