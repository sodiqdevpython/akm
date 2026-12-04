"""Katak izohlari: `POST /api/submissions/<id>/comments`, `POST …/comments/<izoh id>/resolve`.

Spetsifikatsiya: docs/submissions-spec.md — 4.5 (tana, `409`, `400`, `201`; `na_reason` qoidasi; hal qilish: AKM — o'z
hisobotida tahrir holatida, boshqaruvchi — yakuniy bo'lmagan istalgan holatda; allaqachon hal qilingan izoh), 2.4 (izoh
obyekti; «Izoh o'chirilmaydi»), 2.1 (izoh `version` ni oshirmaydi), 0-bo'lim (`manager` / `import` turlari API orqali
yaratilmaydi), 14-bo'lim (2- va 4-qarorlar), 11-bo'lim (audit).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from .utils import (
    COMMENT_KEYS,
    EDITABLE,
    MISSING_ID,
    NOT_EDITABLE,
    SUBMISSION_TYPE,
    World,
    assert_error,
    audit_actions,
    clean_values,
    comment,
    counts,
    database_state,
    dynamic_form,
    extra_row,
    fetch,
    force,
    manager_comment,
    only,
    open_campaign,
    parse_time,
    person,
    post_comment,
    post_resolve,
    save,
    stored,
    sub_id,
    submission_audit,
    url_of,
)

pytestmark = pytest.mark.django_db

NA_TEXT = "Tumanda bunday xizmat ko'rsatilmaydi"


def comment_row(pk: int) -> Any:
    from apps.submissions.models import CellComment

    return CellComment.objects.get(pk=pk)


def texts(body: dict[str, Any]) -> list[str]:
    return [item["text"] for item in body["comments"]]


# ───────────── izoh qo'shish: muvaffaqiyat ─────────────


def test_izoh_qoshiladi(district_akm: APIClient, own: int) -> None:
    r = post_comment(district_akm, own, "2/a", "O'tgan yilgi ko'rsatkich bilan bir xil")
    assert r.status_code == 201, r.content
    body = r.json()
    assert set(body) == COMMENT_KEYS
    assert (body["cell"], body["kind"], body["text"]) == ("2/a", "akm", "O'tgan yilgi ko'rsatkich bilan bir xil")
    assert (body["author"], body["authorRole"]) == (person("kosonsoy"), "akm")
    assert (body["resolved"], body["resolvedAt"]) == (False, None)
    assert body["at"].endswith("+05:00")
    assert fetch(district_akm, own)["comments"] == [body]


def test_kind_standart_akm(district_akm: APIClient, own: int) -> None:
    assert comment(district_akm, own)["kind"] == "akm"
    assert comment(district_akm, own, kind="akm")["kind"] == "akm"
    assert comment(district_akm, own, kind="na_reason", text=NA_TEXT)["kind"] == "na_reason"


def test_izohlar_yozilish_tartibida(district_akm: APIClient, own: int) -> None:
    for index, cell in enumerate(("2/a", "1.1/g.x", "2/a", "1/g.y"), start=1):
        comment(district_akm, own, cell, f"{index}-izoh")
    body = fetch(district_akm, own)
    assert texts(body) == ["1-izoh", "2-izoh", "3-izoh", "4-izoh"]
    assert [item["cell"] for item in body["comments"]] == ["2/a", "1.1/g.x", "2/a", "1/g.y"]
    assert [item["id"] for item in body["comments"]] == sorted(item["id"] for item in body["comments"])


def test_izoh_version_ni_oshirmaydi_va_holatni_ozgartirmaydi(district_akm: APIClient, own: int) -> None:
    """Izoh — alohida yozuv: hisobot `version` i va holati (`not_started` ham) o'zgarmaydi."""
    comment(district_akm, own)
    body = fetch(district_akm, own)
    assert (body["status"], body["version"], body["values"], body["history"]) == ("not_started", 1, {}, [])
    # avtosaqlash eski `version` bilan to'qnashmaydi
    assert save(district_akm, own, clean_values())["version"] == 2


@pytest.mark.parametrize("status", EDITABLE)
def test_tahrir_holatlarida_izoh_qoshish_mumkin(district_akm: APIClient, own: int, status: str) -> None:
    force(own, status)
    assert comment(district_akm, own)["resolved"] is False
    assert stored(own)["status"] == status


