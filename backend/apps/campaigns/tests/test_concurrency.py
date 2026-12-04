"""Bir vaqtda kelgan ikkita `publish`: aynan bittasi `200` oladi, ikkinchisi `409`.

Spetsifikatsiya: docs/campaigns-spec.md — 6-bo'lim oxiri («Holat faqat `transitions.py` orqali o'zgaradi … har biri bitta
tranzaksiyada, e'lon yozuvi qulflangan holda (`select_for_update`) … Bir vaqtda kelgan ikkita `publish` so'rovidan aynan
bittasi `200` oladi, ikkinchisi `409`»), 16-invariant (bitta davrga bitta e'lon qilingan e'lon — baza darajasida ham),
17-invariant (e'lon qilish bir marta).

Haqiqiy parallel tranzaksiyalar kerak, shuning uchun `django_db(transaction=True)`: ma'lumot test ichida yaratiladi
(`db` ga tayanadigan fixture'lar ishlatilmaydi), har bir oqim o'z mijozi (alohida boshqaruvchi) bilan ishlaydi va oxirida
baza ulanishini yopadi. Ishonchlilik uchun har ssenariy turli davrlar bilan bir necha marta takrorlanadi.
"""

from __future__ import annotations

import threading
from typing import Any

import pytest
from django.db import connection
from rest_framework.test import APIClient

from apps.campaigns.models import Campaign
from apps.organizations.tests.utils import client_as

from .utils import World, audit_actions, create_draft, make_world, url_of

#: har bir takror o'z davrida — takrorlar bir-biriga xalaqit bermaydi
PERIODS = ("2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4", "2026-H1", "2026-H2", "2026-Y")


def two_managers() -> tuple[APIClient, APIClient]:
    """Ikkita ALOHIDA boshqaruvchi — har biri o'z sessiyasi va o'z mijozi bilan."""
    return client_as("boshqaruvchi1", ["manager"]), client_as("boshqaruvchi2", ["manager"])


def race(calls: list[tuple[APIClient, int]]) -> list[dict[str, Any]]:
    """Har bir (mijoz, e'lon id) uchun `publish` so'rovini alohida oqimda, bir vaqtda yuboradi; javoblarni qaytaradi."""
    barrier = threading.Barrier(len(calls))
    results: list[dict[str, Any] | None] = [None] * len(calls)
    errors: list[Exception] = []

    def run(index: int, client: APIClient, pk: int) -> None:
        try:
            barrier.wait(timeout=30)
            r = client.post(url_of(pk, "publish"))
            results[index] = {"status": r.status_code, "body": r.json()}
        except Exception as error:  # oqimdagi xato testni yiqitishi kerak, jim yo'qolmasligi
            errors.append(error)
        finally:
            connection.close()  # har oqimning o'z ulanishi bor — test bazasi yopilishiga to'sqinlik qilmasin

    threads = [threading.Thread(target=run, args=(index, client, pk)) for index, (client, pk) in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads), "publish so'rovi 60 soniyada tugamadi (qulf?)"
    assert errors == [], errors
    return [result for result in results if result is not None]


def published_in(period: str) -> list[int]:
    return list(Campaign.objects.filter(period=period, status="published").values_list("pk", flat=True))


@pytest.mark.django_db(transaction=True)
def test_bitta_qoralamaga_ikkita_bir_vaqtdagi_publish_dan_biri_200_ikkinchisi_409() -> None:
    """17-invariant: e'lon qilish bir marta — ikkita boshqaruvchi bir paytda bosgan bo'lsa ham."""
    world: World = make_world()
    first, second = two_managers()

    for period in PERIODS:
        draft = create_draft(first, [world.j1, world.j2], period=period)
        results = race([(first, draft["id"]), (second, draft["id"])])

        assert sorted(result["status"] for result in results) == [200, 409], (period, results)
        winner = next(result["body"] for result in results if result["status"] == 200)
        assert (winner["id"], winner["status"], winner["version"]) == (draft["id"], "published", draft["version"] + 1)

        assert published_in(period) == [draft["id"]]
        stored = Campaign.objects.get(pk=draft["id"])
        assert (stored.status, stored.version) == ("published", draft["version"] + 1)  # ikkinchi so'rov hech narsani o'zgartirmagan
        assert audit_actions(draft["id"]) == ["campaign.create", "campaign.publish"]  # e'lon qilish bir marta yozilgan


@pytest.mark.django_db(transaction=True)
def test_bir_davrdagi_ikkita_qoralamaga_bir_vaqtdagi_publish_dan_biri_200_ikkinchisi_409() -> None:
    """16-invariant: bir davrga bitta e'lon — ikkita qoralama bir paytda e'lon qilinsa ham faqat bittasi o'tadi."""
    world: World = make_world()
    first, second = two_managers()

    for period in PERIODS:
        one = create_draft(first, [world.j1, world.j2], period=period, title=f"{period}: birinchi qoralama")
        two = create_draft(second, [world.j1], period=period, title=f"{period}: ikkinchi qoralama")
        results = race([(first, one["id"]), (second, two["id"])])

        assert sorted(result["status"] for result in results) == [200, 409], (period, results)
        winner = next(result["body"] for result in results if result["status"] == 200)
        loser_id = two["id"] if winner["id"] == one["id"] else one["id"]
        assert winner["id"] in (one["id"], two["id"]) and winner["status"] == "published"

        assert published_in(period) == [winner["id"]]  # bazada shu davrda bitta e'lon qilingan e'lon
        loser = Campaign.objects.get(pk=loser_id)
        assert (loser.status, loser.version, loser.scoring_snapshot, loser.published_at) == ("draft", 1, None, None)
        assert audit_actions(winner["id"]) == ["campaign.create", "campaign.publish"]
        assert audit_actions(loser_id) == ["campaign.create"]  # rad etilgan e'lon qilish iz qoldirmagan
