"""E'lon ilgaklarining hisobotlar qismi va `campaigns` dagi shu bosqich o'zgarishlari.

Spetsifikatsiya: docs/submissions-spec.md — 8-bo'lim (`on_closed` → `missed`; `on_extended` → `missed` qayta ochiladi;
`remaining_org_ids`; `report_rows`), 9-bo'lim (qotgan qamrov — `coverage.current`; monitoring `statusCounts`; yopish-preview
sonlari; eslatma nishonlari), 7-bo'lim («ommaviy o'tishlar uchun alohida audit yozuvi yozilmaydi»), 12-bo'lim
(20-invariant); docs/campaigns-spec.md — 3-bo'lim («Qotgan qamrov»), 5.6–5.10, 7-bo'lim.

`on_published` — `test_creation_on_publish.py` da.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.campaigns import coverage, hooks
from apps.core.models import AuditLog
from apps.organizations.models import Organization
from apps.organizations.tests.utils import DISTRICT, T_DISTRICT, make_org

from .utils import (
    DAY,
    EDITABLE,
    EVENT_KEYS,
    LOCKED,
    MISSING_ID,
    STATUSES,
    World,
    assert_error,
    attach,
    audit_actions,
    campaign_obj,
    clean_values,
    close_campaign,
    close_preview,
    comment,
    counts,
    create_draft,
    database_state,
    error_values,
    event_pairs,
    extend,
    fetch,
    fetch_campaign,
    fill_and_submit,
    force,
    iso,
    monitoring,
    open_campaign,
    open_dates,
    parse_time,
    person,
    post_close_campaign,
    post_remind,
    save,
    stored,
    sub_id,
    submissions_of,
)

pytestmark = pytest.mark.django_db

CLOSED_NOTE = "E'lon yopildi — hisobot yuborilmagan"
REASON = "Texnik nosozlik tufayli"
CAMPAIGN_URL = "/api/campaigns"


class HookFailed(Exception):
    """Ilgakdan keyingi kutilmagan xatoni taqlid qiladi."""


def zero_counts(**over: int) -> dict[str, int]:
    return {**dict.fromkeys(STATUSES, 0), **over}


def by_org(campaign: Any, world: World) -> dict[str, int]:
    """Namunaviy e'londagi J1 hisobotlari: tashkilot nomi → hisobot id."""
    t = world.tree
    orgs = {"namangan": t.namangan, "chust": t.chust, "kosonsoy": t.kosonsoy, "buxoro": t.buxoro, "kogon": t.kogon, "olot": t.olot}
    return {name: sub_id(campaign, org, world.j1) for name, org in orgs.items()}


def archive(org: Organization) -> None:
    Organization.objects.filter(pk=org.pk).update(status="archived")


def new_org(world: World) -> Organization:
    t = world.tree
    return make_org("Pop tuman axborot-kutubxona markazi", "Pop TAKM", T_DISTRICT, DISTRICT, t.nm, t.namangan)


# ───────────── on_closed: yuborilmaganlar → missed ─────────────


@pytest.mark.parametrize("status", EDITABLE)
def test_yopilganda_tahrir_holatidagi_hisobot_missed_boladi(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int, status: str
) -> None:
    save(district_akm, own, error_values())
    force(own, status)
    before = stored(own)

    close_campaign(manager, campaign["id"])
    after = stored(own)
    assert after["status"] == "missed"
    assert after["version"] == before["version"] + 1
    assert after["values"] == error_values()  # qiymatlar saqlanib qoladi
    assert (after["frozen_score"], after["score"], after["findings"]) == (before["frozen_score"], before["score"], before["findings"])
    assert event_pairs(own)[-1] == (status, "missed")