def test_dinamik_qator_katagiga_izoh(manager: APIClient, district_akm: APIClient, world: World) -> None:
    template = dynamic_form()
    campaign = open_campaign(manager, [template], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, template)
    error = assert_error(post_comment(district_akm, pk, "1.d1/a"), 400, "validation_error")  # qator hali qo'shilmagan
    assert "cell" in error["errors"]
    save(district_akm, pk, {"1.d1": {"a": 3}}, dynamicRows={"1": [extra_row()]})
    assert comment(district_akm, pk, "1.d1/a")["cell"] == "1.d1/a"


@pytest.mark.parametrize("length", [1, 2000])
def test_matn_uzunligi_chegaralari(district_akm: APIClient, own: int, length: int) -> None:
    assert comment(district_akm, own, text="x" * length)["text"] == "x" * length


def test_matn_chetidagi_boshliqlar_hisobga_olinmaydi(district_akm: APIClient, own: int) -> None:
    body = comment(district_akm, own, text="   Izoh matni \n")
    assert body["text"].strip() == "Izoh matni"
    # chetidagi bo'shliqlar bilan 2000 dan oshsa ham, matnning o'zi 2000 belgi — mumkin
    assert len(comment(district_akm, own, text="  " + "y" * 2000 + "  ")["text"].strip()) == 2000


# ───────────── izoh qo'shish: holat ─────────────


@pytest.mark.parametrize("status", NOT_EDITABLE)
def test_tahrir_holatida_bolmagan_hisobotga_izoh_qoshilmaydi(district_akm: APIClient, own: int, status: str) -> None:
    """14-bo'lim 2-qaror: izoh faqat tahrir holatida (1-invariant)."""
    force(own, status)
    before = database_state()
    body = assert_error(post_comment(district_akm, own), 409, "invalid_state")
    if status != "missed":
        assert "Yuborilgan hisobotga izoh qo'shib bo'lmaydi" in body["detail"]
    assert database_state() == before


def test_tartib_holat_tanadan_oldin(district_akm: APIClient, own: int) -> None:
    force(own, "submitted")
    assert_error(post_comment(district_akm, own, "404/zz", "", kind="manager"), 409, "invalid_state")


# ───────────── izoh qo'shish: tana ─────────────


@pytest.mark.parametrize("kind", ["manager", "import"])
def test_manager_va_import_turidagi_izoh_api_orqali_yaratilmaydi(district_akm: APIClient, own: int, kind: str) -> None:
    before = database_state()
    body = assert_error(post_comment(district_akm, own, kind=kind), 400, "validation_error")
    assert "kind" in body["errors"]
    assert database_state() == before


@pytest.mark.parametrize("kind", ["boshqa", "", None, 5, ["akm"]])
def test_nomalum_kind_400(district_akm: APIClient, own: int, kind: Any) -> None:
    body = assert_error(post_comment(district_akm, own, kind=kind), 400, "validation_error")
    assert "kind" in body["errors"]
    assert counts()["comments"] == 0


@pytest.mark.parametrize(
    "cell",
    ["404/a", "2/z", "2/g", "2", "a", "/a", "2/", "", "2/g.z", "1.3/a", "2/a/b", "J1:2/a", None, 5, ["2/a"]],
    ids=[
        "nomalum-qator",
        "nomalum-ustun",
        "guruh-ustun",
        "ustunsiz",
        "qatorsiz",
        "bosh-qator",
        "bosh-ustun",
        "bosh",
        "nomalum-barg",
        "nomalum-bola",
        "ortiqcha-qism",
        "shakl-kodi-bilan",
        "null",
        "son",
        "massiv",
    ],
)
def test_cell_shakldagi_mavjud_katak_bolishi_kerak(district_akm: APIClient, own: int, cell: Any) -> None:
    before = database_state()
    body = assert_error(post_comment(district_akm, own, cell), 400, "validation_error")
    assert "cell" in body["errors"]
    assert database_state() == before


@pytest.mark.parametrize("cell", ["1/a", "1.1/a", "1.2/g.x", "2/g.y"])
def test_har_bir_qator_va_barg_ustun_katagiga_izoh_mumkin(district_akm: APIClient, own: int, cell: str) -> None:
    assert comment(district_akm, own, cell)["cell"] == cell


