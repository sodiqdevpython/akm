"""Yuborish: `POST /api/submissions/submit`.

Spetsifikatsiya: docs/submissions-spec.md — 4.8 (tana, tekshiruv tartibi, javob), 5-bo'lim («Hammasi yoki hech biri»,
`problems` kodlari va matnlari, «yuborishni to'xtatadigan» topilma, serverda qotirish, har bir muvaffaqiyatli yuborishda
nima yoziladi), 2.2 (`SubmissionVersion`), 2.3 (hodisa), 10-bo'lim (`hooks.on_submitted`), 15-bo'lim (`problems` kaliti),
16-bo'lim (N — `not_empty` dan tashqari; `ids` — butun sonlar), 12-bo'lim (4-, 5-, 6-, 7-, 10-invariantlar).

Kechikish — `test_lateness.py` da; kontekst va ball tafsilotlari — `test_scoring_and_context.py` da; rollar —
`test_permissions_and_audit.py` da; parallel yuborish — `test_concurrency.py` da.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from .utils import (
    BLOCK_KEY,
    DAY,
    ERROR_KEY,
    EVENT_KEYS,
    MINUTE,
    MISSING_ID,
    SUBMISSION_KEYS,
    SUBMISSION_TYPE,
    SUBMIT_URL,
    VERSION_REF_KEYS,
    WARNING_KEY,
    World,
    assert_error,
    audit_actions,
    block_values,
    change_settings,
    clean_values,
    close_campaign,
    comment,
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
    get_settings,
    get_version,
    iso,
    manager_comment,
    next_version,
    only,
    open_campaign,
    oracle,
    parse_time,
    patch_values,
    person,
    post_attachment,
    post_comment,
    post_submit,
    save,
    schedule_open,
    stored,
    sub_id,
    submission_audit,
    submit,
    warning_values,
    with_cells,
)

pytestmark = pytest.mark.django_db

ALREADY = "J1: hisobot allaqachon yuborilgan"
MISSED = "J1: hisobot muddati o'tgan"
CLOSED = "J1: e'lon yopilgan"
EMPTY = "J1: shakl bo'sh — kamida bitta ko'rsatkich kiriting"
PROBLEM_KEYS = {"id", "templateCode", "code", "message"}


class HookFailed(Exception):
    """Bildirishnoma kodi (8-bosqich) xato berganini taqlid qiladi."""


def refused(response: Any) -> list[dict[str, Any]]:
    """`409 invalid_state` + `problems`; `detail` — birinchi muammoning matni."""
    body = assert_error(response, 409, "invalid_state")
    problems = body["problems"]
    assert problems and all(set(problem) == PROBLEM_KEYS for problem in problems)
    assert body["detail"] == problems[0]["message"]
    return problems


def version_rows(pk: int) -> list[Any]:
    from apps.submissions.models import SubmissionVersion

    return list(SubmissionVersion.objects.filter(submission_id=pk).order_by("number"))


def sub_record(pk: int) -> Any:
    from apps.submissions.models import Submission

    return Submission.objects.get(pk=pk)


def submit_after_save(client: APIClient, pk: int, values: dict[str, Any]) -> list[dict[str, Any]]:
    save(client, pk, values)
    return submit(client, pk)


def near_now(value: str) -> bool:
    return abs((parse_time(value) - timezone.now()).total_seconds()) < 60


@pytest.fixture
def hook_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, bool, str]]:
    """`hooks.on_submitted` chaqiruvlari: (hisobot id, resubmitted, ilgak ichida ko'ringan holat)."""
    from apps.submissions import hooks

    calls: list[tuple[int, bool, str]] = []

    def on_submitted(submission: Any, resubmitted: bool) -> None:
        calls.append((submission.pk, resubmitted, submission.status))

    monkeypatch.setattr(hooks, "on_submitted", on_submitted)
    return calls


# ───────────── muvaffaqiyatli yuborish ─────────────


def test_toza_qoralama_yuboriladi(district_akm: APIClient, own: int) -> None:
    saved = save(district_akm, own, clean_values())
    r = post_submit(district_akm, [own])
    assert r.status_code == 200, r.content
    assert set(r.json()) == {"results"}
    (body,) = r.json()["results"]
    assert set(body) == SUBMISSION_KEYS
    assert (body["id"], body["status"]) == (own, "submitted")
    assert body["version"] == saved["version"] + 1
    assert body["editable"] is False
    assert body["values"] == clean_values()
    assert near_now(body["submittedAt"]) and near_now(body["firstSubmittedAt"])
    assert body["acceptedAt"] is None
    assert body == fetch(district_akm, own)


def test_yuborishda_ball_va_topilmalar_qotiriladi(district_akm: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    values = with_cells(warning_values(), **{"1/g.x": 9})  # 1 ta ogohlantirish (−2) + 1 ta xato (−5)
    save(district_akm, own, values)
    (body,) = submit(district_akm, own)
    findings, score = oracle(world.j1, values, campaign["scoringSnapshot"])
    assert body["findings"] == findings
    assert body["score"] == score
    assert body["frozenScore"] == score["total"] == 93
    assert sorted(finding["key"] for finding in body["findings"]) == sorted([WARNING_KEY, "J1-AUTO-SUM-1@1/g.x"])
    record = stored(own)
    assert (record["frozen_score"], record["findings"], record["score"]) == (93, findings, score)


def test_yuborishda_nusxa_olinadi(district_akm: APIClient, own: int) -> None:
    (body,) = submit_after_save(district_akm, own, error_values())
    (ref,) = body["versions"]
    assert set(ref) == VERSION_REF_KEYS
    assert (ref["version"], ref["score"], ref["by"]) == (1, 95, person("kosonsoy"))
    assert near_now(ref["at"])

    (row,) = version_rows(own)
    assert (row.number, row.values, row.dynamic_rows, row.created_by.login) == (1, error_values(), {}, "kosonsoy")
    assert row.score == 95
    full = get_version(district_akm, own, 1).json()
    assert (full["values"], full["dynamicRows"], full["score"]) == (error_values(), {}, 95)


def test_yuborish_hodisasi(district_akm: APIClient, own: int) -> None:
    (body,) = submit_after_save(district_akm, own, error_values())
    assert [(event["from"], event["to"]) for event in body["history"]] == [("not_started", "draft"), ("draft", "submitted")]
    event = body["history"][-1]
    assert set(event) == EVENT_KEYS
    assert (event["by"], event["byRole"]) == (person("kosonsoy"), "akm")
    assert (event["score"], event["note"], event["cells"]) == (95, None, [])
    assert near_now(event["at"])


def test_boshlanmagan_holatdan_togridan_togri_yuborish(district_akm: APIClient, own: int) -> None:
    """`not_started → submitted`: qiymatlari bor, lekin holati `not_started` (masalan uzaytirishda qayta ochilgan) hisobot."""
    save(district_akm, own, clean_values())
    force(own, "not_started")
    (body,) = submit(district_akm, own)
    assert body["status"] == "submitted"
    assert event_pairs(own)[-1] == ("not_started", "submitted")


def test_dinamik_qatorlar_nusxaga_kiradi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    template = dynamic_form()
    campaign = open_campaign(manager, [template], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, template)
    save(district_akm, pk, {"1.d1": {"a": 3}}, dynamicRows={"1": [extra_row()]})
    (body,) = submit(district_akm, pk)
    assert (body["status"], body["frozenScore"]) == ("submitted", 100)
    full = get_version(district_akm, pk, 1).json()
    assert (full["values"], full["dynamicRows"]) == ({"1.d1": {"a": 3}}, {"1": [extra_row()]})


def test_yuborilgan_hisobotni_boshqalar_qotirilgan_holda_koradi(
    manager: APIClient, leader: APIClient, region_akm: APIClient, district_akm: APIClient, own: int
) -> None:
    (body,) = submit_after_save(district_akm, own, error_values())
    for client in (manager, leader):
        seen = fetch(client, own)
        assert {key: seen[key] for key in SUBMISSION_KEYS - {"editable"}} == {key: body[key] for key in SUBMISSION_KEYS - {"editable"}}
    # viloyat AKM — xuddi shu ma'lumot, faqat ballarsiz (3-bo'lim)
    same = SUBMISSION_KEYS - {"editable", "score", "frozenScore", "history", "versions"}
    seen = fetch(region_akm, own)
    assert {key: seen[key] for key in same} == {key: body[key] for key in same}
    assert (seen["score"], seen["frozenScore"]) == (None, None)
    for key in ("history", "versions"):
        assert seen[key] == [{**row, "score": None} for row in body[key]]


# ───────────── bir nechta hisobot ─────────────


def test_bir_nechta_hisobot_soralgan_tartibda(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    save(region_akm, j1, clean_values())
    save(region_akm, j2, clean_values())

    found = submit(region_akm, j2, j1)
    assert [item["id"] for item in found] == [j2, j1]
    assert {item["status"] for item in found} == {"submitted"}
    assert [item["templateCode"] for item in found] == ["J2", "J1"]
    assert counts()["versions"] == 2
    assert audit_actions().count("submission.submit") == 2


def test_takror_idlar_bitta_deb_olinadi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    r = post_submit(district_akm, [own, own, own])
    assert r.status_code == 200, r.content
    assert [item["id"] for item in r.json()["results"]] == [own]
    assert counts()["versions"] == 1
    assert event_pairs(own).count(("draft", "submitted")) == 1
    assert audit_actions(own).count("submission.submit") == 1


def test_takrorlar_birinchi_uchrashi_tartibida(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    for pk in (j1, j2):
        save(region_akm, pk, clean_values())
    r = post_submit(region_akm, [j2, j1, j2, j1])
    assert [item["id"] for item in r.json()["results"]] == [j2, j1]


# ───────────── hammasi yoki hech biri (4-invariant) ─────────────


def test_bittasida_muammo_bolsa_hech_biri_yuborilmaydi(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    save(region_akm, j1, clean_values())  # J1 tayyor, J2 bo'sh
    before = database_state()

    problems = refused(post_submit(region_akm, [j1, j2]))
    assert problems == [{"id": j2, "templateCode": "J2", "code": "empty", "message": "J2: shakl bo'sh — kamida bitta ko'rsatkich kiriting"}]

    assert database_state() == before  # holat, nusxa, hodisa, audit — hech biri
    assert (stored(j1)["status"], stored(j2)["status"]) == ("draft", "not_started")
    assert (stored(j1)["frozen_score"], stored(j1)["submitted_at"]) == (None, None)
    assert counts()["versions"] == 0


def test_har_bir_muammoli_hisobot_uchun_bitta_yozuv_soralgan_tartibda(
    region_akm: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    save(region_akm, j1, block_values())
    before = database_state()

    body = assert_error(post_submit(region_akm, [j2, j1]), 409, "invalid_state")
    assert body["problems"] == [
        {"id": j2, "templateCode": "J2", "code": "empty", "message": "J2: shakl bo'sh — kamida bitta ko'rsatkich kiriting"},
        {"id": j1, "templateCode": "J1", "code": "blockers", "message": "J1: bloklovchi xatolar tuzatilmagan (1 ta)"},
    ]
    assert body["detail"] == "J2: shakl bo'sh — kamida bitta ko'rsatkich kiriting"  # birinchisining matni
    assert set(body) == {"detail", "code", "problems"}

    reverse = assert_error(post_submit(region_akm, [j1, j2]), 409, "invalid_state")
    assert [problem["id"] for problem in reverse["problems"]] == [j1, j2]
    assert reverse["detail"] == "J1: bloklovchi xatolar tuzatilmagan (1 ta)"
    assert database_state() == before


def test_muammo_tuzatilgach_hammasi_birga_yuboriladi(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    save(region_akm, j1, clean_values())
    refused(post_submit(region_akm, [j1, j2]))
    save(region_akm, j2, clean_values())
    assert {item["status"] for item in submit(region_akm, j1, j2)} == {"submitted"}


# ───────────── muammo kodlari va matnlari (5-bo'lim jadvali) ─────────────


def test_allaqachon_yuborilgan_hisobot_not_editable(district_akm: APIClient, own: int) -> None:
    submitted = fill_and_submit(district_akm, own)
    before = database_state()
    assert refused(post_submit(district_akm, [own])) == [{"id": own, "templateCode": "J1", "code": "not_editable", "message": ALREADY}]
    assert database_state() == before
    assert fetch(district_akm, own) == submitted


@pytest.mark.parametrize("status", ["in_review", "accepted"])
def test_korib_chiqilayotgan_va_qabul_qilingan_hisobot_not_editable(district_akm: APIClient, own: int, status: str) -> None:
    fill_and_submit(district_akm, own)
    force(own, status)
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("not_editable", ALREADY)


def test_muddati_otgan_hisobot_not_editable_oz_matni_bilan(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    force(own, "missed")
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("not_editable", MISSED)


def test_yopilgan_elonda_yuborib_bolmaydi(manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    """6-invariant. Yopishda hisobot `missed` bo'ladi — birinchi uchragan muammo holat; holat tahrir holatida bo'lsa — e'lon."""
    save(district_akm, own, clean_values())
    close_campaign(manager, campaign["id"])
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("not_editable", MISSED)

    force(own, "draft")
    before = database_state()
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("campaign_closed", CLOSED)
    assert database_state() == before


def test_hali_ochilmagan_elonda_yuborib_bolmaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """6-invariant: `opensAt` gacha saqlash mumkin, yuborish — yo'q; xabarda ochilish vaqti (Toshkent)."""
    campaign = open_campaign(manager, [world.j1], opensAt="2031-10-01T09:00:00+05:00", deadline="2031-10-18T18:00:00+05:00")
    schedule_open(campaign, "2031-10-01T09:00:00+05:00")  # eski (rejalashtirilgan) e'lon — API endi darhol ochadi
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    save(district_akm, own, clean_values())
    before = database_state()
    (problem,) = refused(post_submit(district_akm, [own]))
    assert problem == {
        "id": own,
        "templateCode": "J1",
        "code": "campaign_not_open",
        "message": "J1: e'lon hali ochilmagan — 01.10.2031 09:00 dan boshlab yuborish mumkin",
    }
    assert database_state() == before


def test_elon_qilingan_zahoti_yuborish_mumkin(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """Loyiha egasi qarori (2026-12-04): kelajakdagi `opensAt` bilan e'lon qilinsa ham e'lon darhol ochiq."""
    before_publish = timezone.now()
    campaign = open_campaign(manager, [world.j1], opensAt="2031-10-01T09:00:00+05:00", deadline="2031-10-18T18:00:00+05:00")
    assert parse_time(campaign["opensAt"]) <= timezone.now()
    assert parse_time(campaign["opensAt"]) >= before_publish.replace(microsecond=0)
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    assert fill_and_submit(district_akm, own)["status"] == "submitted"


def test_ochilish_vaqti_kelgach_yuborish_mumkin(manager: APIClient, district_akm: APIClient, world: World) -> None:
    now = timezone.now().replace(microsecond=0)
    campaign = open_campaign(manager, [world.j1], opensAt=iso(now - MINUTE), deadline=iso(now + 5 * DAY))
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    assert fill_and_submit(district_akm, own)["status"] == "submitted"


def test_bosh_shakl_yuborilmaydi(district_akm: APIClient, own: int) -> None:
    """5-invariant: butunlay bo'sh shakl."""
    before = database_state()
    assert refused(post_submit(district_akm, [own])) == [{"id": own, "templateCode": "J1", "code": "empty", "message": EMPTY}]
    assert database_state() == before


def test_faqat_bosh_qiymatlar_ham_bosh_shakl(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, {"2": {"a": "", "g.x": None}, "1.1": {"a": "   "}})
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("empty", EMPTY)


def test_not_empty_jiddiyligi_ozgartirilgan_bolsa_ham_bosh_shakl_yuborilmaydi(
    manager: APIClient, district_akm: APIClient, world: World
) -> None:
    """14-bo'lim 8-qaror: `not_empty` «ma'lumot» darajasiga tushirilgan shaklda ham bo'sh hisobot yuborilmaydi."""
    relaxed = form("N1", ["district"], auto_rule_overrides={"N1-G-EMPTY": {"severity": "info"}})
    campaign = open_campaign(manager, [relaxed], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, relaxed)
    (finding,) = oracle(relaxed, {}, campaign["scoringSnapshot"], "2026-Q1")[0]
    assert (finding["ruleType"], finding["severity"]) == ("not_empty", "info")

    (problem,) = refused(post_submit(district_akm, [pk]))
    assert (problem["code"], problem["message"]) == ("empty", "N1: shakl bo'sh — kamida bitta ko'rsatkich kiriting")
    save(district_akm, pk, {"2": {"a": 1}})
    assert submit(district_akm, pk)[0]["status"] == "submitted"


@pytest.fixture
def listing(manager: APIClient, world: World) -> tuple[Any, dict[str, Any], int]:
    """Qatori yo'q ro'yxat shakli (`dynamic_list`) bo'yicha Kosonsoy hisoboti: (shakl, e'lon, hisobot id)."""
    listing_form = form("L1", ["district"], kind="dynamic_list", rows=[])
    campaign = open_campaign(manager, [listing_form], period="2026-Q1", audience=only(world.tree.kosonsoy))
    return listing_form, campaign, sub_id(campaign, world.tree.kosonsoy, listing_form)


def test_kiritiladigan_katagi_umuman_yoq_shakl_bosh_hisoblanmaydi(
    district_akm: APIClient, listing: tuple[Any, dict[str, Any], int]
) -> None:
    """16-bo'lim «Bo'sh shakl»: «bo'sh» = dvigatelning `not_empty` sharti — kamida bitta kiritiladigan katak BOR va birortasi
    to'ldirilmagan. Qatori yo'q ro'yxat shaklida kiritiladigan katak yo'q: u yuboriladi."""
    listing_form, campaign, pk = listing
    assert oracle(listing_form, {}, campaign["scoringSnapshot"], "2026-Q1")[0] == []  # dvigatel `not_empty` bermaydi
    assert stored(pk)["fill"]["cells"] == 0
    (body,) = submit(district_akm, pk)
    assert (body["status"], body["frozenScore"], body["findings"]) == ("submitted", 100, [])


def test_royxat_shakliga_qator_qoshilib_toldirilmasa_bosh(district_akm: APIClient, listing: tuple[Any, dict[str, Any], int]) -> None:
    listing_form, campaign, pk = listing
    dynamic = {"__root__": [extra_row("r1", "Birinchi yozuv")]}
    saved = save(district_akm, pk, {}, dynamicRows=dynamic)  # endi kiritiladigan kataklar bor, lekin bo'sh
    assert (saved["fill"]["cells"], saved["fill"]["filledCells"]) == (3, 0)
    (finding,) = oracle(listing_form, {}, campaign["scoringSnapshot"], "2026-Q1", dynamic_rows=dynamic)[0]
    assert finding["ruleType"] == "not_empty"

    before = database_state()
    (problem,) = refused(post_submit(district_akm, [pk]))
    assert (problem["code"], problem["message"]) == ("empty", "L1: shakl bo'sh — kamida bitta ko'rsatkich kiriting")
    assert database_state() == before


def test_royxat_shakliga_qator_qoshilib_toldirilsa_yuboriladi(district_akm: APIClient, listing: tuple[Any, dict[str, Any], int]) -> None:
    _, _, pk = listing
    save(district_akm, pk, {"r1": {"a": 3}}, dynamicRows={"__root__": [extra_row("r1", "Birinchi yozuv")]})
    assert submit(district_akm, pk)[0]["status"] == "submitted"


def test_bloklovchi_topilma_bilan_yuborilmaydi(district_akm: APIClient, own: int) -> None:
    """5-invariant: qo'lda yozilgan bloklovchi qoida."""
    save(district_akm, own, block_values())
    before = database_state()
    assert refused(post_submit(district_akm, [own])) == [
        {"id": own, "templateCode": "J1", "code": "blockers", "message": "J1: bloklovchi xatolar tuzatilmagan (1 ta)"}
    ]
    assert database_state() == before


def test_bloklovchilar_soni_xabarda(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, with_cells(block_values(), **{"2/g.x": "matn", "2/g.y": "28/17"}))
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("blockers", "J1: bloklovchi xatolar tuzatilmagan (3 ta)")


def test_bosh_shaklda_boshqa_bloklovchi_bolsa_ham_birinchi_muammo_empty(manager: APIClient, district_akm: APIClient, world: World) -> None:
    columns = [{"key": "a", "label": "A"}, {"key": "s", "label": "Jami", "computed": "a * 2"}]
    template = form("M1", ["district"], columns=columns, rows=[{"code": "1", "label": "Bir"}, {"code": "2", "label": "Ikki"}])
    campaign = open_campaign(manager, [template], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, template)
    save(district_akm, pk, {"1": {"s": "matn"}})  # kiritiladigan katak bo'sh, hisoblanadigan katakda matn (bloklovchi)
    (problem,) = refused(post_submit(district_akm, [pk]))
    assert problem["code"] == "empty"

    save(district_akm, pk, {"1": {"s": "matn"}, "2": {"a": 4}})  # endi bo'sh emas — bloklovchi qoladi
    (problem,) = refused(post_submit(district_akm, [pk]))
    assert (problem["code"], problem["message"]) == ("blockers", "M1: bloklovchi xatolar tuzatilmagan (1 ta)")


def test_xato_va_ogohlantirish_yuborishni_toxtatmaydi_ball_ayiradi(district_akm: APIClient, own: int) -> None:
    (body,) = submit_after_save(district_akm, own, with_cells(warning_values(), **{"1/g.x": 9, "1/g.y": 9}))
    assert body["status"] == "submitted"
    assert body["findingCounts"] == {"block": 0, "error": 2, "warning": 1, "info": 0}
    assert body["frozenScore"] == 100 - 5 - 5 - 2


def test_blocks_submit_bayrogi_berilgan_jiddiylik_ham_toxtatadi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """«Yuborishni to'xtatadigan» topilma — e'lon sozlamalarida `blocksSubmit: true` bo'lgan jiddiylik."""
    severity = get_settings(manager)["severity"]
    change_settings(manager, severity={**severity, "error": {**severity["error"], "blocksSubmit": True}})
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)

    save(district_akm, own, error_values())
    (problem,) = refused(post_submit(district_akm, [own]))
    assert (problem["code"], problem["message"]) == ("blockers", "J1: bloklovchi xatolar tuzatilmagan (1 ta)")

    save(district_akm, own, warning_values())  # ogohlantirishda bayroq yo'q
    assert submit(district_akm, own)[0]["status"] == "submitted"


def test_blocks_submit_elondan_keyin_ozgarsa_tasir_qilmaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    severity = get_settings(manager)["severity"]
    change_settings(manager, severity={**severity, "error": {**severity["error"], "blocksSubmit": True}})
    (body,) = submit_after_save(district_akm, own, error_values())
    assert (body["status"], body["frozenScore"]) == ("submitted", 95)


def test_block_jiddiyligida_bayroq_false_bolsa_toxtatmaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """Bayroq BERILGAN jiddiylik uchun uning qiymati amal qiladi (`block` ga `false` berilsa — to'xtatmaydi);
    bo'sh shakl esa baribir yuborilmaydi."""
    severity = get_settings(manager)["severity"]
    change_settings(manager, severity={**severity, "block": {**severity["block"], "blocksSubmit": False}})
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)

    (problem,) = refused(post_submit(district_akm, [own]))
    assert problem["code"] == "empty"
    (body,) = submit_after_save(district_akm, own, block_values())
    assert body["status"] == "submitted"
    assert [finding["key"] for finding in body["findings"]] == [BLOCK_KEY]


def test_tekshiruv_tartibi_birinchi_uchragan_muammo(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """Holat → e'lon yopilgan → hali ochilmagan → bo'sh → bloklovchi."""
    campaign = open_campaign(manager, [world.j1], opensAt="2031-10-01T09:00:00+05:00", deadline="2031-10-18T18:00:00+05:00")
    schedule_open(campaign, "2031-10-01T09:00:00+05:00")  # eski (rejalashtirilgan) e'lon
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)

    assert refused(post_submit(district_akm, [own]))[0]["code"] == "campaign_not_open"  # bo'sh ham, lekin avval e'lon
    force(own, "submitted")
    assert refused(post_submit(district_akm, [own]))[0]["code"] == "not_editable"  # avval holat
    force(own, "not_started")
    close_campaign(manager, campaign["id"])
    force(own, "not_started")  # yopish `missed` qilgan edi
    assert refused(post_submit(district_akm, [own]))[0]["code"] == "campaign_closed"


# ───────────── tana ─────────────


@pytest.mark.parametrize("confirm", [False, None, "true", "ha", 1, 0, [True], {}])
def test_confirm_true_bolmasa_400(district_akm: APIClient, own: int, confirm: Any) -> None:
    """14-bo'lim 6-qaror: «Ma'lumotlar to'g'riligini tasdiqlayman» belgisi majburiy."""
    save(district_akm, own, clean_values())
    before = database_state()
    body = assert_error(post_submit(district_akm, [own], confirm=confirm), 400, "validation_error")
    assert "confirm" in body["errors"]
    assert database_state() == before


def test_confirm_yuborilmasa_400(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    body = assert_error(district_akm.post(SUBMIT_URL, {"ids": [own]}, format="json"), 400, "validation_error")
    assert "confirm" in body["errors"]
    assert stored(own)["status"] == "draft"


@pytest.mark.parametrize(
    "ids",
    [[], None, "1", 5, {"id": 1}, ["1"], [True], [1.5], [None], [[1]], list(range(1, 52))],
    ids=["bosh", "null", "matn", "son", "obyekt", "matnli-id", "mantiqiy-id", "kasr-id", "null-id", "ichma-ich", "51-ta"],
)
def test_ids_1_dan_50_tagacha_butun_sonlar(district_akm: APIClient, own: int, ids: Any) -> None:
    save(district_akm, own, clean_values())
    before = database_state()
    r = district_akm.post(SUBMIT_URL, {"ids": ids, "confirm": True}, format="json")
    body = assert_error(r, 400, "validation_error")
    assert "ids" in body["errors"]
    assert database_state() == before


def test_ids_yuborilmasa_400(district_akm: APIClient) -> None:
    body = assert_error(district_akm.post(SUBMIT_URL, {"confirm": True}, format="json"), 400, "validation_error")
    assert "ids" in body["errors"]
    body = assert_error(district_akm.post(SUBMIT_URL, {}, format="json"), 400, "validation_error")
    assert {"ids", "confirm"} <= set(body["errors"])


def test_50_ta_id_tana_tekshiruvidan_otadi(district_akm: APIClient, campaign: dict[str, Any]) -> None:
    """50 ta — chegarada: tana qabul qilinadi (mavjud bo'lmagani uchun keyingi bosqichda `404`)."""
    assert_error(post_submit(district_akm, [MISSING_ID - index for index in range(50)]), 404, "not_found")


@pytest.mark.parametrize(
    "extra",
    [{"score": 100}, {"frozenScore": 100}, {"findings": []}, {"lateDays": 0}, {"values": {}}, {"status": "accepted"}, {"nomalum": 1}],
    ids=lambda extra: next(iter(extra)),
)
def test_mijoz_ball_yoki_topilma_yubora_olmaydi(district_akm: APIClient, own: int, extra: dict[str, Any]) -> None:
    """7-invariant: natija serverda hisoblanadi — tanada bunday kalit `400`."""
    save(district_akm, own, error_values())
    before = database_state()
    assert_error(post_submit(district_akm, [own], **extra), 400, "validation_error")
    assert database_state() == before


# ───────────── tekshiruv tartibi: tana → 404 → 403 → 409 ─────────────


def test_bitta_id_topilmasa_ham_404_va_hech_narsa_yozilmaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())
    before = database_state()
    assert_error(post_submit(district_akm, [own, MISSING_ID]), 404, "not_found")
    assert_error(post_submit(district_akm, [MISSING_ID, own]), 404, "not_found")
    assert database_state() == before


def test_qamrovdan_tashqaridagi_id_404(district_akm: APIClient, own: int, chust_sub: int, foreign_sub: int) -> None:
    save(district_akm, own, clean_values())
    before = database_state()
    for other in (chust_sub, foreign_sub):
        assert_error(post_submit(district_akm, [own, other]), 404, "not_found")
    assert database_state() == before


def test_viloyat_akm_tumanining_hisobotini_yubora_olmaydi_403(
    region_akm: APIClient, district_akm: APIClient, own: int, region_sub: int
) -> None:
    """2-invariant: tumanniki qamrovda (o'qiydi), lekin o'ziniki emas — `403`; o'ziniki ham yuborilmaydi."""
    save(district_akm, own, clean_values())
    save(region_akm, region_sub, clean_values())
    before = database_state()
    assert_error(post_submit(region_akm, [own]), 403, "permission_denied")
    assert_error(post_submit(region_akm, [region_sub, own]), 403, "permission_denied")
    assert database_state() == before
    assert (stored(own)["status"], stored(region_sub)["status"]) == ("draft", "draft")


def test_tartib_tana_404_dan_oldin(district_akm: APIClient) -> None:
    assert_error(post_submit(district_akm, [MISSING_ID], confirm=False), 400, "validation_error")


def test_tartib_404_403_dan_oldin(region_akm: APIClient, own: int, foreign_sub: int) -> None:
    assert_error(post_submit(region_akm, [own, foreign_sub]), 404, "not_found")
    assert_error(post_submit(region_akm, [own, MISSING_ID]), 404, "not_found")


def test_tartib_403_409_dan_oldin(region_akm: APIClient, district_akm: APIClient, own: int, region_sub: int) -> None:
    fill_and_submit(district_akm, own)  # tumanniki allaqachon yuborilgan; viloyatniki bo'sh
    assert_error(post_submit(region_akm, [region_sub, own]), 403, "permission_denied")


# ───────────── qayta yuborish ─────────────


def test_qaytarilgan_hisobot_tuzatilib_qayta_yuboriladi(district_akm: APIClient, own: int) -> None:
    first = fill_and_submit(district_akm, own, error_values())
    force(own, "returned", return_count=1)
    save(district_akm, own, clean_values())

    (body,) = submit(district_akm, own)
    assert (body["status"], body["frozenScore"], body["findings"], body["returnCount"]) == ("submitted", 100, [], 1)
    assert body["firstSubmittedAt"] == first["firstSubmittedAt"]  # birinchi yuborilgan vaqt o'zgarmaydi
    assert parse_time(body["submittedAt"]) >= parse_time(first["submittedAt"])
    assert body["lateDays"] == first["lateDays"]

    event = body["history"][-1]
    assert (event["from"], event["to"], event["note"], event["score"]) == ("returned", "submitted", "Tuzatilib qayta yuborildi", 100)
    assert first["history"][-1]["note"] is None  # birinchi yuborishda izoh yo'q


def test_har_yuborishda_yangi_nusxa_avvalgisi_ozgarmaydi(district_akm: APIClient, own: int) -> None:
    """10-invariant: `number` = avvalgi nusxalar soni + 1; eski nusxa — o'sha paytdagi qiymatlar bilan."""
    fill_and_submit(district_akm, own, error_values())
    force(own, "returned", return_count=1)
    save(district_akm, own, warning_values())
    submit(district_akm, own)
    force(own, "returned", return_count=2)
    save(district_akm, own, clean_values())
    (body,) = submit(district_akm, own)

    assert [(ref["version"], ref["score"]) for ref in body["versions"]] == [(1, 95), (2, 98), (3, 100)]
    assert [(row.number, row.values) for row in version_rows(own)] == [(1, error_values()), (2, warning_values()), (3, clean_values())]
    assert get_version(district_akm, own, 1).json()["values"] == error_values()
    assert get_version(district_akm, own, 2).json()["score"] == 98
    assert [entry.after["version"] for entry in submission_audit(own) if entry.action == "submission.submit"] == [1, 2, 3]


def test_return_count_nol_bolsa_qayta_yuborishda_izoh_yoq(district_akm: APIClient, own: int) -> None:
    """`note` faqat `returnCount > 0` bo'lsa."""
    fill_and_submit(district_akm, own)
    force(own, "draft")  # qaytarilmagan (returnCount = 0), lekin yana tahrir holatida
    (body,) = submit(district_akm, own)
    assert body["history"][-1]["note"] is None
    assert len(body["versions"]) == 2


# ───────────── boshqaruvchi izohlari hal qilinadi ─────────────


def test_yuborishda_hal_qilinmagan_boshqaruvchi_izohlari_hal_qilinadi(district_akm: APIClient, own: int) -> None:
    fill_and_submit(district_akm, own)
    force(own, "returned", return_count=1)
    first = manager_comment(own, "2/a", "Bu sonni tekshiring")
    second = manager_comment(own, "1/a", "Yig'indi noto'g'ri")
    own_note = comment(district_akm, own, "2/a", "AKM izohi")
    reason = comment(district_akm, own, "1.1/a", "Tatbiq etilmaydi", kind="na_reason")
    assert fetch(district_akm, own)["openComments"] == 2

    save(district_akm, own, with_cells(None, **{"2/a": 6}))
    (body,) = submit(district_akm, own)
    by_id = {item["id"]: item for item in body["comments"]}
    assert by_id[first.pk]["resolved"] is True and by_id[first.pk]["resolvedAt"] is not None
    assert by_id[second.pk]["resolved"] is True
    # boshqa turdagi izohlar o'zgarmaydi
    assert by_id[own_note["id"]] == own_note
    assert by_id[reason["id"]] == reason
    assert body["openComments"] == 0
    assert counts()["comments"] == 4


def test_rad_etilgan_yuborish_boshqaruvchi_izohlariga_tegmaydi(district_akm: APIClient, own: int) -> None:
    note = manager_comment(own, "2/a")
    refused(post_submit(district_akm, [own]))  # bo'sh shakl
    assert fetch(district_akm, own)["openComments"] == 1
    assert fetch(district_akm, own)["comments"][0]["id"] == note.pk
    assert fetch(district_akm, own)["comments"][0]["resolved"] is False


def test_yuborish_boshqa_hisobot_izohlariga_tegmaydi(district_akm: APIClient, own: int, chust_sub: int) -> None:
    theirs = manager_comment(chust_sub, "2/a")
    fill_and_submit(district_akm, own)
    theirs.refresh_from_db()
    assert theirs.resolved is False


# ───────────── audit ─────────────


def test_yuborish_auditi(district_akm: APIClient, own: int) -> None:
    (body,) = submit_after_save(district_akm, own, error_values())
    entry = submission_audit(own)[-1]
    assert entry.action == "submission.submit"
    assert (entry.object_type, entry.object_id) == (SUBMISSION_TYPE, str(own))
    assert (entry.actor.login, entry.role) == ("kosonsoy", "akm")
    assert entry.before == {"status": "draft"}
    assert entry.after == {"status": "submitted", "score": 95, "lateDays": body["lateDays"], "version": 1}
    assert body["lateDays"] == 0


def test_har_bir_hisobot_uchun_alohida_audit_yozuvi(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    save(region_akm, j1, clean_values())
    save(region_akm, j2, error_values())
    submit(region_akm, j1, j2)
    assert [(entry.object_id, entry.after["score"]) for entry in submission_audit() if entry.action == "submission.submit"] == [
        (str(j1), 100),
        (str(j2), 95),
    ]


def test_qayta_yuborish_auditida_avvalgi_holat(district_akm: APIClient, own: int) -> None:
    fill_and_submit(district_akm, own)
    force(own, "returned", return_count=1)
    submit(district_akm, own)
    entry = submission_audit(own)[-1]
    assert (entry.before, entry.after["status"], entry.after["version"]) == ({"status": "returned"}, "submitted", 2)


def test_rad_etilgan_yuborish_audit_qoldirmaydi(district_akm: APIClient, own: int) -> None:
    refused(post_submit(district_akm, [own]))
    assert_error(post_submit(district_akm, [own], confirm=False), 400, "validation_error")
    assert_error(post_submit(district_akm, [MISSING_ID]), 404, "not_found")
    assert audit_actions() == []
    assert (counts()["versions"], counts()["events"]) == (0, 0)


# ───────────── ilgak: hooks.on_submitted ─────────────


def test_on_submitted_har_bir_yuborilgan_hisobot_uchun(
    region_akm: APIClient, world: World, campaign: dict[str, Any], hook_calls: list[tuple[int, bool, str]]
) -> None:
    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    save(region_akm, j1, clean_values())
    save(region_akm, j2, clean_values())
    assert hook_calls == []  # saqlash ilgak chaqirmaydi
    submit(region_akm, j1, j2)
    # yozuvlar saqlangandan keyin chaqiriladi: ilgak ichida holat allaqachon `submitted`
    assert sorted(hook_calls) == sorted([(j1, False, "submitted"), (j2, False, "submitted")])


def test_on_submitted_qayta_yuborishda_resubmitted_true(district_akm: APIClient, own: int, hook_calls: list[tuple[int, bool, str]]) -> None:
    fill_and_submit(district_akm, own)
    force(own, "returned", return_count=1)
    submit(district_akm, own)
    assert hook_calls == [(own, False, "submitted"), (own, True, "submitted")]


def test_rad_etilgan_yuborishda_ilgak_chaqirilmaydi(
    region_akm: APIClient, world: World, campaign: dict[str, Any], hook_calls: list[tuple[int, bool, str]]
) -> None:
    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    save(region_akm, j1, clean_values())
    refused(post_submit(region_akm, [j1, j2]))
    assert_error(post_submit(region_akm, [j1], confirm=False), 400, "validation_error")
    assert_error(post_submit(region_akm, [j1, MISSING_ID]), 404, "not_found")
    assert hook_calls == []


def test_on_submitted_xato_bersa_yuborish_toliq_bekor_boladi(
    region_akm: APIClient, world: World, campaign: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ilgak amal tranzaksiyasi ichida: xato bersa holat, nusxa, hodisa, audit — hech biri qolmaydi (10-bo'lim)."""
    from apps.submissions import hooks

    j1 = sub_id(campaign, world.tree.namangan, world.j1)
    j2 = sub_id(campaign, world.tree.namangan, world.j2)
    save(region_akm, j1, clean_values())
    save(region_akm, j2, clean_values())
    manager_comment(j1, "2/a")
    before = database_state()
    seen: list[int] = []

    def failing(submission: Any, resubmitted: bool) -> None:
        seen.append(submission.pk)
        if len(seen) == 2:
            raise HookFailed("bildirishnoma yozilmadi")

    monkeypatch.setattr(hooks, "on_submitted", failing)
    region_akm.raise_request_exception = False
    r = post_submit(region_akm, [j1, j2])
    assert r.status_code >= 400, r.content
    assert len(seen) == 2
    assert database_state() == before
    assert (stored(j1)["status"], stored(j2)["status"]) == ("draft", "draft")


def test_standart_on_submitted_hech_narsa_qilmaydi(district_akm: APIClient, own: int) -> None:
    from apps.submissions import hooks

    fill_and_submit(district_akm, own)
    before = database_state()
    record = sub_record(own)
    assert hooks.on_submitted(record, False) is None
    assert hooks.on_submitted(record, True) is None
    assert database_state() == before


# ───────────── yuborilgandan keyin ─────────────


def test_yuborilgan_hisobot_qulflanadi(district_akm: APIClient, own: int) -> None:
    submitted = fill_and_submit(district_akm, own)
    assert_error(patch_values(district_akm, own, {"2": {"a": 99}}), 409, "invalid_state")
    assert_error(post_comment(district_akm, own), 409, "invalid_state")
    assert_error(post_attachment(district_akm, own), 409, "invalid_state")
    assert fetch(district_akm, own) == submitted


def test_qotirilgan_natija_keyingi_ozgarishlardan_tasirlanmaydi(
    manager: APIClient, district_akm: APIClient, world: World, own: int
) -> None:
    """7-invariant: global sozlamalar o'zgarishi va shaklning yangi versiyasi qotirilgan natijaga ta'sir qilmaydi."""
    submitted = fill_and_submit(district_akm, own, error_values())
    severity = get_settings(manager)["severity"]
    change_settings(manager, severity={**severity, "error": {**severity["error"], "penalty": 40}}, perRuleCap=50)
    next_version(world.j1, rules=[])

    after = fetch(district_akm, own)
    assert (after["frozenScore"], after["score"], after["findings"]) == (95, submitted["score"], submitted["findings"])
    assert [finding["key"] for finding in after["findings"]] == [ERROR_KEY]
    assert get_version(district_akm, own, 1).json()["score"] == 95
