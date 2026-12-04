"""Oldingi hisobotdan to'ldirish manbai: `GET /api/submissions/{id}/prefill-source`.

Shu tashkilotning shu shakl kodidagi boshqa e'londagi oxirgi yuborish nusxasi qaytadi; hech narsa yozilmaydi.
"""

from __future__ import annotations

from typing import Any

from rest_framework.test import APIClient

from .utils import (
    World,
    clean_values,
    counts,
    fill_and_submit,
    open_campaign,
    sub_id,
    url_of,
)


def prefill(client: APIClient, pk: int) -> Any:
    return client.get(url_of(pk, "prefill-source"))


def test_oldingi_hisobot_yoq_bolsa_null(district_akm: APIClient, own: int) -> None:
    r = prefill(district_akm, own)
    assert r.status_code == 200, r.content
    assert r.json() == {"source": None}


def test_oxirgi_yuborilgan_hisobot_qiymatlari_qaytadi(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    values = clean_values()
    fill_and_submit(district_akm, own, values)
    later = open_campaign(manager, [world.j1], period="2026-Q1")
    target = sub_id(later, world.tree.kosonsoy, world.j1)
    before = counts()

    r = prefill(district_akm, target)
    assert r.status_code == 200, r.content
    source = r.json()["source"]
    assert source["submissionId"] == str(own)
    assert source["campaignTitle"] == campaign["title"]
    assert source["values"] == values
    assert counts() == before  # hech narsa yozilmaydi


def test_boshqa_tashkilot_hisoboti_manba_bolmaydi(
    manager: APIClient, neighbour_akm: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    fill_and_submit(district_akm, own)
    later = open_campaign(manager, [world.j1], period="2026-Q1")
    chust = sub_id(later, world.tree.chust, world.j1)
    assert prefill(neighbour_akm, chust).json() == {"source": None}


def test_boshqa_tashkilot_hisobotiga_sorov_rad_etiladi(neighbour_akm: APIClient, region_akm: APIClient, own: int) -> None:
    assert prefill(neighbour_akm, own).status_code == 404  # qamrovdan tashqarida
    assert prefill(region_akm, own).status_code == 403  # qamrovda, lekin o'ziniki emas