@pytest.mark.parametrize("text", ["", "   ", "\n\t ", "x" * 2001, None, ["matn"], {"t": 1}])
def test_text_1_dan_2000_belgigacha(district_akm: APIClient, own: int, text: Any) -> None:
    before = database_state()
    body = assert_error(post_comment(district_akm, own, text=text), 400, "validation_error")
    assert "text" in body["errors"]
    assert database_state() == before


def test_cell_va_text_majburiy(district_akm: APIClient, own: int) -> None:
    url = url_of(own, "comments")
    assert "cell" in assert_error(district_akm.post(url, {"text": "Izoh"}, format="json"), 400, "validation_error")["errors"]
    assert "text" in assert_error(district_akm.post(url, {"cell": "2/a"}, format="json"), 400, "validation_error")["errors"]
    assert {"cell", "text"} <= set(assert_error(district_akm.post(url, {}, format="json"), 400, "validation_error")["errors"])
    assert counts()["comments"] == 0


@pytest.mark.parametrize("extra", [{"resolved": True}, {"author": 1}, {"authorRole": "manager"}, {"id": 5}, {"nomalum": 1}])
def test_nomalum_kalit_400(district_akm: APIClient, own: int, extra: dict[str, Any]) -> None:
    assert_error(post_comment(district_akm, own, **extra), 400, "validation_error")
    assert counts()["comments"] == 0


# ───────────── na_reason: bitta katakda bitta amaldagi sabab ─────────────


def test_yangi_na_reason_shu_katakdagi_avvalgisini_hal_qilingan_qiladi(district_akm: APIClient, own: int) -> None:
    first = comment(district_akm, own, "2/a", "Birinchi sabab", kind="na_reason")
    second = comment(district_akm, own, "2/a", "Aniqlashtirilgan sabab", kind="na_reason")
    assert (second["resolved"], second["kind"]) == (False, "na_reason")

    body = fetch(district_akm, own)
    by_id = {item["id"]: item for item in body["comments"]}
    assert len(by_id) == 2  # eski izoh o'chirilmagan (14-bo'lim 4-qaror)
    assert by_id[first["id"]]["resolved"] is True
    assert by_id[first["id"]]["resolvedAt"] is not None
    assert by_id[first["id"]]["text"] == "Birinchi sabab"
    assert by_id[second["id"]]["resolved"] is False

    third = comment(district_akm, own, "2/a", "Uchinchi sabab", kind="na_reason")
    unresolved = [item["id"] for item in fetch(district_akm, own)["comments"] if not item["resolved"]]
    assert unresolved == [third["id"]]
    assert counts()["comments"] == 3


def test_na_reason_boshqa_katak_va_boshqa_turdagi_izohlarga_tegmaydi(district_akm: APIClient, own: int) -> None:
    other_cell = comment(district_akm, own, "1.1/a", "Boshqa katak sababi", kind="na_reason")
    plain = comment(district_akm, own, "2/a", "Oddiy izoh")
    from_manager = manager_comment(own, "2/a", "Boshqaruvchi izohi")
    comment(district_akm, own, "2/a", "Birinchi sabab", kind="na_reason")
    comment(district_akm, own, "2/a", "Ikkinchi sabab", kind="na_reason")

    by_text = {item["text"]: item["resolved"] for item in fetch(district_akm, own)["comments"]}
    assert by_text == {
        "Boshqa katak sababi": False,
        "Oddiy izoh": False,
        "Boshqaruvchi izohi": False,
        "Birinchi sabab": True,
        "Ikkinchi sabab": False,
    }
    assert comment_row(other_cell["id"]).resolved is False
    assert comment_row(plain["id"]).resolved is False
    assert comment_row(from_manager.pk).resolved is False


def test_na_reason_boshqa_hisobotdagi_izohga_tegmaydi(district_akm: APIClient, neighbour_akm: APIClient, own: int, chust_sub: int) -> None:
    theirs = comment(neighbour_akm, chust_sub, "2/a", "Chust sababi", kind="na_reason")
    comment(district_akm, own, "2/a", "Kosonsoy sababi", kind="na_reason")
    comment(district_akm, own, "2/a", "Kosonsoy sababi (yangi)", kind="na_reason")
    assert comment_row(theirs["id"]).resolved is False


