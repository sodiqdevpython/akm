"""E'lon qilinganda hisobotlar yaratiladi: `hooks.on_published(campaign, plan)`.

Spetsifikatsiya: docs/submissions-spec.md — 8-bo'lim («`on_published` — e'lon qilinganda»: `plan.pairs` dagi har bir juftlik
uchun bitta hisobot, maydonlarning boshlang'ich qiymati, `regionId` — shu paytdagi hudud, bitta tranzaksiya, idempotentlik),
1-bo'lim («Hisobot — bitta tashkilot × bitta e'lon × bitta shakl (aniq versiya)»), 2.1 (maydonlar, baza cheklovlari), 2.3
(«Hisobot yaratilishi hodisa emas»), 7-bo'lim («ommaviy o'tishlar uchun alohida audit yozuvi yozilmaydi»);
docs/campaigns-spec.md — 5.5 (ilgak xato bersa butun amal bekor bo'ladi).
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.campaigns import coverage, hooks
from apps.core.models import AuditLog
from apps.organizations.models import Organization
from apps.organizations.tests.utils import DISTRICT, T_DISTRICT, make_org

from .utils import (
    FILL_KEYS,
    PERIOD,
    SUBMISSION_KEYS,
    World,
    audit_actions,
    campaign_obj,
    clean_values,
    counts,
    create_draft,
    fetch,
    force,
    move_org,
    next_version,
    only,
    open_campaign,
    open_dates,
    parse_time,
    publish_campaign,
    save,
    stored,
    sub,
    submissions_of,
)
from .utils import url_of as submission_url

pytestmark = pytest.mark.django_db

CAMPAIGN_URL = "/api/campaigns"


class HookFailed(Exception):
    """Hisobotlarni yaratish paytidagi kutilmagan xatoni taqlid qiladi."""


def pairs_of(campaign: Any) -> list[tuple[int, int]]:
    return sorted((s.organization_id, s.template_id) for s in submissions_of(campaign))


# ───────────── nechta va kimga ─────────────


def test_qoralama_elonda_hisobot_yoq(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1, world.j2], **open_dates())
    assert submissions_of(draft) == []
    assert counts()["submissions"] == 0


def test_elon_qilinganda_har_bir_juftlik_uchun_bitta_hisobot(manager: APIClient, world: World) -> None:
    t, j1, j2 = world.tree, world.j1.pk, world.j2.pk
    draft = create_draft(manager, [world.j1, world.j2], **open_dates())
    plan = coverage.plan(campaign_obj(draft["id"]))
    publish_campaign(manager, draft["id"])

    assert pairs_of(draft) == sorted(plan.pairs)
    assert pairs_of(draft) == sorted(
        [
            (t.namangan.pk, j1),
            (t.namangan.pk, j2),
            (t.chust.pk, j1),
            (t.kosonsoy.pk, j1),
            (t.buxoro.pk, j1),
            (t.buxoro.pk, j2),
            (t.kogon.pk, j1),
            (t.olot.pk, j1),
        ]
    )
    assert counts()["submissions"] == plan.reports == 8


def test_faqat_qamrovdagi_tashkilotlar_va_mos_shakllar(manager: APIClient, world: World) -> None:
    """J2 ni faqat viloyat AKMlari to'ldiradi; Milliy kutubxona va qamrovdan tashqaridagi hudud hisobot olmaydi."""
    t = world.tree
    campaign = open_campaign(manager, [world.j1, world.j2], audience={"levels": ["region", "district"], "regionIds": [t.nm.pk]})
    assert pairs_of(campaign) == sorted(
        [(t.namangan.pk, world.j1.pk), (t.namangan.pk, world.j2.pk), (t.chust.pk, world.j1.pk), (t.kosonsoy.pk, world.j1.pk)]
    )


def test_arxivlangan_tashkilot_hisobot_olmaydi(manager: APIClient, world: World) -> None:
    t = world.tree
    Organization.objects.filter(pk=t.chust.pk).update(status="archived")
    campaign = open_campaign(manager, [world.j1])
    orgs = {s.organization_id for s in submissions_of(campaign)}
    assert t.chust.pk not in orgs
    assert orgs == {t.namangan.pk, t.kosonsoy.pk, t.buxoro.pk, t.kogon.pk, t.olot.pk}


