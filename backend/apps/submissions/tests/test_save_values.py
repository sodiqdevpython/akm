"""Avtosaqlash: `PATCH /api/submissions/<id>/values`.

Spetsifikatsiya: docs/submissions-spec.md — 4.3 (tana, `409 invalid_state`, `400`, `409 conflict`, muvaffaqiyat qoidalari,
audit), 3-bo'lim (tekshiruv tartibi: holat → tana → `version`), 2.1 (`fill`, `version`), 2.3 (hodisa), 1-bo'lim (qiymatlar
jadvali, dinamik qatorlar), 14-bo'lim (1- va 5-qarorlar), 12-bo'lim (1-, 26-invariantlar).

Egalik va rollar bo'yicha rad etishlar — `test_permissions_and_audit.py` da.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from .utils import (
    DAY,
    EVENT_KEYS,
    LOCKED,
    SUBMISSION_KEYS,
    SUBMISSION_TYPE,
    World,
    assert_error,
    audit_actions,
    clean_values,
    close_campaign,
    counts,
    database_state,
    dynamic_form,
    error_values,
    event_pairs,
    extra_row,
    fetch,
    fill_and_submit,
    force,
    form,
    iso,
    only,
    open_campaign,
    parse_time,
    patch_values,
    person,
    row,
    save,
    stored,
    sub_id,
    submission_audit,
    url_of,
    with_cells,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def dynamic(manager: APIClient, world: World) -> int:
    """Kosonsoy AKMning dinamik qatorli shakl (Y1) bo'yicha hisoboti (id)."""
    template = dynamic_form()
    campaign = open_campaign(manager, [template], period="2026-Q1", audience=only(world.tree.kosonsoy))
    return sub_id(campaign, world.tree.kosonsoy, template)


# ───────────── muvaffaqiyat ─────────────


def test_birinchi_saqlash_qiymatlarni_yozadi_va_qoralamaga_otkazadi(district_akm: APIClient, own: int) -> None:
    r = patch_values(district_akm, own, clean_values(), version=1)
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == SUBMISSION_KEYS
    assert (body["id"], body["status"], body["version"]) == (own, "draft", 2)
    assert body["values"] == clean_values()
    assert body["dynamicRows"] == {}
    assert body["editable"] is True
    assert body == fetch(district_akm, own)

    record = stored(own)
    assert (record["status"], record["version"], record["values"]) == ("draft", 2, clean_values())


def test_birinchi_saqlash_not_started_draft_hodisasini_qoldiradi(district_akm: APIClient, own: int) -> None:
    body = save(district_akm, own, clean_values())
    (event,) = body["history"]
    assert set(event) == EVENT_KEYS
    assert (event["from"], event["to"]) == ("not_started", "draft")
    assert (event["by"], event["byRole"]) == (person("kosonsoy"), "akm")
    assert (event["note"], event["cells"], event["score"]) == (None, [], None)
    # bitta amal ichidagi vaqtlar millisoniyagacha teng bo'lishi kafolatlanmaydi (16-bo'lim «Vaqtlar»)
    assert abs((parse_time(event["at"]) - parse_time(body["updatedAt"])).total_seconds()) <= 5
    assert event_pairs(own) == [("not_started", "draft")]


def test_qoralama_keyingi_saqlashlarda_qoralamaligicha_qoladi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": 5}})
    body = save(district_akm, own, {"2": {"a": 6}})
    assert (body["status"], body["version"]) == ("draft", 3)
    body = save(district_akm, own, {"2": {"a": 7}})
    assert (body["status"], body["version"]) == ("draft", 4)
    assert event_pairs(own) == [("not_started", "draft")]  # yangi hodisa yo'q


def test_qaytarilgan_hisobot_saqlanganda_qaytarilganligicha_qoladi(district_akm: APIClient, own: int) -> None:
    """Qaytarilgan hisobot qayta yuborilguncha `returned` bo'lib qoladi."""
    fill_and_submit(district_akm, own)
    force(own, "returned", return_count=1)
    version = stored(own)["version"]
    events = event_pairs(own)

    body = save(district_akm, own, with_cells(None, **{"2/a": 6}))
    assert (body["status"], body["version"], body["returnCount"]) == ("returned", version + 1, 1)
    assert body["values"]["2"]["a"] == 6
    assert event_pairs(own) == events  # holat o'zgarmagan — hodisa yo'q
    assert "submission.start" not in audit_actions(own)[-1:]