def test_oddiy_izoh_na_reason_ni_hal_qilmaydi(district_akm: APIClient, own: int) -> None:
    reason = comment(district_akm, own, "2/a", NA_TEXT, kind="na_reason")
    comment(district_akm, own, "2/a", "Oddiy izoh")
    assert comment_row(reason["id"]).resolved is False


# ───────────── izoh qo'shish: audit ─────────────


def test_izoh_auditi(district_akm: APIClient, own: int) -> None:
    created = comment(district_akm, own)
    (entry,) = submission_audit(own)
    assert entry.action == "submission.comment"
    assert (entry.object_type, entry.object_id) == (SUBMISSION_TYPE, str(own))
    assert (entry.actor.login, entry.role) == ("kosonsoy", "akm")
    assert created["id"] is not None


def test_rad_etilgan_izoh_audit_qoldirmaydi(district_akm: APIClient, own: int) -> None:
    assert_error(post_comment(district_akm, own, "404/a"), 400, "validation_error")
    assert_error(post_comment(district_akm, own, kind="manager"), 400, "validation_error")
    force(own, "accepted")
    assert_error(post_comment(district_akm, own), 409, "invalid_state")
    assert audit_actions() == []


# ───────────── hal qilish: AKM ─────────────


def test_akm_oz_izohini_hal_qiladi(district_akm: APIClient, own: int) -> None:
    created = comment(district_akm, own)
    r = post_resolve(district_akm, own, created["id"])
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == COMMENT_KEYS
    assert body["resolved"] is True
    assert body["resolvedAt"] is not None and body["resolvedAt"].endswith("+05:00")
    assert {key: body[key] for key in COMMENT_KEYS - {"resolved", "resolvedAt"}} == {
        key: created[key] for key in COMMENT_KEYS - {"resolved", "resolvedAt"}
    }
    assert fetch(district_akm, own)["comments"] == [body]
    row = comment_row(created["id"])
    assert (row.resolved, row.resolved_by.login) == (True, "kosonsoy")


def test_akm_qaytarilgan_hisobotdagi_boshqaruvchi_izohini_hal_qiladi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    force(own, "returned", return_count=1)
    note = manager_comment(own, "2/a", "Bu sonni tekshiring")
    assert fetch(district_akm, own)["openComments"] == 1
    body = post_resolve(district_akm, own, note.pk).json()
    assert (body["resolved"], body["kind"], body["author"]) == (True, "manager", person())
    assert fetch(district_akm, own)["openComments"] == 0


@pytest.mark.parametrize("status", EDITABLE)
def test_akm_tahrir_holatida_hal_qila_oladi(district_akm: APIClient, own: int, status: str) -> None:
    created = comment(district_akm, own)
    force(own, status)
    assert post_resolve(district_akm, own, created["id"]).json()["resolved"] is True


@pytest.mark.parametrize("status", NOT_EDITABLE)
def test_akm_tahrir_holatidan_tashqarida_hal_qila_olmaydi(district_akm: APIClient, own: int, status: str) -> None:
    created = comment(district_akm, own)
    force(own, status)
    before = database_state()
    assert_error(post_resolve(district_akm, own, created["id"]), 409, "invalid_state")
    assert database_state() == before
    assert comment_row(created["id"]).resolved is False


def test_viloyat_akm_tumanining_izohini_hal_qila_olmaydi_403(region_akm: APIClient, district_akm: APIClient, own: int) -> None:
    created = comment(district_akm, own)
    before = database_state()
    assert_error(post_resolve(region_akm, own, created["id"]), 403, "permission_denied")
    assert database_state() == before


def test_rahbar_izohni_hal_qila_olmaydi_403(leader: APIClient, district_akm: APIClient, own: int) -> None:
    created = comment(district_akm, own)
    before = database_state()
    assert_error(post_resolve(leader, own, created["id"]), 403, "permission_denied")
    assert database_state() == before


# ───────────── hal qilish: boshqaruvchi ─────────────