def test_elondan_keyin_yaratilgan_tashkilotga_hisobot_yaratilmaydi(manager: APIClient, world: World) -> None:
    t = world.tree
    campaign = open_campaign(manager, [world.j1])
    fresh = make_org("Pop tuman axborot-kutubxona markazi", "Pop TAKM", T_DISTRICT, DISTRICT, t.nm, t.namangan)
    assert fresh.pk not in {s.organization_id for s in submissions_of(campaign)}
    assert counts()["submissions"] == 6


def test_har_bir_elon_oz_hisobotlariga_ega(manager: APIClient, world: World) -> None:
    first = open_campaign(manager, [world.j1], period="2026-Q1")
    second = open_campaign(manager, [world.j1], period="2026-Q2", audience=only(world.tree.kosonsoy))
    assert len(submissions_of(first)) == 6
    assert pairs_of(second) == [(world.tree.kosonsoy.pk, world.j1.pk)]
    assert counts()["submissions"] == 7


# ───────────── boshlang'ich qiymatlar ─────────────


def test_yangi_hisobot_maydonlarining_boshlangich_qiymati(manager: APIClient, world: World) -> None:
    campaign = open_campaign(manager, [world.j1])
    record = sub(campaign, world.tree.kosonsoy, world.j1)
    assert record.status == "not_started"
    assert record.values == {}
    assert record.dynamic_rows == {}
    assert record.findings == []
    assert record.score is None
    assert record.frozen_score is None
    assert record.late_days is None
    assert record.return_count == 0
    assert (record.first_submitted_at, record.submitted_at, record.accepted_at) == (None, None, None)
    assert record.version == 1
    assert (record.campaign_id, record.organization_id, record.template_id) == (campaign["id"], world.tree.kosonsoy.pk, world.j1.pk)


def test_yangi_hisobotning_fill_i_bosh_shakl_statistikasi(manager: APIClient, world: World) -> None:
    """`fill` — `engine.fill_stats`: namunaviy shaklda 4 ta qator × 3 ta barg ustun, hech biri to'ldirilmagan."""
    campaign = open_campaign(manager, [world.j1])
    record = sub(campaign, world.tree.kosonsoy, world.j1)
    assert set(record.fill) == FILL_KEYS
    assert record.fill == {"rows": 4, "filledRows": 0, "cells": 12, "filledCells": 0}


def test_yangi_hisobot_api_korinishi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    campaign = open_campaign(manager, [world.j1])
    record = sub(campaign, world.tree.kosonsoy, world.j1)
    body = fetch(district_akm, record.pk)
    assert set(body) == SUBMISSION_KEYS
    assert (body["id"], body["campaignId"], body["period"], body["orgId"]) == (record.pk, campaign["id"], PERIOD, world.tree.kosonsoy.pk)
    assert (body["templateId"], body["templateCode"], body["templateVersion"]) == (world.j1.pk, "J1", 1)
    assert body["status"] == "not_started"
    assert (body["values"], body["dynamicRows"], body["findings"], body["score"]) == ({}, {}, [], None)
    assert (body["frozenScore"], body["lateDays"], body["returnCount"]) == (None, None, 0)
    assert (body["firstSubmittedAt"], body["submittedAt"], body["acceptedAt"]) == (None, None, None)
    assert body["fill"] == {"rows": 4, "filledRows": 0, "cells": 12, "filledCells": 0}
    assert body["findingCounts"] == {"block": 0, "error": 0, "warning": 0, "info": 0}
    assert (body["openComments"], body["attachmentCount"]) == (0, 0)
    # hisobot yaratilishi hodisa emas: tarix bo'sh (2.3)
    assert (body["history"], body["versions"], body["comments"], body["attachments"], body["justifications"]) == ([], [], [], [], [])
    assert body["version"] == 1
    assert body["editable"] is True
    assert parse_time(body["deadline"]) == parse_time(campaign["deadline"])


def test_hisobot_elondagi_aniq_shakl_versiyasiga_boglanadi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    """E'londan keyin shaklning yangi versiyasi chiqsa ham hisobot e'londagi (endi arxiv) versiyada qoladi."""
    campaign = open_campaign(manager, [world.j1])
    v2 = next_version(world.j1)
    record = sub(campaign, world.tree.kosonsoy, world.j1)
    body = fetch(district_akm, record.pk)
    assert (body["templateId"], body["templateVersion"], body["templateCode"]) == (world.j1.pk, 1, "J1")
    assert body["templateId"] != v2.pk

    later = open_campaign(manager, [v2], period="2026-Q4")
    fresh = fetch(district_akm, sub(later, world.tree.kosonsoy, v2).pk)
    assert (fresh["templateId"], fresh["templateVersion"], fresh["templateCode"]) == (v2.pk, 2, "J1")


