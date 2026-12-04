"""Jadval tekshiruvi o'chirilganda (`SystemSettings.validation_enabled = False`) hisobotlar.

Spetsifikatsiya: docs/submissions-spec.md, 17-bo'lim («Belgi o'chirilganda»):
- `validate`: `findings: []`, ball jarimasiz (`score.total == base`), `blockers` 0; bloklovchi xatoli qiymatlar bilan ham
  `canSubmit: true` (boshqa muammo bo'lmasa);
- `submit`: bloklovchi xato yuborishni to'xtatmaydi; qotirilgan `findings` bo'sh, `score` / `frozenScore` jarimasiz;
- o'zgarmaydi: avtosaqlashdagi tuzilma tekshiruvi (noma'lum qator/ustun — 400), holat va e'lon tekshiruvlari, bo'sh shakl
  (`empty`), egalik va qamrov;
- belgi qayta yoqilganda: yuborilmagan hisobotlar yana to'liq tekshiriladi; o'chiq paytda yuborilganlarning qotirilgan
  topilmalari va bali o'zgarmaydi (7-invariant).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.core.models import SystemSettings

from .utils import (
    BLOCK_KEY,
    ERROR_KEY,
    assert_error,
    block_values,
    clean_values,
    close_campaign,
    database_state,
    error_values,
    fetch,
    force,
    patch_values,
    post_submit,
    post_validate,
    save,
    stored,
    submit,
    validate,
    warning_values,
    with_cells,
)

pytestmark = pytest.mark.django_db

EMPTY = "J1: shakl bo'sh — kamida bitta ko'rsatkich kiriting"
ALREADY = "J1: hisobot allaqachon yuborilgan"
CLOSED = "J1: e'lon yopilgan"
ZERO_COUNTS = {"block": 0, "error": 0, "warning": 0, "info": 0}


def set_validation(enabled: bool) -> None:
    SystemSettings.objects.update_or_create(pk=1, defaults={"validation_enabled": enabled})


@pytest.fixture
def off(db: None) -> None:
    set_validation(False)


def codes(body: dict[str, Any]) -> list[str]:
    return [problem["code"] for problem in body["problems"]]


def refused(response: Any) -> list[dict[str, Any]]:
    body = assert_error(response, 409, "invalid_state")
    return body["problems"]


def assert_unpenalised(score: dict[str, Any]) -> None:
    assert score["total"] == score["base"] == 100
    assert score["deductions"] == []
    assert score["blockers"] == 0


# ───────────── validate ─────────────


def test_validate_bloklovchi_qiymatlar_bilan_topilmasiz(off: None, district_akm: APIClient, own: int) -> None:
    save(district_akm, own, with_cells(block_values(), **{"2/g.x": "matn"}))  # 2 ta bloklovchi (yoqilganda)
    body = validate(district_akm, own)
    assert body["findings"] == []
    assert_unpenalised(body["score"])
    assert body["counts"] == ZERO_COUNTS
    assert (body["canSubmit"], body["problems"]) == (True, [])


@pytest.mark.parametrize("make_values", [error_values, warning_values, block_values], ids=["xato", "ogohlantirish", "bloklovchi"])
def test_validate_tanadagi_qiymatlar_ham_topilmasiz(off: None, district_akm: APIClient, own: int, make_values: Any) -> None:
    body = validate(district_akm, own, values=make_values())
    assert body["findings"] == []
    assert_unpenalised(body["score"])
    assert (body["canSubmit"], body["problems"]) == (True, [])


def test_validate_yoqilganda_topilma_beradi_nazorat(district_akm: APIClient, own: int) -> None:
    """Nazorat: belgi yoqilgan (standart) — o'sha qiymatlar topilma beradi."""
    body = validate(district_akm, own, values=block_values())
    assert [f["key"] for f in body["findings"]] == [BLOCK_KEY]
    assert body["canSubmit"] is False


def test_validate_bosh_shakl_baribir_empty(off: None, district_akm: APIClient, own: int) -> None:
    body = validate(district_akm, own)
    assert body["findings"] == []
    assert body["canSubmit"] is False
    assert codes(body) == ["empty"]


# ───────────── submit ─────────────


def test_submit_bloklovchi_xato_bilan_yuboriladi(off: None, district_akm: APIClient, own: int) -> None:
    save(district_akm, own, block_values())
    r = post_submit(district_akm, [own])
    assert r.status_code == 200, r.content
    (body,) = r.json()["results"]
    assert body["status"] == "submitted"
    assert body["findings"] == []
    assert_unpenalised(body["score"])
    assert body["frozenScore"] == 100
    record = stored(own)
    assert (record["status"], record["findings"], record["frozen_score"]) == ("submitted", [], 100)
    assert record["score"]["total"] == 100