def test_values_toliq_almashtiriladi_qoshib_qoyilmaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": 5, "g.x": 1}, "1.1": {"a": 3}})
    body = save(district_akm, own, {"1.2": {"g.y": 8}})
    assert body["values"] == {"1.2": {"g.y": 8}}
    assert stored(own)["values"] == {"1.2": {"g.y": 8}}


def test_version_aynan_bittaga_oshadi_va_updated_at_yangilanadi(district_akm: APIClient, own: int) -> None:
    before = fetch(district_akm, own)
    body = save(district_akm, own, {"2": {"a": 5}})
    assert body["version"] == before["version"] + 1
    assert parse_time(body["updatedAt"]) >= parse_time(before["updatedAt"])
    assert body["createdAt"] == before["createdAt"]


def test_boshqa_hisobotlar_ozgarmaydi(district_akm: APIClient, own: int, chust_sub: int, region_sub: int) -> None:
    others = {pk: stored(pk) for pk in (chust_sub, region_sub)}
    save(district_akm, own, clean_values())
    assert {pk: stored(pk) for pk in (chust_sub, region_sub)} == others


def test_elon_hali_ochilmagan_bolsa_ham_saqlash_mumkin(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """`opensAt` kelajakda: faqat yuborish to'xtatiladi, to'ldirishni boshlash mumkin."""
    now = timezone.now().replace(microsecond=0)
    campaign = open_campaign(manager, [world.j1], opensAt=iso(now + 3 * DAY), deadline=iso(now + 20 * DAY))
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    body = save(district_akm, own, clean_values())
    assert (body["status"], body["values"]) == ("draft", clean_values())


def test_muddat_otgan_lekin_elon_yopilmagan_bolsa_saqlash_mumkin(manager: APIClient, district_akm: APIClient, world: World) -> None:
    now = timezone.now().replace(microsecond=0)
    campaign = open_campaign(manager, [world.j1], opensAt=iso(now - 20 * DAY), deadline=iso(now - 2 * DAY))
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    assert save(district_akm, own, clean_values())["status"] == "draft"


# ───────────── fill ─────────────


def test_fill_har_saqlashda_qayta_hisoblanadi(district_akm: APIClient, own: int) -> None:
    body = save(district_akm, own, {"2": {"a": 5}})
    assert body["fill"] == {"rows": 4, "filledRows": 1, "cells": 12, "filledCells": 1}
    body = save(district_akm, own, clean_values())
    assert body["fill"] == {"rows": 4, "filledRows": 4, "cells": 12, "filledCells": 12}
    body = save(district_akm, own, {"1.1": {"a": 1, "g.x": 2}})
    assert body["fill"] == {"rows": 4, "filledRows": 1, "cells": 12, "filledCells": 2}
    assert stored(own)["fill"] == body["fill"]


def test_fill_nol_va_na_kiritilgan_bosh_satr_va_null_kiritilmagan(district_akm: APIClient, own: int) -> None:
    """`engine.fill_stats`: 0 va "NA" — kiritilgan qiymat; bo'sh satr va `null` — yo'q."""
    body = save(district_akm, own, {"1.1": {"a": 0}, "1.2": {"a": "NA"}, "2": {"a": "", "g.x": None, "g.y": "   "}})
    assert body["fill"] == {"rows": 4, "filledRows": 2, "cells": 12, "filledCells": 2}


# ───────────── o'zgarishsiz saqlash ─────────────


def test_ozgarishsiz_saqlash_boshlanmagan_hisobotni_qoralama_qilmaydi(district_akm: APIClient, own: int) -> None:
    """14-bo'lim 5-qaror: bazadagi bilan bir xil qiymat (`{}`) — holat `not_started` bo'lib qoladi."""
    before = database_state()
    r = patch_values(district_akm, own, {}, version=1)
    assert r.status_code == 200, r.content
    body = r.json()
    assert (body["status"], body["version"], body["history"]) == ("not_started", 1, [])
    assert database_state() == before  # hodisa ham, audit ham yozilmagan


def test_ozgarishsiz_saqlash_version_oshirmaydi_va_iz_qoldirmaydi(district_akm: APIClient, own: int) -> None:
    saved = save(district_akm, own, clean_values())
    before = database_state()
    again = save(district_akm, own, clean_values())
    assert again == saved
    assert database_state() == before
    assert audit_actions(own) == ["submission.save", "submission.start"] or audit_actions(own) == ["submission.start", "submission.save"]


def test_ozgarishsiz_saqlash_dinamik_qatorlar_bilan(district_akm: APIClient, dynamic: int) -> None:
    saved = save(district_akm, dynamic, {"1.d1": {"a": 3}}, dynamicRows={"1": [extra_row()]})
    before = database_state()
    assert save(district_akm, dynamic, {"1.d1": {"a": 3}}, dynamicRows={"1": [extra_row()]}) == saved
    assert save(district_akm, dynamic, {"1.d1": {"a": 3}}) == saved  # `dynamicRows` yuborilmagan — o'zgarmagan
    assert database_state() == before


def test_faqat_dinamik_qatorlar_ozgarsa_ham_bu_ozgarish(district_akm: APIClient, dynamic: int) -> None:
    body = save(district_akm, dynamic, {}, dynamicRows={"1": [extra_row()]})
    assert (body["status"], body["version"]) == ("draft", 2)
    assert body["dynamicRows"] == {"1": [extra_row()]}


# ───────────── dinamik qatorlar ─────────────


def test_dynamic_rows_yuborilmasa_ozgarmaydi_yuborilsa_toliq_almashtiriladi(district_akm: APIClient, dynamic: int) -> None:
    first = save(district_akm, dynamic, {"1.d1": {"a": 3}}, dynamicRows={"1": [extra_row("1.d1"), extra_row("1.d2", "Ikkinchi")]})
    assert first["dynamicRows"] == {"1": [extra_row("1.d1"), extra_row("1.d2", "Ikkinchi")]}

    second = save(district_akm, dynamic, {"1.d1": {"a": 4}})  # `dynamicRows` yo'q
    assert second["dynamicRows"] == first["dynamicRows"]
    assert second["values"] == {"1.d1": {"a": 4}}

    third = save(district_akm, dynamic, {"1.d3": {"a": 1}}, dynamicRows={"1": [extra_row("1.d3", "Uchinchi")]})
    assert third["dynamicRows"] == {"1": [extra_row("1.d3", "Uchinchi")]}
    assert stored(dynamic)["dynamic_rows"] == {"1": [extra_row("1.d3", "Uchinchi")]}

    fourth = save(district_akm, dynamic, {}, dynamicRows={})
    assert (fourth["dynamicRows"], fourth["values"]) == ({}, {})


def test_dinamik_qator_fill_ga_kiradi(district_akm: APIClient, dynamic: int) -> None:
    assert fetch(district_akm, dynamic)["fill"] == {"rows": 2, "filledRows": 0, "cells": 6, "filledCells": 0}
    body = save(district_akm, dynamic, {"1.d1": {"a": 3}}, dynamicRows={"1": [extra_row()]})
    assert body["fill"] == {"rows": 3, "filledRows": 1, "cells": 9, "filledCells": 1}


def test_avval_saqlangan_dinamik_qator_kodi_keyingi_saqlashda_malum(district_akm: APIClient, dynamic: int) -> None:
    save(district_akm, dynamic, {}, dynamicRows={"1": [extra_row("1.d1")]})
    assert save(district_akm, dynamic, {"1.d1": {"g.x": 9}})["values"] == {"1.d1": {"g.x": 9}}
    # dinamik qator olib tashlansa — uning kodi yana noma'lum
    body = assert_error(patch_values(district_akm, dynamic, {"1.d1": {"g.x": 9}}, dynamicRows={}), 400, "validation_error")
    assert "values" in body["errors"]


def test_dynamic_list_shaklda_root_ostiga_qator_qoshiladi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    listing_form = form("L1", ["district"], kind="dynamic_list", rows=[])
    campaign = open_campaign(manager, [listing_form], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, listing_form)
    body = save(district_akm, pk, {"r1": {"a": 3}}, dynamicRows={"__root__": [extra_row("r1", "Birinchi yozuv")]})
    assert body["dynamicRows"] == {"__root__": [extra_row("r1", "Birinchi yozuv")]}
    assert body["fill"] == {"rows": 1, "filledRows": 1, "cells": 3, "filledCells": 1}


@pytest.mark.parametrize(
    "dynamic_rows",
    [
        {"2": [{"code": "2.d1", "label": "Ruxsat yo'q"}]},  # `allowDynamicRows` yo'q qator
        {"404": [{"code": "404.d1", "label": "Ota yo'q"}]},  # shablonda bunday qator yo'q
        {"__root__": [{"code": "r1", "label": "Ildiz"}]},  # `dynamic_list` emas
        {"1": [{"label": "Kodsiz"}]},  # `code` yo'q
        {"1": [{"code": "", "label": "Bo'sh kod"}]},
        {"1": ["1.d1"]},  # tugun obyekt emas
        {"1": {"code": "1.d1"}},  # ro'yxat emas
        {"1": [{"code": "2", "label": "Shablondagi kod"}]},  # shablondagi qator kodi bilan takror
        {"1": [{"code": "1", "label": "Otaning kodi"}]},
        {"1": [{"code": "1.d1", "label": "Bir"}, {"code": "1.d1", "label": "Yana bir"}]},  # o'zaro takror
        [],
        "1.d1",
    ],
    ids=[
        "ruxsatsiz-ota",
        "nomalum-ota",
        "root-oddiy-shaklda",
        "kodsiz",
        "bosh-kod",
        "tugun-matn",
        "royxat-emas",
        "shablon-kodi",
        "ota-kodi",
        "takror",
        "massiv",
        "matn",
    ],
)
def test_notogri_dynamic_rows_400(district_akm: APIClient, dynamic: int, dynamic_rows: Any) -> None:
    before = database_state()
    body = assert_error(patch_values(district_akm, dynamic, {}, dynamicRows=dynamic_rows), 400, "validation_error")
    assert "dynamicRows" in body["errors"]
    assert database_state() == before


def test_dinamik_qatorlar_500_tadan_oshmaydi(district_akm: APIClient, dynamic: int) -> None:
    def rows(count: int) -> dict[str, Any]:
        return {"1": [extra_row(f"1.d{index}", f"Qator {index}") for index in range(count)]}

    before = database_state()
    body = assert_error(patch_values(district_akm, dynamic, {}, dynamicRows=rows(501)), 400, "validation_error")
    assert "dynamicRows" in body["errors"]
    assert database_state() == before

    assert len(save(district_akm, dynamic, {}, dynamicRows=rows(500))["dynamicRows"]["1"]) == 500


def test_oddiy_shaklda_dynamic_rows_rad_etiladi(district_akm: APIClient, own: int) -> None:
    """J1 da `allowDynamicRows` qator yo'q."""
    body = assert_error(patch_values(district_akm, own, {}, dynamicRows={"1": [extra_row()]}), 400, "validation_error")
    assert "dynamicRows" in body["errors"]
    assert save(district_akm, own, {"2": {"a": 1}}, dynamicRows={})["dynamicRows"] == {}  # bo'sh obyekt — mumkin


# ───────────── tana: 400 ─────────────


def test_version_majburiy(district_akm: APIClient, own: int) -> None:
    before = database_state()
    body = assert_error(district_akm.patch(url_of(own, "values"), {"values": clean_values()}, format="json"), 400, "validation_error")
    assert "version" in body["errors"]
    assert database_state() == before


def test_values_majburiy(district_akm: APIClient, own: int) -> None:
    before = database_state()
    body = assert_error(district_akm.patch(url_of(own, "values"), {"version": 1}, format="json"), 400, "validation_error")
    assert "values" in body["errors"]
    body = assert_error(district_akm.patch(url_of(own, "values"), {}, format="json"), 400, "validation_error")
    assert {"values", "version"} <= set(body["errors"])
    assert database_state() == before


@pytest.mark.parametrize("version", ["1", "bir", True, None, 1.5, [1], {"n": 1}])
def test_version_son_bolishi_kerak(district_akm: APIClient, own: int, version: Any) -> None:
    before = database_state()
    r = district_akm.patch(url_of(own, "values"), {"version": version, "values": clean_values()}, format="json")
    body = assert_error(r, 400, "validation_error")
    assert "version" in body["errors"]
    assert database_state() == before


@pytest.mark.parametrize(
    "extra",
    [
        {"status": "submitted"},
        {"findings": []},
        {"score": {"total": 100}},
        {"frozenScore": 100},
        {"lateDays": 0},
        {"returnCount": 0},
        {"id": 1},
        {"nomalum": True},
    ],
    ids=lambda extra: next(iter(extra)),
)
def test_nomalum_kalitli_tana_400(district_akm: APIClient, own: int, extra: dict[str, Any]) -> None:
    """Noma'lum (shu jumladan faqat server hisoblaydigan) kalit jim o'tkazilmaydi."""
    before = database_state()
    assert_error(patch_values(district_akm, own, clean_values(), **extra), 400, "validation_error")
    assert database_state() == before


@pytest.mark.parametrize(
    "values",
    [
        [],
        "jadval",
        5,
        None,
        {"2": 5},  # qator qiymati obyekt emas
        {"2": [1, 2, 3]},
        {"2": {"a": True}},  # mantiqiy qiymat
        {"2": {"a": False}},
        {"2": {"a": [1, 2]}},
        {"2": {"a": {"x": 1}}},  # juftlik emas
        {"2": {"a": {"a": 1}}},  # juftlikning bir qismi yo'q
        {"2": {"a": {"a": "bir", "b": 2}}},
        {"2": {"a": {"a": 1, "b": 2, "c": 3}}},
        {"2": {"a": 10**301}},  # juda katta son
        {"2": {"a": "x" * 20_001}},  # juda uzun matn
    ],
    ids=[
        "massiv",
        "matn",
        "son",
        "null",
        "qator-son",
        "qator-massiv",
        "true",
        "false",
        "katak-massiv",
        "juftlik-emas",
        "yarim-juftlik",
        "juftlikda-matn",
        "juftlikda-ortiqcha",
        "juda-katta",
        "juda-uzun",
    ],
)
def test_values_tuzilmasi_notogri_400(district_akm: APIClient, own: int, values: Any) -> None:
    before = database_state()
    body = assert_error(patch_values(district_akm, own, values), 400, "validation_error")
    assert "values" in body["errors"]
    assert database_state() == before


@pytest.mark.parametrize(
    "values",
    [
        {"3": {"a": 1}},  # shaklda bunday qator yo'q
        {"1.3": {"a": 1}},
        {"": {"a": 1}},
        {"2": {"z": 1}},  # bunday ustun yo'q
        {"2": {"g": 1}},  # guruh ustuni — barg emas
        {"2": {"g.z": 1}},
        {"2": {"a": 1}, "1.1": {"g.x.y": 2}},
        {"1.d1": {"a": 1}},  # e'lon qilinmagan dinamik qator
    ],
    ids=["nomalum-qator", "nomalum-bola", "bosh-qator", "nomalum-ustun", "guruh-ustun", "nomalum-barg", "chuqur-yol", "dinamik-yoq"],
)
def test_nomalum_qator_yoki_ustun_400(district_akm: APIClient, own: int, values: dict[str, Any]) -> None:
    before = database_state()
    body = assert_error(patch_values(district_akm, own, values), 400, "validation_error")
    assert "values" in body["errors"]
    assert database_state() == before


@pytest.mark.parametrize(
    "cell",
    [5, 0, -3, 2.75, "matn", "NA", "", None, {"a": 7, "b": 64}, {"a": None, "b": 3}, {"a": None, "b": None}],
    ids=["butun", "nol", "manfiy", "kasr", "matn", "NA", "bosh-satr", "null", "juftlik", "yarim-bosh-juftlik", "bosh-juftlik"],
)
def test_ruxsat_etilgan_katak_qiymatlari(district_akm: APIClient, own: int, cell: Any) -> None:
    """Qiymat: son, matn, juftlik `{a, b}`, "NA" yoki `null`."""
    body = save(district_akm, own, {"2": {"a": cell}, "1.1": {"g.x": 1}})
    assert body["values"] == {"2": {"a": cell}, "1.1": {"g.x": 1}}
    assert stored(own)["values"]["2"]["a"] == cell


def test_katak_turi_saqlashni_toxtatmaydi(district_akm: APIClient, own: int) -> None:
    """Sonli katakdagi matn — dvigatel topilmasi (yuborishda bloklaydi), saqlashga to'sqinlik qilmaydi."""
    body = save(district_akm, own, {"2": {"a": "hali aniqlanmoqda"}, "1.1": {"a": "28/17"}, "1.2": {"a": -5}})
    assert body["status"] == "draft"
    assert body["values"]["2"]["a"] == "hali aniqlanmoqda"
    assert (body["findings"], body["score"]) == ([], None)


def test_hisoblanadigan_va_yopiq_katakka_qiymat_rad_etilmaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    columns = [{"key": "a", "label": "A"}, {"key": "b", "label": "B"}, {"key": "s", "label": "Jami", "computed": "a + b"}]
    rows = [{"code": "1", "label": "Bir"}, {"code": "2", "label": "Ikki"}]
    template = form("M1", ["district"], columns=columns, rows=rows, disabled_cells=["2/b"])
    campaign = open_campaign(manager, [template], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, template)

    values = {"1": {"a": 1, "b": 2, "s": 99}, "2": {"a": 1, "b": 5}}
    body = save(district_akm, pk, values)
    assert body["values"] == values
    # kiritiladigan kataklar: 1/a, 1/b, 2/a — hisoblanadigan va yopiq kataklar `fill` ga kirmaydi
    assert body["fill"] == {"rows": 2, "filledRows": 2, "cells": 3, "filledCells": 3}


# ───────────── holat: 409 invalid_state ─────────────


@pytest.mark.parametrize("status", LOCKED)
def test_yuborilgan_hisobot_qiymatlari_ozgarmaydi(district_akm: APIClient, own: int, status: str) -> None:
    """1-invariant: `submitted` / `in_review` / `accepted` — qulflangan."""
    save(district_akm, own, clean_values())
    force(own, status)
    before = database_state()
    body = assert_error(patch_values(district_akm, own, with_cells(None, **{"2/a": 99})), 409, "invalid_state")
    assert "Yuborilgan hisobot qiymatlarini o'zgartirib bo'lmaydi" in body["detail"]
    assert database_state() == before
    assert stored(own)["values"] == clean_values()


def test_haqiqatan_yuborilgan_hisobot_qiymatlari_ozgarmaydi(district_akm: APIClient, own: int) -> None:
    submitted = fill_and_submit(district_akm, own)
    body = assert_error(patch_values(district_akm, own, {"2": {"a": 99}}), 409, "invalid_state")
    assert "Yuborilgan" in body["detail"]
    assert fetch(district_akm, own) == submitted


def test_muddati_otgan_hisobot_qiymatlari_ozgarmaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    force(own, "missed")
    before = database_state()
    body = assert_error(patch_values(district_akm, own, {"2": {"a": 99}}), 409, "invalid_state")
    assert "Hisobot muddati o'tgan" in body["detail"]
    assert database_state() == before


def test_yopilgan_elonda_saqlab_bolmaydi(manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    save(district_akm, own, clean_values())
    close_campaign(manager, campaign["id"])
    assert stored(own)["status"] == "missed"
    body = assert_error(patch_values(district_akm, own, {"2": {"a": 99}}), 409, "invalid_state")
    assert "muddati o'tgan" in body["detail"]

    # holat tahrir holatida bo'lsa ham e'lon `published` emas
    force(own, "draft")
    before = database_state()
    body = assert_error(patch_values(district_akm, own, {"2": {"a": 99}}), 409, "invalid_state")
    assert "E'lon yopilgan" in body["detail"]
    assert database_state() == before


# ───────────── version: 409 conflict ─────────────


def test_eskirgan_version_409_conflict(district_akm: APIClient, own: int) -> None:
    """26-invariant: boshqa oynada saqlangan — eski `version` bilan kelgan saqlash rad etiladi."""
    save(district_akm, own, {"2": {"a": 5}})  # version 2
    before = database_state()
    for stale in (1, 3, 0, 99):
        assert_error(patch_values(district_akm, own, {"2": {"a": 6}}, version=stale), 409, "conflict")
    assert database_state() == before
    assert stored(own)["values"] == {"2": {"a": 5}}


def test_qiymatlar_bir_xil_bolsa_ham_eskirgan_version_409(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    before = database_state()
    assert_error(patch_values(district_akm, own, clean_values(), version=1), 409, "conflict")
    assert database_state() == before


def test_togri_version_bilan_ketma_ket_saqlash(district_akm: APIClient, own: int) -> None:
    first = patch_values(district_akm, own, {"2": {"a": 1}}, version=1).json()
    second = patch_values(district_akm, own, {"2": {"a": 2}}, version=first["version"]).json()
    assert (first["version"], second["version"]) == (2, 3)
    assert_error(patch_values(district_akm, own, {"2": {"a": 3}}, version=first["version"]), 409, "conflict")
    assert stored(own)["values"] == {"2": {"a": 2}}


# ───────────── tekshiruv tartibi: holat → tana → version ─────────────


def test_tartib_holat_tanadan_oldin(district_akm: APIClient, own: int) -> None:
    fill_and_submit(district_akm, own)
    r = district_akm.patch(url_of(own, "values"), {"values": "buzuq", "nomalum": 1}, format="json")
    assert_error(r, 409, "invalid_state")


def test_tartib_tana_versiondan_oldin(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": 5}})
    body = assert_error(patch_values(district_akm, own, {"404": {"a": 1}}, version=99), 400, "validation_error")
    assert "values" in body["errors"]


def test_tartib_holat_versiondan_oldin(district_akm: APIClient, own: int) -> None:
    fill_and_submit(district_akm, own)
    assert_error(patch_values(district_akm, own, clean_values(), version=99), 409, "invalid_state")


# ───────────── saqlash dvigatelni ishga tushirmaydi ─────────────


def test_saqlash_topilma_va_ballni_hisoblamaydi(district_akm: APIClient, own: int) -> None:
    """14-bo'lim 1-qaror: to'liq tekshiruv — `validate` va yuborishda; saqlashda `findings` / `score` o'zgarmaydi."""
    body = save(district_akm, own, error_values())
    assert (body["findings"], body["score"], body["frozenScore"], body["lateDays"]) == ([], None, None, None)
    assert body["findingCounts"] == {"block": 0, "error": 0, "warning": 0, "info": 0}


def test_qaytarilgan_hisobot_saqlanganda_avvalgi_qotirilgan_natija_qoladi(district_akm: APIClient, own: int) -> None:
    """4.2: qaytarilgan hisobotda `findings` / `score` / `frozenScore` — avvalgi yuborishdagisi."""
    submitted = fill_and_submit(district_akm, own, error_values())
    assert submitted["frozenScore"] == 95
    force(own, "returned", return_count=1)

    body = save(district_akm, own, clean_values())  # xato tuzatildi, lekin hali qayta yuborilmagan
    assert (body["findings"], body["score"], body["frozenScore"]) == (submitted["findings"], submitted["score"], 95)
    assert (body["firstSubmittedAt"], body["submittedAt"], body["lateDays"]) == (
        submitted["firstSubmittedAt"],
        submitted["submittedAt"],
        submitted["lateDays"],
    )


def test_saqlashda_nusxa_olinmaydi(district_akm: APIClient, own: int) -> None:
    for value in range(1, 6):
        save(district_akm, own, {"2": {"a": value}})
    assert counts()["versions"] == 0
    assert fetch(district_akm, own)["versions"] == []


# ───────────── audit ─────────────


def test_birinchi_saqlash_auditi_save_va_start(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": 5}})
    entries = submission_audit(own)
    assert sorted(entry.action for entry in entries) == ["submission.save", "submission.start"]
    for entry in entries:
        assert (entry.object_type, entry.object_id) == (SUBMISSION_TYPE, str(own))
        assert (entry.actor.login, entry.role) == ("kosonsoy", "akm")


def test_keyingi_saqlash_faqat_save_yozadi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": 5}})
    save(district_akm, own, {"2": {"a": 6}})
    assert sorted(audit_actions(own)) == ["submission.save", "submission.save", "submission.start"]
    assert audit_actions(own)[-1] == "submission.save"


def test_save_auditida_ozgargan_kataklar_va_soni(district_akm: APIClient, own: int) -> None:
    """`before.cells` / `after.cells` — o'zgargan kataklar `{"qator/ustun": qiymat}`; `after.changed` — jami soni."""
    save(district_akm, own, {"2": {"a": 5, "g.x": 1}, "1.1": {"a": 3}})
    save(district_akm, own, {"2": {"a": 6, "g.x": 1}, "1.1": {"a": 3}, "1.2": {"g.y": 8}})
    entry = [e for e in submission_audit(own) if e.action == "submission.save"][-1]
    # 2/a: 5 → 6; 1.2/g.y: yangi katak; 2/g.x va 1.1/a — o'zgarmagan
    assert set(entry.before) == {"cells"}
    assert set(entry.after) == {"cells", "changed", "dynamicRowsChanged"}
    assert set(entry.after["cells"]) == {"2/a", "1.2/g.y"}
    assert entry.before["cells"]["2/a"] == 5
    assert entry.after["cells"] == {"2/a": 6, "1.2/g.y": 8}
    assert entry.before["cells"].get("1.2/g.y") is None
    assert set(entry.before["cells"]) <= {"2/a", "1.2/g.y"}
    assert entry.after["changed"] == 2
    assert entry.after["dynamicRowsChanged"] is False


def test_save_auditida_ochirilgan_katak(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": 5, "g.x": 1}})
    save(district_akm, own, {"2": {"g.x": 1}})
    entry = [e for e in submission_audit(own) if e.action == "submission.save"][-1]
    assert entry.before["cells"] == {"2/a": 5}
    assert entry.after["cells"].get("2/a") is None
    assert set(entry.after["cells"]) <= {"2/a"}
    assert entry.after["changed"] == 1


def test_save_auditida_dinamik_qatorlar_ozgargani(district_akm: APIClient, dynamic: int) -> None:
    save(district_akm, dynamic, {"2": {"a": 1}})
    save(district_akm, dynamic, {"2": {"a": 1}}, dynamicRows={"1": [extra_row()]})  # faqat dinamik qatorlar o'zgardi
    save(district_akm, dynamic, {"2": {"a": 2}}, dynamicRows={"1": [extra_row()]})  # faqat qiymat o'zgardi
    first, second, third = [e for e in submission_audit(dynamic) if e.action == "submission.save"]
    assert (first.after["changed"], first.after["dynamicRowsChanged"]) == (1, False)
    assert (second.after["changed"], second.after["dynamicRowsChanged"], second.after["cells"]) == (0, True, {})
    assert (third.after["changed"], third.after["dynamicRowsChanged"]) == (1, False)


def test_save_auditida_kataklar_100_tagacha(manager: APIClient, district_akm: APIClient, world: World) -> None:
    rows = [{"code": str(index), "label": f"Qator {index}"} for index in range(1, 61)]
    big = form("B1", ["district"], rows=rows)  # 60 qator × 3 ustun = 180 katak
    campaign = open_campaign(manager, [big], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, big)

    save(district_akm, pk, {str(index): row(index) for index in range(1, 61)})
    entry = next(e for e in submission_audit(pk) if e.action == "submission.save")
    assert entry.after["changed"] == 180  # jami soni — to'liq
    assert len(entry.after["cells"]) == 100  # ro'yxat esa ko'pi bilan 100 ta katak
    assert len(entry.before["cells"]) <= 100
    assert stored(pk)["fill"]["filledCells"] == 180  # qiymatlarning o'zi to'liq saqlangan


def test_start_auditi_holat_ozgarishini_korsatadi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": 5}})
    entry = next(e for e in submission_audit(own) if e.action == "submission.start")
    assert entry.before == {"status": "not_started"}
    assert entry.after == {"status": "draft"}


def test_rad_etilgan_saqlash_audit_qoldirmaydi(district_akm: APIClient, own: int) -> None:
    assert_error(patch_values(district_akm, own, {"404": {"a": 1}}), 400, "validation_error")
    assert_error(patch_values(district_akm, own, clean_values(), version=7), 409, "conflict")
    assert audit_actions() == []
    assert counts()["events"] == 0
    assert stored(own)["status"] == "not_started"
