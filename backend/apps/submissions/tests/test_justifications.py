"""Asoslash: `POST /api/submissions/<id>/justifications`.

Spetsifikatsiya: docs/submissions-spec.md — 4.7 (tana; `409` — yakuniy holat; topilma SERVERDA aniqlanadi: tahrir holatida
jonli tekshiruv, `submitted` / `in_review` da qotirilgan `findings`; asoslanadigan jiddiylik; `201`; almashtirish; audit;
`hooks.on_justified`), 2.6 (asoslash obyekti; bitta kalitga bitta amaldagi asoslash; eskirish — `stale` saqlanmaydi,
hisoblanadi), 4.4 (`validate` dagi `justifications[].state`: `stale` / `orphan` / `status`), 10-bo'lim (ilgak xato bersa amal
bekor bo'ladi), 14-bo'lim (3- va 4-qarorlar).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from .utils import (
    BLOCK_KEY,
    EMPTY_KEY,
    ERROR_KEY,
    JUSTIFICATION_KEYS,
    SUBMISSION_TYPE,
    WARNING_KEY,
    World,
    assert_error,
    audit_actions,
    block_values,
    change_settings,
    clean_values,
    counts,
    database_state,
    error_values,
    fetch,
    fill_and_submit,
    force,
    get_settings,
    justify,
    open_campaign,
    oracle,
    person,
    post_justify,
    save,
    stored,
    sub_id,
    submission_audit,
    submit,
    url_of,
    validate,
    warning_values,
    with_cells,
)

pytestmark = pytest.mark.django_db

SECOND_WARNING_KEY = "J1-R01@1.1/g.x"


class HookFailed(Exception):
    """Bildirishnoma kodi (8-bosqich) xato berganini taqlid qiladi."""


def justification_row(pk: int) -> Any:
    from apps.submissions.models import Justification

    return Justification.objects.get(pk=pk)


def sub_record(pk: int) -> Any:
    from apps.submissions.models import Submission

    return Submission.objects.get(pk=pk)


def decide(pk: int, status: str) -> None:
    """7-bosqich qarorini taqlid qiladi: asoslash holatini to'g'ridan-to'g'ri bazada o'rnatadi."""
    from apps.submissions.models import Justification

    Justification.objects.filter(pk=pk).update(status=status)


def states(body: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(item["findingKey"], item["status"], item["state"]) for item in body["justifications"]]


def two_warnings() -> dict[str, Any]:
    """Ikki katakda ogohlantirish: `1.1/a` va `1.1/g.x` (yig'indilar to'g'ri)."""
    return with_cells(warning_values(), **{"1.1/g.x": 8, "1/g.x": 10})


@pytest.fixture
def hook_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int, str]]:
    """`hooks.on_justified` chaqiruvlari: (hisobot id, asoslash id, hisobot holati)."""
    from apps.submissions import hooks

    calls: list[tuple[int, int, str]] = []

    def on_justified(submission: Any, justification: Any) -> None:
        calls.append((submission.pk, justification.pk, submission.status))

    monkeypatch.setattr(hooks, "on_justified", on_justified)
    return calls


# ───────────── muvaffaqiyat ─────────────