# ───────────── regionId — yaratilgan paytdagi hudud ─────────────


def test_region_id_tashkilotning_elon_paytidagi_hududi(manager: APIClient, world: World) -> None:
    t = world.tree
    campaign = open_campaign(manager, [world.j1])
    by_org = {s.organization_id: s.region_id for s in submissions_of(campaign)}
    assert by_org == {
        t.namangan.pk: t.nm.pk,
        t.chust.pk: t.nm.pk,
        t.kosonsoy.pk: t.nm.pk,
        t.buxoro.pk: t.bu.pk,
        t.kogon.pk: t.bu.pk,
        t.olot.pk: t.bu.pk,
    }


def test_tashkilot_kochirilsa_ham_region_id_ozgarmaydi(manager: APIClient, world: World) -> None:
    t = world.tree
    campaign = open_campaign(manager, [world.j1])
    record = sub(campaign, t.chust, world.j1)
    move_org(t.chust, t.buxoro)  # Chust endi Buxoro viloyatida
    assert stored(record.pk)["region_id"] == t.nm.pk
    assert fetch(manager, record.pk)["regionId"] == t.nm.pk

    # ko'chirilgandan KEYIN e'lon qilingan e'londa esa — yangi hudud
    later = open_campaign(manager, [world.j1], period="2026-Q4")
    assert sub(later, t.chust, world.j1).region_id == t.bu.pk


# ───────────── tarix va audit ─────────────


def test_yaratish_hodisa_ham_alohida_audit_ham_qoldirmaydi(manager: APIClient, world: World) -> None:
    """Ommaviy yaratishni e'lon amalining yozuvi (`campaign.publish`) qamraydi (7-bo'lim)."""
    campaign = open_campaign(manager, [world.j1, world.j2])
    assert counts()["events"] == 0
    assert audit_actions() == []  # `submission.*` yozuvi yo'q
    publish_entries = AuditLog.objects.filter(action="campaign.publish", object_id=str(campaign["id"]))
    assert publish_entries.count() == 1
    assert publish_entries.get().after["reports"] == 8 == counts()["submissions"]


# ───────────── idempotentlik ─────────────


def test_ilgak_qayta_chaqirilsa_hisobotlar_qayta_yaratilmaydi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    campaign = open_campaign(manager, [world.j1, world.j2])
    own = sub(campaign, world.tree.kosonsoy, world.j1).pk
    saved = save(district_akm, own, clean_values())
    before = {s.pk: stored(s.pk) for s in submissions_of(campaign)}

    obj = campaign_obj(campaign["id"])
    hooks.on_published(obj, coverage.plan(obj))
    hooks.on_published(obj, coverage.plan(obj))

    assert {s.pk: stored(s.pk) for s in submissions_of(campaign)} == before  # o'sha yozuvlar, o'zgarishsiz
    assert counts()["submissions"] == 8
    assert fetch(district_akm, own) == saved  # qoralama qiymatlari joyida


def test_ilgak_faqat_yetishmayotgan_juftlikni_yaratadi(manager: APIClient, world: World) -> None:
    """Shu juftlik uchun hisobot allaqachon bo'lsa — qayta yaratilmaydi; yangi juftlik (reestrga qo'shilgan tashkilot) esa yaratiladi."""
    t = world.tree
    campaign = open_campaign(manager, [world.j1])
    existing = {s.pk for s in submissions_of(campaign)}
    fresh = make_org("Pop tuman axborot-kutubxona markazi", "Pop TAKM", T_DISTRICT, DISTRICT, t.nm, t.namangan)

    obj = campaign_obj(campaign["id"])
    hooks.on_published(obj, coverage.plan(obj))

    after = submissions_of(campaign)
    assert {s.pk for s in after} >= existing
    assert [s.organization_id for s in after if s.pk not in existing] == [fresh.pk]
    assert sub(campaign, fresh, world.j1).status == "not_started"


def test_bir_juftlikka_ikkinchi_hisobotni_baza_qabul_qilmaydi(manager: APIClient, world: World) -> None:
    """Baza cheklovi: `(campaign, organization, template)` yagona (2.1)."""
    from apps.submissions.models import Submission

    campaign = open_campaign(manager, [world.j1])
    record = sub(campaign, world.tree.kosonsoy, world.j1)
    with pytest.raises(IntegrityError), transaction.atomic():
        Submission.objects.create(
            campaign_id=record.campaign_id,
            organization_id=record.organization_id,
            region_id=record.region_id,
            template_id=record.template_id,
            fill=record.fill,
        )
    assert counts()["submissions"] == 6


