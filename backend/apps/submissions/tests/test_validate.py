"""Saqlamasdan tekshirish: `POST /api/submissions/<id>/validate`.

Spetsifikatsiya: docs/submissions-spec.md — 4.4 (tana ixtiyoriy; bazadagi yoki berilgan qiymatlar; hech narsa saqlanmaydi;
javob tuzilmasi; `justifications[].state`; `problems` — har bir tekshiruv alohida; `canSubmit`), 5-bo'lim (muammo kodlari va
matnlari, «yuborishni to'xtatadigan» topilma), 3-bo'lim (o'qish qamrovi), 11-bo'lim (`validate` auditga yozilmaydi).

Kutilgan topilma va ballar dvigatelning o'zidan (`engine.validate`, `engine.template_score`) olinadi — natija aynan bir xil
bo'lishi shart (6-bo'lim). Asoslash holatlari (`state`) — `test_justifications.py` da, kontekst — `test_scoring_and_context.py` da.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

import engine

from .utils import (
    BLOCK_KEY,
    DAY,
    EMPTY_KEY,
    ERROR_KEY,
    FILL_KEYS,
    MISSING_ID,
    SCORE_KEYS,
    STATUSES,
    TASHKENT,
    VALIDATE_KEYS,
    WARNING_KEY,
    ZERO_COUNTS,
    World,
    assert_error,
    block_values,
    change_settings,
    clean_values,
    close_campaign,
    database_state,
    dynamic_form,
    error_values,
    extra_row,
    fetch,
    fill_and_submit,
    force,
    form,
    get_settings,
    iso,
    justify,
    only,
    open_campaign,
    oracle,
    post_validate,
    save,
    schedule_open,
    stored,
    sub_id,
    validate,
    warning_values,
    with_cells,
)

pytestmark = pytest.mark.django_db

EMPTY_MESSAGE = "J1: shakl bo'sh — kamida bitta ko'rsatkich kiriting"


def codes(body: dict[str, Any]) -> list[str]:
    return [problem["code"] for problem in body["problems"]]


def messages(body: dict[str, Any]) -> list[str]:
    return [problem["message"] for problem in body["problems"]]


def keys(body: dict[str, Any]) -> list[str]:
    return [finding["key"] for finding in body["findings"]]


# ───────────── javob tuzilmasi ─────────────


def test_tekshiruv_natijasi_tuzilmasi(district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    save(district_akm, own, clean_values())
    r = post_validate(district_akm, own)
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == VALIDATE_KEYS
    assert (body["submissionId"], body["status"], body["templateCode"]) == (own, "draft", "J1")
    assert body["findings"] == []
    assert set(body["score"]) == SCORE_KEYS
    assert body["score"] == {"base": 100, "deductions": [], "emptyRequired": {"count": 0, "penalty": 0}, "blockers": 0, "total": 100}
    assert body["impacts"] == {"byKey": {}, "bySeverity": ZERO_COUNTS}
    assert body["counts"] == ZERO_COUNTS
    assert body["ruleErrors"] == []
    assert set(body["fill"]) == FILL_KEYS | {"firstCell", "share"}
    assert body["fill"] == {"rows": 4, "filledRows": 4, "cells": 12, "filledCells": 12, "firstCell": {"row": "1", "col": "a"}, "share": 1}
    assert body["justifications"] == []
    assert (body["canSubmit"], body["problems"]) == (True, [])
    assert body["engine"] == {"version": engine.__version__}


def test_tanasiz_sorov_ham_ishlaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, error_values())
    r = district_akm.post(f"/api/submissions/{own}/validate")
    assert r.status_code == 200, r.content
    assert keys(r.json()) == [ERROR_KEY]


def test_fill_share_qatorlar_boyicha_ulush(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": 5}})
    fill = validate(district_akm, own)["fill"]
    assert (fill["rows"], fill["filledRows"], fill["cells"], fill["filledCells"]) == (4, 1, 12, 1)
    assert fill["share"] == 0.25
    assert fill["firstCell"] == {"row": "1", "col": "a"}


# ───────────── topilmalar va ball — dvigatelniki bilan aynan bir xil ─────────────


@pytest.mark.parametrize(
    ("make_values", "expected_keys", "total"),
    [
        (clean_values, [], 100),
        (error_values, [ERROR_KEY], 95),
        (warning_values, [WARNING_KEY], 98),
        (block_values, [BLOCK_KEY], 100),
        (dict, [EMPTY_KEY], 0),
    ],
    ids=["toza", "xato", "ogohlantirish", "bloklovchi", "bosh"],
)
def test_topilmalar_va_ball_dvigatel_natijasi_bilan_aynan_teng(
    district_akm: APIClient, world: World, campaign: dict[str, Any], own: int, make_values: Any, expected_keys: list[str], total: int
) -> None:
    values = make_values()
    body = validate(district_akm, own, values=values)
    findings, score = oracle(world.j1, values, campaign["scoringSnapshot"])
    assert body["findings"] == findings
    assert body["score"] == score
    assert keys(body) == expected_keys
    assert body["score"]["total"] == total
    impacts = engine.score_impacts(findings, campaign["scoringSnapshot"], [])
    assert body["impacts"] == {"byKey": impacts["byKey"], "bySeverity": impacts["bySeverity"]}


def test_counts_jiddiylik_boyicha(district_akm: APIClient, own: int) -> None:
    values = with_cells(warning_values(), **{"1/g.x": 9, "1/g.y": 9, "2/g.x": "matn"})
    body = validate(district_akm, own, values=values)
    assert body["counts"] == {"block": 1, "error": 2, "warning": 1, "info": 0}
    assert sorted(f["severity"] for f in body["findings"]) == ["block", "error", "error", "warning"]
    assert body["score"]["total"] == 100 - 5 - 5 - 2
    assert body["score"]["blockers"] == 1


def test_topilma_kaliti_rule_id_va_where_dan(district_akm: APIClient, own: int) -> None:
    (finding,) = validate(district_akm, own, values=warning_values())["findings"]
    assert finding["key"] == f"{finding['ruleId']}@{finding['where']}" == WARNING_KEY
    assert (finding["ruleId"], finding["severity"], finding["penalty"], finding["templateCode"]) == ("J1-R01", "warning", 2, "J1")
    assert finding["stamp"]


# ───────────── bazadagi yoki berilgan qiymatlar ─────────────


def test_values_berilmasa_saqlangan_qiymatlar_tekshiriladi(district_akm: APIClient, own: int) -> None:
    assert keys(validate(district_akm, own)) == [EMPTY_KEY]  # hali hech narsa saqlanmagan
    save(district_akm, own, error_values())
    assert keys(validate(district_akm, own)) == [ERROR_KEY]


def test_values_berilsa_ular_tekshiriladi_lekin_saqlanmaydi(district_akm: APIClient, own: int) -> None:
    saved = save(district_akm, own, error_values())
    before = database_state()

    body = validate(district_akm, own, values=clean_values())
    assert (body["findings"], body["canSubmit"]) == ([], True)
    body = validate(district_akm, own, values=block_values())
    assert keys(body) == [BLOCK_KEY]

    assert database_state() == before  # hech narsa saqlanmagan, audit yozilmagan
    assert fetch(district_akm, own) == saved
    assert keys(validate(district_akm, own)) == [ERROR_KEY]  # bazadagi qiymatlar avvalgidek


def test_boshlanmagan_hisobotni_tekshirish_uni_qoralama_qilmaydi(district_akm: APIClient, own: int) -> None:
    before = database_state()
    validate(district_akm, own, values=clean_values())
    assert database_state() == before
    assert (stored(own)["status"], stored(own)["version"], stored(own)["values"]) == ("not_started", 1, {})


def test_validate_qotirilgan_natijaga_tegmaydi(district_akm: APIClient, own: int) -> None:
    """`findings` / `score` — oxirgi yuborishda qotirilgani; jonli natija — faqat `validate` javobida."""
    submitted = fill_and_submit(district_akm, own, error_values())
    force(own, "returned", return_count=1)
    save(district_akm, own, clean_values())
    live = validate(district_akm, own)
    assert (live["findings"], live["score"]["total"]) == ([], 100)
    after = fetch(district_akm, own)
    assert (after["findings"], after["frozenScore"]) == (submitted["findings"], 95)


def test_dynamic_rows_tanada_berilsa_shular_bilan_tekshiriladi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    template = dynamic_form()
    campaign = open_campaign(manager, [template], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, template)
    before = database_state()

    body = validate(district_akm, pk, values={"1.d1": {"a": 3}}, dynamicRows={"1": [extra_row()]})
    assert (body["findings"], body["canSubmit"]) == ([], True)
    assert (body["fill"]["rows"], body["fill"]["filledRows"]) == (3, 1)

    # `dynamicRows` berilmasa — bazadagi (bo'sh): dinamik qator kodi noma'lum
    error = assert_error(post_validate(district_akm, pk, {"values": {"1.d1": {"a": 3}}}), 400, "validation_error")
    assert "values" in error["errors"]
    assert database_state() == before


# ───────────── tana: 400 ─────────────


@pytest.mark.parametrize(
    ("body", "key"),
    [
        ({"values": []}, "values"),
        ({"values": {"2": {"a": True}}}, "values"),
        ({"values": {"404": {"a": 1}}}, "values"),
        ({"values": {"2": {"z": 1}}}, "values"),
        ({"values": {"2": {"a": {"a": 1}}}}, "values"),
        ({"dynamicRows": {"1": [{"code": "1.d1", "label": "Ruxsat yo'q"}]}}, "dynamicRows"),
        ({"dynamicRows": []}, "dynamicRows"),
        ({"include": ["hammasi"]}, "include"),
        ({"include": "resolved"}, "include"),
    ],
    ids=[
        "massiv",
        "mantiqiy",
        "nomalum-qator",
        "nomalum-ustun",
        "yarim-juftlik",
        "ruxsatsiz-dinamik",
        "dinamik-massiv",
        "include",
        "include-matn",
    ],
)
def test_notogri_tana_400(district_akm: APIClient, own: int, body: dict[str, Any], key: str) -> None:
    """Tuzilma 4.3 dagi kabi tekshiriladi."""
    before = database_state()
    error = assert_error(post_validate(district_akm, own, body), 400, "validation_error")
    assert key in error["errors"]
    assert database_state() == before


@pytest.mark.parametrize("extra", [{"version": 1}, {"confirm": True}, {"settings": {}}, {"justifications": []}, {"nomalum": 1}])
def test_nomalum_kalit_400(district_akm: APIClient, own: int, extra: dict[str, Any]) -> None:
    assert_error(post_validate(district_akm, own, {"values": clean_values(), **extra}), 400, "validation_error")


# ───────────── include ─────────────


def test_include_resolved_va_pyramid(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    plain = validate(district_akm, own)
    assert "resolved" not in plain and "pyramid" not in plain

    resolved = validate(district_akm, own, include=["resolved"])
    assert set(resolved) == VALIDATE_KEYS | {"resolved"}
    assert resolved["resolved"]["2"]["a"] == 5

    both = validate(district_akm, own, include=["resolved", "pyramid"])
    assert set(both) == VALIDATE_KEYS | {"resolved", "pyramid"}
    assert {key: both[key] for key in VALIDATE_KEYS} == plain


# ───────────── istalgan holatda, qamrovdagi har kimga ─────────────


@pytest.mark.parametrize("status", STATUSES)
def test_istalgan_holatdagi_hisobot_tekshiriladi(district_akm: APIClient, own: int, status: str) -> None:
    save(district_akm, own, error_values())
    force(own, status)
    before = database_state()
    body = validate(district_akm, own)
    assert body["status"] == status
    assert keys(body) == [ERROR_KEY]
    assert database_state() == before


def test_qamrovdagi_barcha_rollar_tekshira_oladi(
    manager: APIClient, leader: APIClient, region_akm: APIClient, district_akm: APIClient, own: int
) -> None:
    save(district_akm, own, warning_values())
    expected = validate(district_akm, own)
    before = database_state()
    for client in (region_akm, manager, leader):
        assert validate(client, own) == expected
        assert keys(validate(client, own, values=error_values())) == [ERROR_KEY]
    assert database_state() == before


def test_qamrovdan_tashqarida_404(
    neighbour_akm: APIClient, other_region_akm: APIClient, orgless_akm: APIClient, manager: APIClient, own: int
) -> None:
    for client in (neighbour_akm, other_region_akm, orgless_akm):
        assert_error(post_validate(client, own, {"values": clean_values()}), 404, "not_found")
    assert_error(post_validate(manager, MISSING_ID), 404, "not_found")


def test_kirmagan_mijoz_401(anonymous: APIClient, own: int) -> None:
    assert_error(post_validate(anonymous, own), 401, "not_authenticated")


# ───────────── problems / canSubmit ─────────────


def test_toza_qoralamani_yuborish_mumkin(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    body = validate(district_akm, own)
    assert (body["canSubmit"], body["problems"]) == (True, [])


def test_bosh_shakl_muammosi(district_akm: APIClient, own: int) -> None:
    """Butunlay bo'sh shaklda (boshqa bloklovchi topilma bo'lmasa) — faqat `empty` (16-bo'lim)."""
    body = validate(district_akm, own)
    assert body["canSubmit"] is False
    assert body["counts"]["block"] == 1  # `not_empty` topilmasining o'zi — `blockers` soniga kirmaydi
    assert codes(body) == ["empty"]
    assert messages(body) == [EMPTY_MESSAGE]
    assert all({"code", "message"} <= set(problem) for problem in body["problems"])


def test_bosh_shakl_va_boshqa_bloklovchi_birga_chiqadi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """`empty` va `blockers` mustaqil: kiritiladigan katak to'ldirilmagan, lekin hisoblanadigan katakda matn (bloklovchi) bor.
    `blockers` dagi N — `not_empty` topilmasidan TASHQARI."""
    columns = [{"key": "a", "label": "A"}, {"key": "s", "label": "Jami", "computed": "a * 2"}]
    template = form("M1", ["district"], columns=columns, rows=[{"code": "1", "label": "Bir"}, {"code": "2", "label": "Ikki"}])
    campaign = open_campaign(manager, [template], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, template)

    values = {"1": {"s": "matn"}}
    found, _ = oracle(template, values, campaign["scoringSnapshot"], "2026-Q1")
    assert sorted(finding["key"] for finding in found) == ["M1-G-EMPTY@*", "M1-G-NUM@1/s"]

    body = validate(district_akm, pk, values=values)
    assert body["findings"] == found
    assert body["counts"]["block"] == 2
    assert codes(body) == ["empty", "blockers"]
    assert messages(body) == ["M1: shakl bo'sh — kamida bitta ko'rsatkich kiriting", "M1: bloklovchi xatolar tuzatilmagan (1 ta)"]


def test_bloklovchi_topilma_muammosi_soni_bilan(district_akm: APIClient, own: int) -> None:
    body = validate(district_akm, own, values=block_values())
    assert body["canSubmit"] is False
    assert codes(body) == ["blockers"]
    assert messages(body) == ["J1: bloklovchi xatolar tuzatilmagan (1 ta)"]

    two = validate(district_akm, own, values=with_cells(block_values(), **{"2/g.x": "matn"}))
    assert two["counts"]["block"] == 2
    assert messages(two) == ["J1: bloklovchi xatolar tuzatilmagan (2 ta)"]


def test_xato_va_ogohlantirish_yuborishni_toxtatmaydi(district_akm: APIClient, own: int) -> None:
    """`error` va `warning` ball ayiradi, lekin yuborishga to'sqinlik qilmaydi."""
    body = validate(district_akm, own, values=with_cells(warning_values(), **{"1/g.x": 9}))
    assert body["counts"] == {"block": 0, "error": 1, "warning": 1, "info": 0}
    assert (body["canSubmit"], body["problems"]) == (True, [])


def test_muammolar_berilgan_qiymatlar_boyicha(district_akm: APIClient, own: int) -> None:
    assert validate(district_akm, own, values=clean_values())["canSubmit"] is True  # bazada bo'sh, tanada to'liq
    save(district_akm, own, clean_values())
    assert codes(validate(district_akm, own, values={})) == ["empty"]  # bazada to'liq, tanada bo'sh


@pytest.mark.parametrize("status", ["submitted", "in_review", "accepted"])
def test_yuborilgan_hisobot_muammosi(district_akm: APIClient, own: int, status: str) -> None:
    save(district_akm, own, clean_values())
    force(own, status)
    body = validate(district_akm, own)
    assert body["canSubmit"] is False
    assert body["problems"][0]["code"] == "not_editable"
    assert body["problems"][0]["message"] == "J1: hisobot allaqachon yuborilgan"
    assert codes(body) == ["not_editable"]


def test_yopilgan_elon_va_muddati_otgan_hisobot_muammolari_alohida(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    """To'rtta tekshiruv mustaqil va shu tartibda (16-bo'lim): holat, e'lon, (bo'shlik,) bloklovchilar."""
    save(district_akm, own, block_values())
    close_campaign(manager, campaign["id"])
    body = validate(district_akm, own)
    assert body["status"] == "missed"
    assert body["canSubmit"] is False
    assert codes(body) == ["not_editable", "campaign_closed", "blockers"]
    assert messages(body) == ["J1: hisobot muddati o'tgan", "J1: e'lon yopilgan", "J1: bloklovchi xatolar tuzatilmagan (1 ta)"]


def test_yopilgan_elon_muammosi(manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    save(district_akm, own, clean_values())
    close_campaign(manager, campaign["id"])
    force(own, "draft")  # holat tahrir holatida bo'lsa ham e'lon yopilgan
    body = validate(district_akm, own)
    assert codes(body) == ["campaign_closed"]
    assert messages(body) == ["J1: e'lon yopilgan"]
    assert body["canSubmit"] is False


@pytest.mark.parametrize(
    ("opens_at", "shown"),
    [
        (datetime(2031, 3, 5, 9, 30, tzinfo=TASHKENT), "05.03.2031 09:30"),
        ("2031-03-05T22:30:00+00:00", "06.03.2031 03:30"),  # boshqa zonada berilgan — Toshkent vaqtida ko'rsatiladi
    ],
    ids=["toshkent", "utc"],
)
def test_hali_ochilmagan_elon_muammosi(manager: APIClient, district_akm: APIClient, world: World, opens_at: Any, shown: str) -> None:
    opens = opens_at if isinstance(opens_at, str) else iso(opens_at)
    campaign = open_campaign(manager, [world.j1], opensAt=opens, deadline="2031-04-01T18:00:00+05:00")
    schedule_open(campaign, opens)  # eski (rejalashtirilgan) e'lon — API endi darhol ochadi
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    save(district_akm, own, clean_values())
    body = validate(district_akm, own)
    assert body["canSubmit"] is False
    assert codes(body) == ["campaign_not_open"]
    assert messages(body) == [f"J1: e'lon hali ochilmagan — {shown} dan boshlab yuborish mumkin"]


def test_muddat_otgan_lekin_elon_ochiq_bolsa_muammo_yoq(manager: APIClient, district_akm: APIClient, world: World) -> None:
    now = timezone.now().replace(microsecond=0)
    campaign = open_campaign(manager, [world.j1], opensAt=iso(now - 20 * DAY), deadline=iso(now - 2 * DAY))
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    save(district_akm, own, clean_values())
    assert validate(district_akm, own)["canSubmit"] is True


def test_boshqa_shakl_kodi_xabarda(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    body = validate(region_akm, j2)
    assert body["templateCode"] == "J2"
    assert messages(body) == ["J2: shakl bo'sh — kamida bitta ko'rsatkich kiriting"]


# ───────────── sozlamalar — e'lonning `scoringSnapshot` i ─────────────


def test_blocks_submit_bayrogi_elon_sozlamalaridan(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """`blocksSubmit: true` qilingan jiddiylik ham yuborishni to'xtatadi (bayroq berilmagan bo'lsa — faqat `block`)."""
    severity = get_settings(manager)["severity"]
    change_settings(manager, severity={**severity, "error": {**severity["error"], "blocksSubmit": True}})
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)

    body = validate(district_akm, own, values=error_values())
    assert body["counts"] == {"block": 0, "error": 1, "warning": 0, "info": 0}
    assert body["canSubmit"] is False
    assert messages(body) == ["J1: bloklovchi xatolar tuzatilmagan (1 ta)"]
    assert validate(district_akm, own, values=warning_values())["canSubmit"] is True


def test_validate_elon_qilingan_paytdagi_sozlamalar_bilan_baholaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """18-invariant: e'londan keyin global sozlamalar o'zgarsa ham — `scoringSnapshot` bo'yicha."""
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    severity = get_settings(manager)["severity"]
    change_settings(manager, severity={**severity, "error": {**severity["error"], "penalty": 9, "blocksSubmit": True}})

    body = validate(district_akm, own, values=error_values())
    assert body["score"]["total"] == 95  # 9 emas, e'lon paytidagi 5
    assert body["findings"][0]["penalty"] == 5
    assert body["canSubmit"] is True


# ───────────── asoslashlar ro'yxati ─────────────


def test_amaldagi_asoslashlar_holati_korsatiladi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    created = justify(district_akm, own, WARNING_KEY)
    body = validate(district_akm, own)
    assert body["justifications"] == [{"id": created["id"], "findingKey": WARNING_KEY, "status": "pending", "state": "pending"}]