def test_asoslash_yoziladi_rule_id_va_stamp_topilmadan(district_akm: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    save(district_akm, own, warning_values())
    (finding,) = oracle(world.j1, warning_values(), campaign["scoringSnapshot"])[0]
    assert finding["key"] == WARNING_KEY

    r = post_justify(district_akm, own, WARNING_KEY, "Fond inventarizatsiyadan keyin qayta hisoblandi")
    assert r.status_code == 201, r.content
    body = r.json()
    assert set(body) == JUSTIFICATION_KEYS
    assert (body["findingKey"], body["text"], body["status"]) == (WARNING_KEY, "Fond inventarizatsiyadan keyin qayta hisoblandi", "pending")
    assert (body["ruleId"], body["valueStamp"]) == ("J1-R01", finding["stamp"])  # mijozdan emas, topilmadan
    assert body["author"] == person("kosonsoy")
    assert (body["decidedAt"], body["decidedBy"], body["decisionNote"]) == (None, None, None)
    assert body["createdAt"].endswith("+05:00")
    assert fetch(district_akm, own)["justifications"] == [body]


def test_asoslash_version_ni_oshirmaydi(district_akm: APIClient, own: int) -> None:
    saved = save(district_akm, own, warning_values())
    justify(district_akm, own)
    body = fetch(district_akm, own)
    assert (body["version"], body["status"], body["values"]) == (saved["version"], "draft", warning_values())
    assert (body["findings"], body["score"]) == ([], None)  # asoslash hech narsani qotirmaydi


def test_bir_necha_topilmaga_alohida_asoslashlar_yozilish_tartibida(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, two_warnings())
    second = justify(district_akm, own, SECOND_WARNING_KEY, "Ikkinchi katak sababi")
    first = justify(district_akm, own, WARNING_KEY, "Birinchi katak sababi")
    assert fetch(district_akm, own)["justifications"] == [second, first]
    assert first["valueStamp"] != second["valueStamp"]


@pytest.mark.parametrize("length", [3, 2000])
def test_matn_uzunligi_chegaralari(district_akm: APIClient, own: int, length: int) -> None:
    save(district_akm, own, warning_values())
    assert justify(district_akm, own, WARNING_KEY, "s" * length)["text"] == "s" * length


def test_matn_chetidagi_boshliqlar_hisobga_olinmaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    assert justify(district_akm, own, WARNING_KEY, "  Sababi bor \n")["text"].strip() == "Sababi bor"
    body = assert_error(post_justify(district_akm, own, WARNING_KEY, "  ab  "), 400, "validation_error")  # 2 ta belgi
    assert "text" in body["errors"]


# ───────────── holat ─────────────


@pytest.mark.parametrize("status", ["not_started", "draft", "returned"])
def test_tahrir_holatlarida_jonli_topilmaga_asoslash(district_akm: APIClient, own: int, hook_calls: list[Any], status: str) -> None:
    save(district_akm, own, warning_values())
    force(own, status)
    assert justify(district_akm, own)["status"] == "pending"
    assert stored(own)["status"] == status
    assert hook_calls == []  # tahrir holatida ilgak chaqirilmaydi


@pytest.mark.parametrize("status", ["accepted", "missed"])
def test_yakunlangan_hisobotga_asoslash_yozilmaydi(district_akm: APIClient, own: int, hook_calls: list[Any], status: str) -> None:
    fill_and_submit(district_akm, own, warning_values())
    force(own, status)
    before = database_state()
    body = assert_error(post_justify(district_akm, own), 409, "invalid_state")
    assert "Hisobot yakunlangan — asoslash yozib bo'lmaydi" in body["detail"]
    assert database_state() == before
    assert hook_calls == []


def test_tartib_holat_tanadan_oldin(district_akm: APIClient, own: int) -> None:
    force(own, "accepted")
    assert_error(post_justify(district_akm, own, "", ""), 409, "invalid_state")


# ───────────── topilma serverda aniqlanadi ─────────────


def test_bunday_kalitli_topilma_bolmasa_400(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, clean_values())  # topilma yo'q
    before = database_state()
    for key in (WARNING_KEY, "J1-R01@2/a", "J9-R01@1.1/a", "yoq", "J1-R01"):
        body = assert_error(post_justify(district_akm, own, key), 400, "validation_error")
        assert "findingKey" in body["errors"], key
    assert database_state() == before


def test_topilma_saqlangan_qiymatlar_boyicha_aniqlanadi(district_akm: APIClient, own: int) -> None:
    """Mijoz «topilma bor» deb da'vo qila olmaydi: faqat bazadagi saqlangan qiymatlar hisobga olinadi."""
    assert "findingKey" in assert_error(post_justify(district_akm, own), 400, "validation_error")["errors"]  # hali bo'sh
    save(district_akm, own, warning_values())
    assert justify(district_akm, own)["findingKey"] == WARNING_KEY


@pytest.mark.parametrize(
    ("make_values", "key"),
    [(error_values, ERROR_KEY), (block_values, BLOCK_KEY), (dict, EMPTY_KEY)],
    ids=["xato", "bloklovchi", "bosh-shakl"],
)
def test_asoslanmaydigan_jiddiylikdagi_topilma_400(district_akm: APIClient, own: int, make_values: Any, key: str) -> None:
    """Standart sozlamalarda faqat ogohlantirish (`warning`) asoslanadi."""
    values = make_values()
    if values:
        save(district_akm, own, values)
    assert key in [finding["key"] for finding in validate(district_akm, own)["findings"]]  # topilma haqiqatan bor
    before = database_state()
    body = assert_error(post_justify(district_akm, own, key), 400, "validation_error")
    assert "findingKey" in body["errors"]
    assert database_state() == before


@pytest.mark.parametrize("extra", [{"ruleId": "J1-R01"}, {"valueStamp": "abc123"}, {"status": "accepted"}, {"nomalum": 1}])
def test_mijoz_rule_id_stamp_yoki_holat_yubora_olmaydi(district_akm: APIClient, own: int, extra: dict[str, Any]) -> None:
    """14-bo'lim 3-qaror: `ruleId` va `valueStamp` mijozdan olinmaydi — tanada bunday kalit `400`."""
    save(district_akm, own, warning_values())
    before = database_state()
    r = district_akm.post(url_of(own, "justifications"), {"findingKey": WARNING_KEY, "text": "Sababi bor", **extra}, format="json")
    assert_error(r, 400, "validation_error")
    assert database_state() == before


def test_qaytarilgan_hisobotda_jonli_topilma_qotirilgani_emas(district_akm: APIClient, own: int) -> None:
    """Tahrir holatida topilma joriy saqlangan qiymatlardan: oldingi yuborishdagi (qotirilgan) topilma endi yo'q bo'lsa — `400`."""
    submitted = fill_and_submit(district_akm, own, warning_values())
    assert [finding["key"] for finding in submitted["findings"]] == [WARNING_KEY]
    force(own, "returned", return_count=1)

    save(district_akm, own, two_warnings() | {"1.1": {"a": 1, "g.x": 8, "g.y": 1}, "1": {"a": 3, "g.x": 10, "g.y": 3}})
    # endi `1.1/a` to'g'ri (qotirilgan topilma yo'qoldi), `1.1/g.x` — yangi jonli topilma
    assert "findingKey" in assert_error(post_justify(district_akm, own, WARNING_KEY), 400, "validation_error")["errors"]
    assert justify(district_akm, own, SECOND_WARNING_KEY)["ruleId"] == "J1-R01"
    assert [finding["key"] for finding in fetch(district_akm, own)["findings"]] == [WARNING_KEY]  # qotirilgani joyida


# ───────────── yuborilgan hisobot: qotirilgan topilma + ilgak ─────────────


def test_yuborilgan_hisobotda_qotirilgan_topilmaga_asoslash(district_akm: APIClient, own: int, hook_calls: list[Any]) -> None:
    submitted = fill_and_submit(district_akm, own, warning_values())
    (finding,) = submitted["findings"]
    body = justify(district_akm, own, WARNING_KEY, "Yuborilgandan keyin yozilgan asos")
    assert (body["status"], body["ruleId"], body["valueStamp"]) == ("pending", finding["ruleId"], finding["stamp"])
    assert hook_calls == [(own, body["id"], "submitted")]

    after = fetch(district_akm, own)
    assert (after["status"], after["version"]) == ("submitted", submitted["version"])
    assert (after["findings"], after["frozenScore"]) == (submitted["findings"], submitted["frozenScore"])


def test_korib_chiqilayotgan_hisobotga_ham_asoslash_va_ilgak(district_akm: APIClient, own: int, hook_calls: list[Any]) -> None:
    fill_and_submit(district_akm, own, warning_values())
    force(own, "in_review")
    body = justify(district_akm, own)
    assert hook_calls == [(own, body["id"], "in_review")]


def test_yuborilgan_hisobotda_qotirilmagan_topilma_400(district_akm: APIClient, own: int, hook_calls: list[Any]) -> None:
    fill_and_submit(district_akm, own, clean_values())  # qotirilgan topilma yo'q
    before = database_state()
    assert "findingKey" in assert_error(post_justify(district_akm, own, WARNING_KEY), 400, "validation_error")["errors"]
    assert database_state() == before
    assert hook_calls == []


def test_yuborilgan_hisobotda_qotirilgan_xato_asoslanmaydi(district_akm: APIClient, own: int) -> None:
    submitted = fill_and_submit(district_akm, own, error_values())
    assert [finding["key"] for finding in submitted["findings"]] == [ERROR_KEY]
    assert "findingKey" in assert_error(post_justify(district_akm, own, ERROR_KEY), 400, "validation_error")["errors"]


def test_on_justified_xato_bersa_asoslash_saqlanmaydi(district_akm: APIClient, own: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ilgak amal tranzaksiyasi ichida: xato bersa asoslash ham, audit ham qolmaydi (10-bo'lim)."""
    from apps.submissions import hooks

    fill_and_submit(district_akm, own, warning_values())
    before = database_state()

    def failing(submission: Any, justification: Any) -> None:
        raise HookFailed("bildirishnoma yozilmadi")

    monkeypatch.setattr(hooks, "on_justified", failing)
    district_akm.raise_request_exception = False
    r = post_justify(district_akm, own)
    assert r.status_code >= 400, r.content
    assert database_state() == before
    assert fetch(district_akm, own)["justifications"] == []


def test_standart_on_justified_hech_narsa_qilmaydi(district_akm: APIClient, own: int) -> None:
    """8-bosqichgacha ilgak bo'sh: asoslash yoziladi, boshqa hech narsa o'zgarmaydi."""
    from apps.submissions import hooks

    fill_and_submit(district_akm, own, warning_values())
    body = justify(district_akm, own)
    before = database_state()
    assert hooks.on_justified(sub_record(own), justification_row(body["id"])) is None  # imzo: (submission, justification)
    assert database_state() == before
    assert justification_row(body["id"]).status == "pending"


# ───────────── tana ─────────────


@pytest.mark.parametrize("text", ["", "  ", "ab", " a ", "x" * 2001, None, ["sabab"], {"t": 1}])
def test_text_3_dan_2000_belgigacha(district_akm: APIClient, own: int, text: Any) -> None:
    save(district_akm, own, warning_values())
    before = database_state()
    body = assert_error(post_justify(district_akm, own, WARNING_KEY, text), 400, "validation_error")
    assert "text" in body["errors"]
    assert database_state() == before


def test_finding_key_va_text_majburiy(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    url = url_of(own, "justifications")
    assert "findingKey" in assert_error(district_akm.post(url, {"text": "Sababi bor"}, format="json"), 400, "validation_error")["errors"]
    assert "text" in assert_error(district_akm.post(url, {"findingKey": WARNING_KEY}, format="json"), 400, "validation_error")["errors"]
    assert {"findingKey", "text"} <= set(assert_error(district_akm.post(url, {}, format="json"), 400, "validation_error")["errors"])
    assert counts()["justifications"] == 0


@pytest.mark.parametrize("key", ["", None, 5, [WARNING_KEY], {"key": WARNING_KEY}])
def test_finding_key_matn_bolishi_kerak(district_akm: APIClient, own: int, key: Any) -> None:
    save(district_akm, own, warning_values())
    body = assert_error(post_justify(district_akm, own, key), 400, "validation_error")
    assert "findingKey" in body["errors"]
    assert counts()["justifications"] == 0


# ───────────── asoslanadigan jiddiylik — e'lon sozlamalaridan ─────────────


def test_justifiable_bayrogi_elon_sozlamalaridan(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """`error` ga `justifiable: true` berilgan, `warning` da bayroq yo'q: endi xato asoslanadi, ogohlantirish — yo'q."""
    severity = get_settings(manager)["severity"]
    change_settings(
        manager,
        severity={
            **severity,
            "error": {**severity["error"], "justifiable": True},
            "warning": {key: value for key, value in severity["warning"].items() if key != "justifiable"},
        },
    )
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    save(district_akm, own, with_cells(warning_values(), **{"1/g.x": 9}))  # 1 ta xato + 1 ta ogohlantirish

    assert justify(district_akm, own, "J1-AUTO-SUM-1@1/g.x")["status"] == "pending"
    assert "findingKey" in assert_error(post_justify(district_akm, own, WARNING_KEY), 400, "validation_error")["errors"]


def test_bayroq_hech_birida_bolmasa_faqat_ogohlantirish_asoslanadi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    severity = get_settings(manager)["severity"]
    change_settings(manager, severity={name: {k: v for k, v in item.items() if k != "justifiable"} for name, item in severity.items()})
    campaign = open_campaign(manager, [world.j1])
    assert all("justifiable" not in item for item in campaign["scoringSnapshot"]["severity"].values())
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    save(district_akm, own, with_cells(warning_values(), **{"1/g.x": 9}))

    assert justify(district_akm, own, WARNING_KEY)["status"] == "pending"
    assert "findingKey" in assert_error(post_justify(district_akm, own, "J1-AUTO-SUM-1@1/g.x"), 400, "validation_error")["errors"]


def test_elondan_keyingi_sozlama_ozgarishi_asoslanadiganlikka_tasir_qilmaydi(
    manager: APIClient, district_akm: APIClient, world: World
) -> None:
    campaign = open_campaign(manager, [world.j1])
    own = sub_id(campaign, world.tree.kosonsoy, world.j1)
    severity = get_settings(manager)["severity"]
    change_settings(
        manager,
        severity={
            **severity,
            "error": {**severity["error"], "justifiable": True},
            "warning": {**severity["warning"], "justifiable": False},
        },
    )
    save(district_akm, own, with_cells(warning_values(), **{"1/g.x": 9}))
    assert justify(district_akm, own, WARNING_KEY)["status"] == "pending"  # e'lon paytidagi sozlama bo'yicha
    assert "findingKey" in assert_error(post_justify(district_akm, own, "J1-AUTO-SUM-1@1/g.x"), 400, "validation_error")["errors"]


# ───────────── almashtirish ─────────────


def test_shu_kalitga_yangi_asoslash_eskisini_almashtiradi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    old = justify(district_akm, own, WARNING_KEY, "Birinchi asos")
    new = justify(district_akm, own, WARNING_KEY, "Aniqlashtirilgan asos")
    assert new["id"] != old["id"]

    assert fetch(district_akm, own)["justifications"] == [new]  # javoblarda faqat amaldagisi
    assert counts()["justifications"] == 2  # eskisi o'chirilmagan (14-bo'lim 4-qaror)
    assert justification_row(old["id"]).superseded_at is not None
    assert justification_row(old["id"]).text == "Birinchi asos"
    assert justification_row(new["id"]).superseded_at is None
    assert [item["id"] for item in validate(district_akm, own)["justifications"]] == [new["id"]]


def test_qaror_berilgan_asoslash_ham_almashtiriladi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    for decision in ("accepted", "rejected"):
        old = justify(district_akm, own, WARNING_KEY, f"Avvalgi asos ({decision})")
        decide(old["id"], decision)
        new = justify(district_akm, own, WARNING_KEY, "Yangi asos")
        assert new["status"] == "pending"
        assert (new["decidedAt"], new["decidedBy"], new["decisionNote"]) == (None, None, None)
        assert justification_row(old["id"]).superseded_at is not None
        assert justification_row(old["id"]).status == decision  # eski yozuvning o'zi o'zgarmagan
        assert fetch(district_akm, own)["justifications"] == [new]


def test_almashtirish_boshqa_kalitdagi_asoslashga_tegmaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, two_warnings())
    other = justify(district_akm, own, SECOND_WARNING_KEY, "Boshqa katak")
    justify(district_akm, own, WARNING_KEY, "Birinchi")
    latest = justify(district_akm, own, WARNING_KEY, "Ikkinchi")
    assert fetch(district_akm, own)["justifications"] == [other, latest]
    assert justification_row(other["id"]).superseded_at is None


def test_almashtirish_boshqa_hisobotdagi_asoslashga_tegmaydi(
    district_akm: APIClient, neighbour_akm: APIClient, own: int, chust_sub: int
) -> None:
    save(neighbour_akm, chust_sub, warning_values())
    theirs = justify(neighbour_akm, chust_sub)
    save(district_akm, own, warning_values())
    justify(district_akm, own)
    justify(district_akm, own)
    assert justification_row(theirs["id"]).superseded_at is None
    assert fetch(neighbour_akm, chust_sub)["justifications"] == [theirs]


# ───────────── eskirish: `validate` dagi `state` ─────────────


def test_qiymat_ozgarmagan_bolsa_state_status_ning_ozi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    created = justify(district_akm, own)
    assert states(validate(district_akm, own)) == [(WARNING_KEY, "pending", "pending")]
    for decision in ("accepted", "rejected"):
        decide(created["id"], decision)
        assert states(validate(district_akm, own)) == [(WARNING_KEY, decision, decision)]


def test_qiymat_ozgarsa_asoslash_eskiradi_stale(district_akm: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    """Shu kalitli topilma hali bor, lekin qiymati (muhri) boshqa: asoslash endi bu qiymatni asoslamaydi."""
    save(district_akm, own, warning_values(7))
    created = justify(district_akm, own)
    save(district_akm, own, warning_values(8))  # o'sha katak, boshqa qiymat

    (finding,) = oracle(world.j1, warning_values(8), campaign["scoringSnapshot"])[0]
    assert finding["key"] == WARNING_KEY and finding["stamp"] != created["valueStamp"]
    body = validate(district_akm, own)
    assert states(body) == [(WARNING_KEY, "pending", "stale")]
    assert body["justifications"][0]["id"] == created["id"]

    # `stale` saqlanmaydi — hisoblanadi: yozuvning o'zi avvalgidek
    assert fetch(district_akm, own)["justifications"] == [created]
    row = justification_row(created["id"])
    assert (row.status, row.value_stamp, row.superseded_at) == ("pending", created["valueStamp"], None)


def test_qiymat_avvalgi_holiga_qaytsa_asoslash_yana_amalda(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values(7))
    justify(district_akm, own)
    save(district_akm, own, warning_values(8))
    assert states(validate(district_akm, own))[0][2] == "stale"
    save(district_akm, own, warning_values(7))
    assert states(validate(district_akm, own))[0][2] == "pending"


def test_qabul_qilingan_asoslash_ham_eskiradi_rad_etilgani_esa_yoq(district_akm: APIClient, own: int) -> None:
    """`engine.justification_state`: holati `rejected` bo'lmasa va muhr farq qilsa — `stale`."""
    save(district_akm, own, warning_values(7))
    created = justify(district_akm, own)
    save(district_akm, own, warning_values(8))

    decide(created["id"], "accepted")
    assert states(validate(district_akm, own)) == [(WARNING_KEY, "accepted", "stale")]
    decide(created["id"], "rejected")
    assert states(validate(district_akm, own)) == [(WARNING_KEY, "rejected", "rejected")]


def test_topilma_yoqolsa_state_orphan(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    created = justify(district_akm, own)
    save(district_akm, own, clean_values())  # ogohlantirish tuzatildi
    body = validate(district_akm, own)
    assert body["findings"] == []
    assert states(body) == [(WARNING_KEY, "pending", "orphan")]
    assert fetch(district_akm, own)["justifications"] == [created]  # yozuv o'chmaydi


def test_state_tanada_berilgan_qiymatlar_boyicha_hisoblanadi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values(7))
    justify(district_akm, own)
    assert states(validate(district_akm, own, values=warning_values(7)))[0][2] == "pending"
    assert states(validate(district_akm, own, values=warning_values(9)))[0][2] == "stale"
    assert states(validate(district_akm, own, values=clean_values()))[0][2] == "orphan"


def test_eskirgan_asoslash_ornida_yangisi_yozilsa_yangi_muhr_bilan(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values(7))
    old = justify(district_akm, own)
    save(district_akm, own, warning_values(8))
    new = justify(district_akm, own, WARNING_KEY, "Yangi qiymat uchun asos")
    assert new["valueStamp"] != old["valueStamp"]
    assert states(validate(district_akm, own)) == [(WARNING_KEY, "pending", "pending")]
    assert fetch(district_akm, own)["justifications"] == [new]


def test_har_bir_asoslash_oz_topilmasi_boyicha_baholanadi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, two_warnings())
    justify(district_akm, own, WARNING_KEY)
    justify(district_akm, own, SECOND_WARNING_KEY)
    # `1.1/a` qiymati o'zgardi (9), `1.1/g.x` tuzatildi
    changed = with_cells(warning_values(9), **{"1.1/g.x": 1, "1/g.x": 3})
    save(district_akm, own, changed)
    assert states(validate(district_akm, own)) == [(WARNING_KEY, "pending", "stale"), (SECOND_WARNING_KEY, "pending", "orphan")]


# ───────────── yuborish asoslashlarni o'zgartirmaydi ─────────────


def test_yuborishda_asoslashlar_ozgarmaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    created = justify(district_akm, own)
    (body,) = submit(district_akm, own)
    assert body["justifications"] == [created]
    row = justification_row(created["id"])
    assert (row.status, row.value_stamp, row.superseded_at) == ("pending", created["valueStamp"], None)


# ───────────── audit ─────────────


def test_asoslash_auditi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    justify(district_akm, own)
    entry = submission_audit(own)[-1]
    assert entry.action == "submission.justify"
    assert (entry.object_type, entry.object_id) == (SUBMISSION_TYPE, str(own))
    assert (entry.actor.login, entry.role) == ("kosonsoy", "akm")
    assert audit_actions(own).count("submission.justify") == 1


def test_har_bir_asoslash_alohida_audit_yozuvi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, warning_values())
    justify(district_akm, own)
    justify(district_akm, own)  # almashtirish ham — alohida amal
    assert audit_actions(own).count("submission.justify") == 2


def test_rad_etilgan_asoslash_audit_qoldirmaydi(district_akm: APIClient, own: int) -> None:
    save(district_akm, own, error_values())
    assert_error(post_justify(district_akm, own, ERROR_KEY), 400, "validation_error")
    assert_error(post_justify(district_akm, own, WARNING_KEY), 400, "validation_error")
    assert_error(post_justify(district_akm, own, ERROR_KEY, "ab"), 400, "validation_error")
    assert "submission.justify" not in audit_actions()
    assert counts()["justifications"] == 0