def test_submit_xato_va_ogohlantirish_ball_ayirmaydi(off: None, district_akm: APIClient, own: int) -> None:
    save(district_akm, own, with_cells(warning_values(), **{"1/g.x": 9}))  # yoqilganda: −2 −5 = 93
    (body,) = submit(district_akm, own)
    assert body["findings"] == []
    assert_unpenalised(body["score"])
    assert body["frozenScore"] == 100


def test_submit_bosh_shakl_baribir_rad_etiladi(off: None, district_akm: APIClient, own: int) -> None:
    before = database_state()
    assert refused(post_submit(district_akm, [own])) == [{"id": own, "templateCode": "J1", "code": "empty", "message": EMPTY}]
    assert database_state() == before


def test_submit_holat_tekshiruvi_ozgarmaydi(off: None, district_akm: APIClient, own: int) -> None:
    save(district_akm, own, block_values())
    submit(district_akm, own)
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("not_editable", ALREADY)


def test_submit_yopilgan_elon_tekshiruvi_ozgarmaydi(
    off: None, manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    save(district_akm, own, block_values())
    close_campaign(manager, campaign["id"])
    force(own, "draft")  # holat tahrir holatida bo'lsa ham e'lon yopilgan
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("campaign_closed", CLOSED)


# ───────────── avtosaqlash tuzilmasi ─────────────


@pytest.mark.parametrize(
    "values",
    [{"3": {"a": 1}}, {"2": {"z": 1}}, {"2": {"g": 1}}, {"1.d1": {"a": 1}}],
    ids=["nomalum-qator", "nomalum-ustun", "guruh-ustun", "dinamik-yoq"],
)
def test_tuzilma_tekshiruvi_ozgarmaydi(off: None, district_akm: APIClient, own: int, values: dict[str, Any]) -> None:
    before = database_state()
    body = assert_error(patch_values(district_akm, own, values), 400, "validation_error")
    assert "values" in body["errors"]
    assert database_state() == before


def test_egalik_ozgarmaydi(off: None, neighbour_akm: APIClient, own: int) -> None:
    """Qo'shni AKM boshqa tashkilot hisobotiga yoza olmaydi va yubora olmaydi (belgi o'chiq bo'lsa ham)."""
    r = patch_values(neighbour_akm, own, clean_values())
    assert r.status_code in (403, 404)
    assert post_submit(neighbour_akm, [own]).status_code in (403, 404, 409)
    assert stored(own)["status"] != "submitted"


# ───────────── qayta yoqish ─────────────


def test_qayta_yoqilganda_yuborilmaganlar_tekshiriladi_yuborilganlar_qotgan(
    off: None, district_akm: APIClient, neighbour_akm: APIClient, own: int, chust_sub: int
) -> None:
    # o'chiq: Kosonsoy bloklovchi xato bilan yuboradi; Chust bloklovchi va xato qiymatlarni saqlaydi, yubormaydi
    save(district_akm, own, block_values())
    (sent,) = submit(district_akm, own)
    assert (sent["findings"], sent["frozenScore"]) == ([], 100)
    unsent_values = with_cells(block_values(), **{"1/g.x": 9})
    save(neighbour_akm, chust_sub, unsent_values)
    assert validate(neighbour_akm, chust_sub)["canSubmit"] is True
    frozen = stored(own)

    set_validation(True)

    # yuborilmagan — yana to'liq tekshiriladi
    body = validate(neighbour_akm, chust_sub)
    assert sorted(f["key"] for f in body["findings"]) == sorted([BLOCK_KEY, "J1-AUTO-SUM-1@1/g.x"])
    assert body["score"]["total"] == 95
    assert body["canSubmit"] is False
    assert codes(body) == ["blockers"]
    (problem,) = refused(post_submit(neighbour_akm, [chust_sub]))
    assert problem["code"] == "blockers"

    # o'chiq paytda yuborilgan — qotirilgan bo'sh topilmalar va bal o'zgarmaydi
    after = fetch(district_akm, own)
    assert (after["status"], after["findings"], after["frozenScore"]) == ("submitted", [], 100)
    assert after["score"] == sent["score"]
    assert stored(own) == frozen


def test_qayta_yoqilganda_validate_xato_topadi(off: None, district_akm: APIClient, own: int) -> None:
    save(district_akm, own, error_values())
    assert validate(district_akm, own)["findings"] == []
    set_validation(True)
    body = validate(district_akm, own)
    assert [f["key"] for f in body["findings"]] == [ERROR_KEY]
    assert body["score"]["total"] == 95


def test_belgi_darhol_amal_qiladi(district_akm: APIClient, own: int) -> None:
    """Keshlanmaydi: belgi o'zgarsa, keyingi so'rovdan amal qiladi."""
    save(district_akm, own, block_values())
    assert post_validate(district_akm, own).json()["canSubmit"] is False
    set_validation(False)
    assert post_validate(district_akm, own).json()["canSubmit"] is True
    set_validation(True)
    assert post_validate(district_akm, own).json()["canSubmit"] is False