@pytest.mark.parametrize("status", ["not_started", "draft", "submitted", "in_review", "returned"])
def test_boshqaruvchi_yakuniy_bolmagan_istalgan_holatda_hal_qiladi(
    manager: APIClient, district_akm: APIClient, own: int, status: str
) -> None:
    created = comment(district_akm, own)
    note = manager_comment(own, "1/a")
    force(own, status)
    for comment_id in (created["id"], note.pk):
        r = post_resolve(manager, own, comment_id)
        assert r.status_code == 200, r.content
        assert r.json()["resolved"] is True
    assert comment_row(note.pk).resolved_by.login == "boshqaruvchi"
    assert stored(own)["status"] == status


@pytest.mark.parametrize("status", ["accepted", "missed"])
def test_boshqaruvchi_yakuniy_holatda_hal_qila_olmaydi(manager: APIClient, own: int, status: str) -> None:
    note = manager_comment(own)
    force(own, status)
    before = database_state()
    assert_error(post_resolve(manager, own, note.pk), 409, "invalid_state")
    assert database_state() == before


def test_boshqaruvchi_istalgan_tashkilot_hisobotidagi_izohni_hal_qiladi(manager: APIClient, own: int, foreign_sub: int) -> None:
    for pk in (own, foreign_sub):
        note = manager_comment(pk)
        assert post_resolve(manager, pk, note.pk).json()["resolved"] is True


# ───────────── hal qilish: 404 va takror ─────────────


def test_izoh_shu_hisobotga_tegishli_bolmasa_404(
    manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, own: int, chust_sub: int
) -> None:
    theirs = comment(neighbour_akm, chust_sub)
    mine = comment(district_akm, own)
    before = database_state()
    assert_error(post_resolve(district_akm, own, theirs["id"]), 404, "not_found")
    assert_error(post_resolve(manager, own, theirs["id"]), 404, "not_found")
    assert_error(post_resolve(manager, chust_sub, mine["id"]), 404, "not_found")
    assert_error(post_resolve(manager, own, MISSING_ID), 404, "not_found")
    assert_error(post_resolve(manager, MISSING_ID, mine["id"]), 404, "not_found")
    assert database_state() == before


def test_allaqachon_hal_qilingan_izoh_200_ozgarishsiz_va_auditsiz(manager: APIClient, district_akm: APIClient, own: int) -> None:
    created = comment(district_akm, own)
    first = post_resolve(district_akm, own, created["id"]).json()
    before = database_state()
    for client in (district_akm, manager):
        r = post_resolve(client, own, created["id"])
        assert r.status_code == 200, r.content
        assert r.json() == first  # `resolvedAt` ham o'sha
    assert database_state() == before
    assert comment_row(created["id"]).resolved_by.login == "kosonsoy"
    assert audit_actions(own).count("submission.comment_resolve") == 1


def test_hal_qilish_version_ni_oshirmaydi(manager: APIClient, district_akm: APIClient, own: int) -> None:
    saved = save(district_akm, own, clean_values())
    created = comment(district_akm, own)
    post_resolve(manager, own, created["id"])
    body = fetch(district_akm, own)
    assert (body["version"], body["status"]) == (saved["version"], "draft")
    assert parse_time(body["updatedAt"]) >= parse_time(saved["updatedAt"])


# ───────────── hal qilish: audit ─────────────


def test_hal_qilish_auditi(manager: APIClient, district_akm: APIClient, own: int) -> None:
    first = comment(district_akm, own)
    second = comment(district_akm, own, "1/a")
    post_resolve(district_akm, own, first["id"])
    post_resolve(manager, own, second["id"])
    entries = [entry for entry in submission_audit(own) if entry.action == "submission.comment_resolve"]
    assert [(entry.actor.login, entry.role) for entry in entries] == [("kosonsoy", "akm"), ("boshqaruvchi", "manager")]
    assert all((entry.object_type, entry.object_id) == (SUBMISSION_TYPE, str(own)) for entry in entries)
    assert audit_actions(own) == ["submission.comment", "submission.comment", "submission.comment_resolve", "submission.comment_resolve"]


def test_rad_etilgan_hal_qilish_audit_qoldirmaydi(leader: APIClient, region_akm: APIClient, district_akm: APIClient, own: int) -> None:
    created = comment(district_akm, own)
    assert_error(post_resolve(leader, own, created["id"]), 403, "permission_denied")
    assert_error(post_resolve(region_akm, own, created["id"]), 403, "permission_denied")
    assert_error(post_resolve(district_akm, own, MISSING_ID), 404, "not_found")
    assert audit_actions(own) == ["submission.comment"]