def test_missed_hodisasi_yopgan_boshqaruvchi_nomidan(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    closed = close_campaign(manager, campaign["id"])
    body = fetch(district_akm, own)
    (event,) = body["history"]
    assert set(event) == EVENT_KEYS
    assert (event["from"], event["to"], event["note"]) == ("not_started", "missed", CLOSED_NOTE)
    assert (event["by"], event["byRole"]) == (person(), "manager")
    assert (event["score"], event["cells"]) == (None, [])
    assert abs((parse_time(event["at"]) - parse_time(closed["closedAt"])).total_seconds()) <= 5
    assert (body["status"], body["editable"]) == ("missed", False)


def test_yopilganda_qaytarilgan_hisobotning_qotirilgan_natijasi_ozgarmaydi(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    submitted = fill_and_submit(district_akm, own, error_values())
    force(own, "returned", return_count=1)
    close_campaign(manager, campaign["id"])
    body = fetch(district_akm, own)
    assert body["status"] == "missed"
    assert (body["frozenScore"], body["score"], body["findings"]) == (95, submitted["score"], submitted["findings"])
    assert (body["returnCount"], body["lateDays"], body["firstSubmittedAt"]) == (1, submitted["lateDays"], submitted["firstSubmittedAt"])
    assert len(body["versions"]) == 1


@pytest.mark.parametrize("status", LOCKED)
def test_yopilganda_yuborilgan_hisobotlarga_tegilmaydi(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int, status: str
) -> None:
    fill_and_submit(district_akm, own)
    force(own, status)
    before, events = stored(own), event_pairs(own)
    close_campaign(manager, campaign["id"])
    assert stored(own) == before  # holat ham, `version` ham, `updated_at` ham
    assert event_pairs(own) == events


def test_yopish_barcha_yuborilmagan_hisobotlarni_missed_qiladi(
    manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, campaign: dict[str, Any], own: int, chust_sub: int
) -> None:
    fill_and_submit(district_akm, own)
    save(neighbour_akm, chust_sub, clean_values())  # qoralama
    close_campaign(manager, campaign["id"])
    statuses = {s.pk: s.status for s in submissions_of(campaign)}
    assert statuses[own] == "submitted"
    assert statuses[chust_sub] == "missed"
    assert sorted(statuses.values()) == ["missed"] * 7 + ["submitted"]
    assert counts()["events"] == 2 + 1 + 7  # Kosonsoy: draft, submitted; Chust: draft; 7 ta `→ missed`


def test_yopish_boshqa_elon_hisobotlariga_tegmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    other = open_campaign(manager, [world.j1], period="2026-Q1")
    close_campaign(manager, campaign["id"])
    assert {s.status for s in submissions_of(other)} == {"not_started"}
    assert {s.version for s in submissions_of(other)} == {1}
    assert {s.status for s in submissions_of(campaign)} == {"missed"}


def test_ommaviy_missed_uchun_alohida_audit_yozuvi_yoq(manager: APIClient, campaign: dict[str, Any]) -> None:
    """7-bo'lim: `→ missed` ni e'lon amalining yozuvi (`campaign.close`) qamraydi; har hisobotda esa hodisa qoladi."""
    close_campaign(manager, campaign["id"])
    assert audit_actions() == []
    assert AuditLog.objects.filter(action="campaign.close", object_id=str(campaign["id"])).count() == 1
    assert counts()["events"] == 8


def test_on_closed_xato_bersa_hisobotlar_ham_elon_ham_ozgarmaydi(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    save(district_akm, own, clean_values())
    before = database_state()
    real = hooks.on_closed
    seen: list[str] = []

    def failing(obj: Any) -> None:
        real(obj)
        seen.append(stored(own)["status"])
        raise HookFailed("bildirishnoma yozilmadi")

    monkeypatch.setattr(hooks, "on_closed", failing)
    manager.raise_request_exception = False
    r = post_close_campaign(manager, campaign["id"])
    assert r.status_code >= 400, r.content
    assert seen == ["missed"]  # tranzaksiya ichida o'zgargan edi …
    assert database_state() == before  # … lekin bekor bo'ldi
    assert fetch_campaign(manager, campaign["id"])["status"] == "published"


def test_tasdiq_soralganda_hisobotlar_ozgarmaydi(manager: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, parse_time(campaign["deadline"]) + 3 * DAY)
    before = database_state()
    assert_error(post_close_campaign(manager, campaign["id"]), 409, "confirmation_required")
    assert database_state() == before
    close_campaign(manager, campaign["id"], includeExtended=True)
    assert stored(own)["status"] == "missed"


def test_standart_on_closed_idempotent(manager: APIClient, campaign: dict[str, Any], own: int) -> None:
    """Ilgak qayta chaqirilsa: allaqachon `missed` bo'lgan hisobotlar qayta o'zgarmaydi."""
    close_campaign(manager, campaign["id"])
    before = database_state()
    hooks.on_closed(campaign_obj(campaign["id"]))
    assert database_state() == before


# ───────────── on_extended: missed → not_started (20-invariant) ─────────────


def test_umumiy_uzaytirish_barcha_missed_hisobotlarni_qayta_ochadi(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int, chust_sub: int, foreign_sub: int
) -> None:
    save(district_akm, own, error_values())
    note = comment(district_akm, own)
    file = attach(district_akm, own)
    for pk in (own, chust_sub, foreign_sub):
        force(pk, "missed")
    version = stored(own)["version"]

    extend(manager, campaign["id"], None, parse_time(campaign["deadline"]) + 5 * DAY, REASON)

    for pk in (own, chust_sub, foreign_sub):
        assert stored(pk)["status"] == "not_started"
        assert event_pairs(pk)[-1] == ("missed", "not_started")
    body = fetch(district_akm, own)
    assert body["version"] == version + 1
    # qiymatlar, izohlar, fayllar joyida qoladi
    assert (body["values"], body["comments"], body["attachments"]) == (error_values(), [note], [file])
    assert body["editable"] is True

    event = body["history"][-1]
    assert set(event) == EVENT_KEYS
    assert (event["from"], event["to"], event["note"]) == ("missed", "not_started", f"Muddat uzaytirildi: {REASON}")
    assert (event["by"], event["byRole"]) == (person(), "manager")


def test_alohida_uzaytirish_faqat_shu_tashkilotnikini_qayta_ochadi(
    manager: APIClient, region_akm: APIClient, world: World, campaign: dict[str, Any], own: int, chust_sub: int
) -> None:
    t = world.tree
    region_j1, region_j2 = sub_id(campaign, t.namangan, world.j1), sub_id(campaign, t.namangan, world.j2)
    for pk in (own, chust_sub, region_j1, region_j2):
        force(pk, "missed")

    extend(manager, campaign["id"], t.namangan.pk, parse_time(campaign["deadline"]) + 2 * DAY, "Viloyat AKM so'rovi bo'yicha")
    assert (stored(region_j1)["status"], stored(region_j2)["status"]) == ("not_started", "not_started")  # tashkilotning BARCHA shakllari
    assert (stored(own)["status"], stored(chust_sub)["status"]) == ("missed", "missed")  # boshqalarniki — yo'q
    assert event_pairs(own) == [] and event_pairs(chust_sub) == []
    assert fetch(region_akm, region_j1)["history"][-1]["note"] == "Muddat uzaytirildi: Viloyat AKM so'rovi bo'yicha"

    extend(manager, campaign["id"], t.kosonsoy.pk, parse_time(campaign["deadline"]) + 2 * DAY)
    assert (stored(own)["status"], stored(chust_sub)["status"]) == ("not_started", "missed")


@pytest.mark.parametrize("status", [s for s in STATUSES if s != "missed"])
def test_uzaytirish_missed_bolmagan_hisobotlarga_tegmaydi(manager: APIClient, campaign: dict[str, Any], own: int, status: str) -> None:
    force(own, status)
    before = stored(own)
    extend(manager, campaign["id"], None, parse_time(campaign["deadline"]) + DAY)
    assert stored(own) == before
    assert event_pairs(own) == []
    assert counts()["events"] == 0


def test_qayta_ochilgan_hisobotni_toldirib_yuborsa_boladi(
    manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    save(district_akm, own, clean_values())
    force(own, "missed")
    extend(manager, campaign["id"], None, parse_time(campaign["deadline"]) + 5 * DAY)
    reopened = fetch(district_akm, own)
    assert (reopened["status"], reopened["values"]) == ("not_started", clean_values())

    body = fill_and_submit(district_akm, own, error_values())
    assert (body["status"], body["frozenScore"]) == ("submitted", 95)
    assert [(event["from"], event["to"]) for event in body["history"]][-3:] == [
        ("missed", "not_started"),
        ("not_started", "draft"),
        ("draft", "submitted"),
    ]


def test_qayta_ochish_uchun_alohida_audit_yozuvi_yoq(manager: APIClient, campaign: dict[str, Any], own: int) -> None:
    force(own, "missed")
    extend(manager, campaign["id"], None, parse_time(campaign["deadline"]) + DAY)
    assert audit_actions() == []
    assert AuditLog.objects.filter(action="campaign.extend", object_id=str(campaign["id"])).count() == 1


def test_on_extended_xato_bersa_hisobotlar_qayta_ochilmaydi(
    manager: APIClient, campaign: dict[str, Any], own: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    force(own, "missed")
    before = database_state()
    real = hooks.on_extended

    def failing(obj: Any, extension: Any) -> None:
        real(obj, extension)
        raise HookFailed("bildirishnoma yozilmadi")

    monkeypatch.setattr(hooks, "on_extended", failing)
    manager.raise_request_exception = False
    body = {"orgId": None, "deadline": iso(parse_time(campaign["deadline"]) + DAY), "reason": REASON}
    r = manager.post(f"{CAMPAIGN_URL}/{campaign['id']}/extend", body, format="json")
    assert r.status_code >= 400, r.content
    assert database_state() == before
    assert stored(own)["status"] == "missed"


def test_rad_etilgan_uzaytirish_hisobotlarni_qayta_ochmaydi(manager: APIClient, campaign: dict[str, Any], own: int) -> None:
    force(own, "missed")
    before = database_state()
    deadline = parse_time(campaign["deadline"])
    body = {"orgId": None, "deadline": iso(deadline - DAY), "reason": REASON}  # amaldagidan oldin
    assert_error(manager.post(f"{CAMPAIGN_URL}/{campaign['id']}/extend", body, format="json"), 400, "validation_error")
    assert database_state() == before


# ───────────── remaining_org_ids — «ishi qolgan» tashkilotlar ─────────────


def test_remaining_org_ids_tahrir_holatidagi_hisoboti_borlar(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    subs = by_org(campaign, world)
    force(subs["kosonsoy"], "submitted")
    force(subs["chust"], "accepted")
    force(subs["kogon"], "draft")
    force(subs["olot"], "returned")
    force(subs["buxoro"], "in_review")  # Buxoroning J2 si hali `not_started`
    force(sub_id(campaign, t.namangan, world.j1), "submitted")
    force(sub_id(campaign, t.namangan, world.j2), "missed")

    obj = campaign_obj(campaign["id"])
    asked = [t.olot.pk, t.kosonsoy.pk, t.buxoro.pk, t.chust.pk, t.namangan.pk, t.kogon.pk]
    assert list(hooks.remaining_org_ids(obj, asked)) == [t.olot.pk, t.buxoro.pk, t.kogon.pk]  # berilgan tartibda
    assert list(hooks.remaining_org_ids(obj, list(reversed(asked)))) == [t.kogon.pk, t.buxoro.pk, t.olot.pk]
    assert list(hooks.remaining_org_ids(obj, [])) == []
    assert list(hooks.remaining_org_ids(obj, [t.kosonsoy.pk, t.national.pk, MISSING_ID])) == []


def test_remaining_org_ids_bitta_shakli_qolgan_bolsa_ham(region_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    obj = campaign_obj(campaign["id"])
    fill_and_submit(region_akm, sub_id(campaign, t.namangan, world.j1))
    assert list(hooks.remaining_org_ids(obj, [t.namangan.pk])) == [t.namangan.pk]  # J2 hali yuborilmagan
    fill_and_submit(region_akm, sub_id(campaign, t.namangan, world.j2))
    assert list(hooks.remaining_org_ids(obj, [t.namangan.pk])) == []


def test_remaining_org_ids_faqat_shu_elon_boyicha(manager: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    other = open_campaign(manager, [world.j1], period="2026-Q1")
    force(own, "submitted")
    kosonsoy = world.tree.kosonsoy.pk
    assert list(hooks.remaining_org_ids(campaign_obj(campaign["id"]), [kosonsoy])) == []
    assert list(hooks.remaining_org_ids(campaign_obj(other["id"]), [kosonsoy])) == [kosonsoy]


# ───────────── report_rows ─────────────


def test_report_rows_elondagi_barcha_hisobotlar(
    manager: APIClient, world: World, campaign: dict[str, Any], own: int, chust_sub: int
) -> None:
    t, j1, j2 = world.tree, world.j1.pk, world.j2.pk
    open_campaign(manager, [world.j1], period="2026-Q1")  # boshqa e'lon aralashmaydi
    force(own, "draft")
    force(chust_sub, "submitted")
    rows = hooks.report_rows(campaign_obj(campaign["id"]))
    assert sorted(tuple(item) for item in rows) == sorted(
        [
            (t.namangan.pk, j1, "not_started"),
            (t.namangan.pk, j2, "not_started"),
            (t.chust.pk, j1, "submitted"),
            (t.kosonsoy.pk, j1, "draft"),
            (t.buxoro.pk, j1, "not_started"),
            (t.buxoro.pk, j2, "not_started"),
            (t.kogon.pk, j1, "not_started"),
            (t.olot.pk, j1, "not_started"),
        ]
    )


def test_report_rows_qoralama_elonda_bosh(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1], **open_dates())
    assert list(hooks.report_rows(campaign_obj(draft["id"]))) == []


# ───────────── qotgan qamrov: coverage.current ─────────────


def test_qoralama_uchun_current_joriy_reja_bilan_bir_xil(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1, world.j2], **open_dates())
    obj = campaign_obj(draft["id"])
    current, plan = coverage.current(obj), coverage.plan(obj)
    assert (list(current.pairs), list(current.org_ids), current.reports) == (list(plan.pairs), list(plan.org_ids), plan.reports)
    assert current.statuses is None
    archive(world.tree.chust)  # qoralama qamrovi qotmagan — joriy reestrdan
    assert world.tree.chust.pk not in coverage.current(campaign_obj(draft["id"])).org_ids


def test_elon_qilingan_elon_qamrovi_hisobotlardan(manager: APIClient, world: World, campaign: dict[str, Any], own: int) -> None:
    t, j1, j2 = world.tree, world.j1.pk, world.j2.pk
    force(own, "draft")
    current = coverage.current(campaign_obj(campaign["id"]))
    # tartib: hudud, viloyat AKM, tumanlar nomi bo'yicha × shakllar tartibi
    assert list(current.pairs) == [
        (t.namangan.pk, j1),
        (t.namangan.pk, j2),
        (t.chust.pk, j1),
        (t.kosonsoy.pk, j1),
        (t.buxoro.pk, j1),
        (t.buxoro.pk, j2),
        (t.kogon.pk, j1),
        (t.olot.pk, j1),
    ]
    assert list(current.org_ids) == [t.namangan.pk, t.chust.pk, t.kosonsoy.pk, t.buxoro.pk, t.kogon.pk, t.olot.pk]
    assert current.reports == 8
    assert current.statuses == {pair: ("draft" if pair == (t.kosonsoy.pk, j1) else "not_started") for pair in current.pairs}


def test_elondan_keyin_arxivlangan_tashkilot_qamrovda_qoladi_yangisi_kirmaydi(
    manager: APIClient, world: World, campaign: dict[str, Any]
) -> None:
    """9-bo'lim 1-band: qamrov e'lon paytida qotadi; `plan()` esa avvalgidek joriy reestrdan."""
    t = world.tree
    archive(t.chust)
    fresh = new_org(world)

    obj = campaign_obj(campaign["id"])
    current = coverage.current(obj)
    assert list(current.org_ids) == [t.namangan.pk, t.chust.pk, t.kosonsoy.pk, t.buxoro.pk, t.kogon.pk, t.olot.pk]
    assert current.reports == 8
    assert fresh.pk not in current.org_ids

    plan = coverage.plan(obj)  # «hozir e'lon qilinsa nima bo'ladi»
    assert t.chust.pk not in plan.org_ids
    assert fresh.pk in plan.org_ids


def test_yopilgan_elon_qamrovi_ham_qotgan(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    close_campaign(manager, campaign["id"])
    archive(world.tree.kogon)
    new_org(world)
    current = coverage.current(campaign_obj(campaign["id"]))
    assert (len(current.org_ids), current.reports) == (6, 8)
    assert set(current.statuses.values()) == {"missed"}


def test_hisoboti_yoq_elon_qilingan_elon_uchun_current_joriy_reestrdan(
    manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """6-bosqichdan oldin e'lon qilingan (yoki `on_published` almashtirilgan) e'lon: hisobotlar yo'q — avvalgidek `plan()`."""
    monkeypatch.setattr(hooks, "on_published", lambda campaign, plan: None)
    campaign = open_campaign(manager, [world.j1, world.j2])
    assert counts()["submissions"] == 0
    archive(world.tree.chust)
    obj = campaign_obj(campaign["id"])
    current, plan = coverage.current(obj), coverage.plan(obj)
    assert (list(current.pairs), current.reports) == (list(plan.pairs), 7)
    assert current.statuses is None
    assert monitoring(manager, campaign["id"])["summary"] == {"organizations": 5, "expectedReports": 7, "statusCounts": None}


# ───────────── monitoring: statusCounts ─────────────


def test_monitoring_status_counts_yetti_holat_boyicha(
    manager: APIClient, leader: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int, chust_sub: int
) -> None:
    t = world.tree
    fill_and_submit(district_akm, own)
    force(chust_sub, "draft")
    force(sub_id(campaign, t.namangan, world.j2), "returned")
    force(sub_id(campaign, t.buxoro, world.j1), "in_review")
    force(sub_id(campaign, t.buxoro, world.j2), "accepted")
    force(sub_id(campaign, t.olot, world.j1), "missed")

    for client in (manager, leader):
        data = monitoring(client, campaign["id"])
        assert set(data["summary"]["statusCounts"]) == set(STATUSES)  # 0 bo'lsa ham kalit bor
        assert data["summary"] == {
            "organizations": 6,
            "expectedReports": 8,
            "statusCounts": {"not_started": 2, "draft": 1, "submitted": 1, "in_review": 1, "returned": 1, "accepted": 1, "missed": 1},
        }
        by_id = {org["orgId"]: org["statusCounts"] for org in data["organizations"]}
        assert by_id == {
            t.namangan.pk: zero_counts(not_started=1, returned=1),
            t.chust.pk: zero_counts(draft=1),
            t.kosonsoy.pk: zero_counts(submitted=1),
            t.buxoro.pk: zero_counts(in_review=1, accepted=1),
            t.kogon.pk: zero_counts(not_started=1),
            t.olot.pk: zero_counts(missed=1),
        }


def test_monitoring_summary_faqat_korinadigan_tashkilotlar_boyicha(
    region_akm: APIClient, district_akm: APIClient, other_region_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    fill_and_submit(district_akm, own)
    force(sub_id(campaign, world.tree.olot, world.j1), "draft")

    region = monitoring(region_akm, campaign["id"])
    assert region["summary"] == {"organizations": 3, "expectedReports": 4, "statusCounts": zero_counts(not_started=3, submitted=1)}
    own_only = monitoring(district_akm, campaign["id"])
    assert own_only["summary"] == {"organizations": 1, "expectedReports": 1, "statusCounts": zero_counts(submitted=1)}
    assert own_only["organizations"][0]["statusCounts"] == zero_counts(submitted=1)
    other = monitoring(other_region_akm, campaign["id"])
    assert other["summary"]["statusCounts"] == zero_counts(not_started=3, draft=1)


def test_monitoring_qoralamada_status_counts_null(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1, world.j2], **open_dates())
    data = monitoring(manager, draft["id"])
    assert data["summary"]["statusCounts"] is None
    assert [org["statusCounts"] for org in data["organizations"]] == [None] * 6


def test_monitoring_qotgan_qamrovdan(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    archive(t.kosonsoy)
    fresh = new_org(world)
    data = monitoring(manager, campaign["id"])
    listed = [org["orgId"] for org in data["organizations"]]
    assert listed == [t.namangan.pk, t.chust.pk, t.kosonsoy.pk, t.buxoro.pk, t.kogon.pk, t.olot.pk]
    assert fresh.pk not in listed
    assert data["summary"] == {"organizations": 6, "expectedReports": 8, "statusCounts": zero_counts(not_started=8)}
    assert [(item["code"], item["expectedReports"]) for item in data["templates"]] == [("J1", 6), ("J2", 2)]


def test_monitoring_yopilgandan_keyin_missed(manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    fill_and_submit(district_akm, own)
    close_campaign(manager, campaign["id"])
    data = monitoring(manager, campaign["id"])
    assert (data["status"], data["summary"]["statusCounts"]) == ("closed", zero_counts(submitted=1, missed=7))


# ───────────── yopish-preview ─────────────


def test_yopish_preview_hisobot_sonlari(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int, chust_sub: int
) -> None:
    t = world.tree
    preview = close_preview(manager, campaign["id"])
    assert (preview["organizations"], preview["expectedReports"]) == (6, 8)
    assert (preview["unsent"], preview["returned"], preview["awaitingReview"]) == (8, 0, 0)

    fill_and_submit(district_akm, own)  # submitted
    force(chust_sub, "draft")
    force(sub_id(campaign, t.namangan, world.j1), "returned")
    force(sub_id(campaign, t.namangan, world.j2), "in_review")
    force(sub_id(campaign, t.buxoro, world.j1), "accepted")
    force(sub_id(campaign, t.buxoro, world.j2), "missed")
    preview = close_preview(manager, campaign["id"])
    # unsent = not_started (Kogon, Olot) + draft (Chust); awaitingReview = submitted + in_review
    assert (preview["unsent"], preview["returned"], preview["awaitingReview"]) == (3, 1, 2)


def test_yopish_preview_qoralamada_null(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1, world.j2], **open_dates())
    preview = close_preview(manager, draft["id"])
    assert (preview["unsent"], preview["returned"], preview["awaitingReview"]) == (None, None, None)
    assert (preview["organizations"], preview["expectedReports"]) == (6, 8)


def test_yopish_preview_yopilgandan_keyin(manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int) -> None:
    fill_and_submit(district_akm, own)
    close_campaign(manager, campaign["id"])
    preview = close_preview(manager, campaign["id"])
    assert (preview["unsent"], preview["returned"], preview["awaitingReview"]) == (0, 0, 1)


def test_extended_orgs_faqat_haqiqatan_ishi_qolgan_tashkilotlar(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    t = world.tree
    deadline = parse_time(campaign["deadline"])
    extend(manager, campaign["id"], t.kosonsoy.pk, deadline + 3 * DAY)
    extend(manager, campaign["id"], t.chust.pk, deadline + 4 * DAY)
    assert [item["orgId"] for item in close_preview(manager, campaign["id"])["extendedOrgs"]] == [t.chust.pk, t.kosonsoy.pk]

    fill_and_submit(district_akm, own)  # Kosonsoy ishini tugatdi
    assert [item["orgId"] for item in close_preview(manager, campaign["id"])["extendedOrgs"]] == [t.chust.pk]
    assert_error(post_close_campaign(manager, campaign["id"]), 409, "confirmation_required")  # Chust hali qolgan

    force(sub_id(campaign, t.chust, world.j1), "accepted")
    assert close_preview(manager, campaign["id"])["extendedOrgs"] == []
    assert close_campaign(manager, campaign["id"])["status"] == "closed"  # tasdiq so'ralmaydi


def test_yopish_preview_qotgan_qamrovdan(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    extend(manager, campaign["id"], t.kosonsoy.pk, parse_time(campaign["deadline"]) + 3 * DAY)
    archive(t.kosonsoy)
    new_org(world)
    preview = close_preview(manager, campaign["id"])
    assert (preview["organizations"], preview["expectedReports"], preview["unsent"]) == (6, 8, 8)
    assert [item["orgId"] for item in preview["extendedOrgs"]] == [t.kosonsoy.pk]  # arxivlangan, lekin hisoboti bor


# ───────────── eslatma nishonlari ─────────────


def test_eslatma_faqat_ishi_qolgan_tashkilotlarga(
    manager: APIClient, district_akm: APIClient, region_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    t = world.tree
    fill_and_submit(district_akm, own)  # Kosonsoy hamma shaklini yuborgan
    fill_and_submit(region_akm, sub_id(campaign, t.namangan, world.j1))  # Namanganning J2 si qolgan
    asked = [t.kosonsoy.pk, t.namangan.pk, t.chust.pk, t.national.pk, MISSING_ID, t.chust.pk]

    r = post_remind(manager, campaign["id"], asked)
    assert r.status_code == 200, r.content
    assert r.json() == {"count": 2, "orgIds": sorted([t.namangan.pk, t.chust.pk]), "delivered": False}

    before = database_state()
    r = post_remind(manager, campaign["id"], [t.kosonsoy.pk])
    assert r.json() == {"count": 0, "orgIds": [], "delivered": False}
    assert database_state() == before  # nishon yo'q — audit ham yo'q


def test_eslatma_qotgan_qamrov_bilan_cheklanadi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    archive(t.chust)  # e'londan keyin arxivlangan — hisoboti bor, qamrovda qoladi
    fresh = new_org(world)  # e'londan keyin yaratilgan — qamrovda emas
    r = post_remind(manager, campaign["id"], [t.chust.pk, fresh.pk, t.kosonsoy.pk])
    assert r.json() == {"count": 2, "orgIds": sorted([t.chust.pk, t.kosonsoy.pk]), "delivered": False}


def test_eslatma_on_reminded_ga_faqat_nishonlar_beriladi(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = world.tree
    fill_and_submit(district_akm, own)
    seen: list[list[int]] = []

    def on_reminded(obj: Any, org_ids: Any) -> bool:
        seen.append(sorted(org_ids))
        return False

    monkeypatch.setattr(hooks, "on_reminded", on_reminded)
    post_remind(manager, campaign["id"], [t.kosonsoy.pk, t.olot.pk, t.kogon.pk])
    assert seen == [sorted([t.olot.pk, t.kogon.pk])]


# ───────────── uzaytirish: «tashkilot qamrovdami» — qotgan qamrovdan ─────────────


def test_elondan_keyin_arxivlangan_tashkilotga_uzaytirish_mumkin(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    t = world.tree
    archive(t.kosonsoy)
    body = extend(manager, campaign["id"], t.kosonsoy.pk, parse_time(campaign["deadline"]) + DAY)
    assert body["extensions"][-1]["orgId"] == t.kosonsoy.pk


def test_elondan_keyin_yaratilgan_tashkilotga_uzaytirib_bolmaydi(manager: APIClient, world: World, campaign: dict[str, Any]) -> None:
    fresh = new_org(world)
    body = {"orgId": fresh.pk, "deadline": iso(parse_time(campaign["deadline"]) + DAY), "reason": REASON}
    error = assert_error(manager.post(f"{CAMPAIGN_URL}/{campaign['id']}/extend", body, format="json"), 400, "validation_error")
    assert "orgId" in error["errors"]


# ───────────── to'liq aylanish ─────────────


def test_elon_hayoti_davomida_hisobot_holatlari(
    manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, world: World
) -> None:
    now = timezone.now().replace(microsecond=0)
    campaign = open_campaign(manager, [world.j1], opensAt=iso(now - 5 * DAY), deadline=iso(now + 5 * DAY))
    own, chust = sub_id(campaign, world.tree.kosonsoy, world.j1), sub_id(campaign, world.tree.chust, world.j1)
    assert monitoring(manager, campaign["id"])["summary"]["statusCounts"] == zero_counts(not_started=6)

    fill_and_submit(district_akm, own)
    save(neighbour_akm, chust, clean_values())
    assert monitoring(manager, campaign["id"])["summary"]["statusCounts"] == zero_counts(not_started=4, draft=1, submitted=1)
    assert close_preview(manager, campaign["id"])["unsent"] == 5

    close_campaign(manager, campaign["id"])
    assert monitoring(manager, campaign["id"])["summary"]["statusCounts"] == zero_counts(submitted=1, missed=5)
    assert fetch(neighbour_akm, chust)["values"] == clean_values()  # qiymatlar saqlangan
    assert fetch(district_akm, own)["status"] == "submitted"  # ko'rib chiqishni kutadi