# ───────────── bitta tranzaksiya ─────────────


def test_hisobot_yaratish_xato_bersa_elon_qoralamaligicha_qoladi(manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hisobotlar e'lon qilish bilan bitta tranzaksiyada: ilgak hisobotlarni yaratib bo'lgach xato bersa ham hech biri qolmaydi."""
    draft = create_draft(manager, [world.j1, world.j2], **open_dates())
    real = hooks.on_published
    created_inside: list[int] = []

    def failing(campaign: Any, plan: Any) -> None:
        real(campaign, plan)
        created_inside.append(counts()["submissions"])
        raise HookFailed("hisobotlar yaratilgandan keyin xato")

    monkeypatch.setattr(hooks, "on_published", failing)
    manager.raise_request_exception = False  # kutilmagan xato — 500 javob sifatida
    r = manager.post(f"{CAMPAIGN_URL}/{draft['id']}/publish")
    assert r.status_code >= 400, r.content
    assert created_inside == [8]  # tranzaksiya ichida yaratilgan edi …

    assert counts()["submissions"] == 0  # … lekin bekor bo'ldi
    after = manager.get(f"{CAMPAIGN_URL}/{draft['id']}").json()
    assert (after["status"], after["version"], after["scoringSnapshot"], after["publishedAt"]) == ("draft", draft["version"], None, None)
    assert not AuditLog.objects.filter(action="campaign.publish").exists()

    # ilgak tuzalgach — o'sha qoralama e'lon qilinadi va hisobotlar yaratiladi
    monkeypatch.setattr(hooks, "on_published", real)
    assert publish_campaign(manager, draft["id"])["status"] == "published"
    assert counts()["submissions"] == 8


def test_rad_etilgan_elon_qilish_hisobot_yaratmaydi(manager: APIClient, leader: APIClient, world: World) -> None:
    same_period = create_draft(manager, [world.j1], **open_dates())  # davri quyidagi e'lon bilan band bo'ladi
    taken = open_campaign(manager, [world.j1], audience=only(world.tree.kosonsoy))
    empty = create_draft(manager, [world.j2], period="2026-Q1", audience={"levels": ["district"]}, **open_dates())  # qamrov bo'sh
    fresh = create_draft(manager, [world.j1], period="2026-Q2", **open_dates())

    for response in (
        manager.post(f"{CAMPAIGN_URL}/{same_period['id']}/publish"),
        manager.post(f"{CAMPAIGN_URL}/{empty['id']}/publish"),
        manager.post(f"{CAMPAIGN_URL}/{taken['id']}/publish"),  # ikkinchi marta e'lon qilish
        manager.post(f"{CAMPAIGN_URL}/{fresh['id']}/publish", {"version": 99}, format="json"),
        leader.post(f"{CAMPAIGN_URL}/{fresh['id']}/publish"),
    ):
        assert response.status_code in (403, 409), response.content
    assert counts()["submissions"] == 1


# ───────────── yaratilgan hisobot darhol ishlaydi ─────────────


def test_yaratilgan_hisobotni_egasi_darhol_toldira_oladi(manager: APIClient, district_akm: APIClient, world: World) -> None:
    campaign = open_campaign(manager, [world.j1])
    own = sub(campaign, world.tree.kosonsoy, world.j1).pk
    body = save(district_akm, own, clean_values())
    assert (body["status"], body["version"]) == ("draft", 2)
    # boshqa tashkilotlarning hisobotlari o'zgarmagan
    others = [s for s in submissions_of(campaign) if s.pk != own]
    assert {s.status for s in others} == {"not_started"}
    assert all(s.values == {} and s.version == 1 for s in others)


def test_holatni_togridan_togri_ornatsa_boladi_test_va_7_bosqich_uchun(manager: APIClient, world: World) -> None:
    """2.7: holat maydoni model darajasida cheklanmaydi — keyingi testlar shunga tayanadi."""
    campaign = open_campaign(manager, [world.j1])
    own = sub(campaign, world.tree.kosonsoy, world.j1).pk
    for status in ("returned", "in_review", "accepted", "missed", "submitted", "draft", "not_started"):
        force(own, status)
        assert stored(own)["status"] == status
    assert manager.get(submission_url(own)).json()["status"] == "not_started"
