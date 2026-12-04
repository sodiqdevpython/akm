"""Qamrov funksiyasi: `coverage.plan(campaign)` va `coverage.effective_deadline(campaign, org_id)`.

Spetsifikatsiya: docs/campaigns-spec.md — 3-bo'lim («Qamrovdagi tashkilotlar»: faqat faol va `national` bo'lmagan; `orgIds`
bo'sh bo'lmasa faqat shular; aks holda `levels` va `regions`; «Juftliklar»: tashkilot darajasi shaklning `appliesTo` sida;
Python shartnomasi: `plan.pairs`, `plan.org_ids`, `plan.reports`; tartib; `effective_deadline`; «6-bosqichgacha» eslatmasi),
1-bo'lim («Amaldagi muddat»).

Namunaviy dunyo: Namangan (viloyat AKM, Chust, Kosonsoy), Buxoro (viloyat AKM, Kogon, Olot); J1 — viloyat + tuman, J2 — viloyat.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.campaigns import coverage
from apps.organizations.models import Organization, Region
from apps.organizations.tests.utils import DISTRICT, REGION, T_CITY, T_DISTRICT, T_REGION, make_org
from apps.templates.tests.utils import new_version as new_template_version
from apps.templates.tests.utils import publish as publish_template

from .utils import (
    DAY,
    DEADLINE,
    MISSING_ID,
    World,
    archive_org,
    campaign_obj,
    close,
    create_draft,
    create_published,
    extend,
    published_template,
)

pytestmark = pytest.mark.django_db

ALL_LEVELS = {"levels": ["region", "district"]}


def plan_of(manager: APIClient, templates: list[Any], audience: dict[str, Any]) -> Any:
    """Berilgan shakllar va qamrov bilan qoralama yaratadi va uning rejasini qaytaradi."""
    draft = create_draft(manager, templates, audience=audience)
    return coverage.plan(campaign_obj(draft["id"]))


# ───────────── plan: shartnoma va tartib ─────────────


def test_reja_shartnomasi(manager: APIClient, world: World) -> None:
    """`pairs` — (tashkilot id, shakl id); tartib: tashkilotlar tartibi × shakllar tartibi; `org_ids` takrorsiz; `reports == len(pairs)`."""
    t, j1, j2 = world.tree, world.j1.pk, world.j2.pk
    plan = plan_of(manager, [world.j2, world.j1], ALL_LEVELS)
    assert list(plan.pairs) == [
        (t.namangan.pk, j1),
        (t.namangan.pk, j2),
        (t.chust.pk, j1),
        (t.kosonsoy.pk, j1),
        (t.buxoro.pk, j1),
        (t.buxoro.pk, j2),
        (t.kogon.pk, j1),
        (t.olot.pk, j1),
    ]
    assert all(isinstance(pair, tuple) and len(pair) == 2 for pair in plan.pairs)
    assert list(plan.org_ids) == [t.namangan.pk, t.chust.pk, t.kosonsoy.pk, t.buxoro.pk, t.kogon.pk, t.olot.pk]
    assert plan.reports == len(plan.pairs) == 8


def test_tashkilotlar_tartibi_hudud_keyin_viloyat_akm_keyin_tumanlar_nomi_boyicha(manager: APIClient, world: World) -> None:
    t = world.tree
    plan = plan_of(manager, [world.j1], ALL_LEVELS)
    # Namangan hududi Buxorodan oldin (`Region.position`, `id`); hudud ichida viloyat AKM birinchi, tumanlar nomi bo'yicha
    assert list(plan.org_ids) == [t.namangan.pk, t.chust.pk, t.kosonsoy.pk, t.buxoro.pk, t.kogon.pk, t.olot.pk]

    Region.objects.filter(pk=t.bu.pk).update(position=1)
    Region.objects.filter(pk=t.nm.pk).update(position=2)
    assert list(plan_of(manager, [world.j1], ALL_LEVELS).org_ids) == [
        t.buxoro.pk,
        t.kogon.pk,
        t.olot.pk,
        t.namangan.pk,
        t.chust.pk,
        t.kosonsoy.pk,
    ]


def test_shakllar_tartibi_kod_boyicha_tabiiy(manager: APIClient, world: World) -> None:
    j10 = published_template("J10", ["region"])
    ir = published_template("IR", ["region"])
    plan = plan_of(manager, [j10, world.j2, ir, world.j1], {"levels": [], "orgIds": [world.tree.namangan.pk]})
    assert [template_id for _, template_id in plan.pairs] == [ir.pk, world.j1.pk, world.j2.pk, j10.pk]
    assert list(plan.org_ids) == [world.tree.namangan.pk]
    assert plan.reports == 4


# ───────────── plan: qamrovdagi tashkilotlar ─────────────


def test_milliy_kutubxona_hech_qachon_qamrovga_kirmaydi(manager: APIClient, world: World) -> None:
    """Shakl `national` darajaga ham tegishli bo'lsa-da, Milliy kutubxona hisobot topshirmaydi."""
    everyone = published_template("HM", ["national", "region", "district"])
    plan = plan_of(manager, [everyone], ALL_LEVELS)
    assert world.tree.national.pk not in plan.org_ids
    assert len(plan.org_ids) == plan.reports == 6

    assert plan_of(manager, [published_template("MK", ["national"])], ALL_LEVELS).reports == 0


def test_arxivlangan_tashkilot_qamrovga_kirmaydi(manager: APIClient, world: World) -> None:
    t = world.tree
    archive_org(t.kosonsoy)
    archive_org(t.buxoro)
    plan = plan_of(manager, [world.j1, world.j2], ALL_LEVELS)
    assert list(plan.org_ids) == [t.namangan.pk, t.chust.pk, t.kogon.pk, t.olot.pk]
    assert plan.reports == 5


def test_levels_boyicha(manager: APIClient, world: World) -> None:
    t = world.tree
    regions = plan_of(manager, [world.j1], {"levels": ["region"]})
    assert list(regions.org_ids) == [t.namangan.pk, t.buxoro.pk]
    districts = plan_of(manager, [world.j1], {"levels": ["district"]})
    assert list(districts.org_ids) == [t.chust.pk, t.kosonsoy.pk, t.kogon.pk, t.olot.pk]
    assert (regions.reports, districts.reports) == (2, 4)


def test_region_ids_boyicha(manager: APIClient, world: World) -> None:
    t = world.tree
    plan = plan_of(manager, [world.j1, world.j2], {"levels": ["region", "district"], "regionIds": [t.nm.pk]})
    assert list(plan.org_ids) == [t.namangan.pk, t.chust.pk, t.kosonsoy.pk]
    assert plan.reports == 4

    districts = plan_of(manager, [world.j1], {"levels": ["district"], "regionIds": [t.bu.pk]})
    assert list(districts.org_ids) == [t.kogon.pk, t.olot.pk]

    both = plan_of(manager, [world.j1], {"levels": ["region"], "regionIds": [t.bu.pk, t.nm.pk, t.ts.pk]})
    assert list(both.org_ids) == [t.namangan.pk, t.buxoro.pk]


def test_regions_bosh_bolsa_barcha_hududlar(manager: APIClient, world: World) -> None:
    plan = plan_of(manager, [world.j1], {"levels": ["region", "district"], "regionIds": []})
    assert len(plan.org_ids) == 6


def test_org_ids_rejimida_levels_va_regions_hisobga_olinmaydi(manager: APIClient, world: World) -> None:
    """`orgIds` bo'sh bo'lmasa — FAQAT shu tashkilotlar: `levels` (faqat viloyat) va `regionIds` (Buxoro) e'tiborsiz."""
    t = world.tree
    plan = plan_of(manager, [world.j1, world.j2], {"levels": ["region"], "regionIds": [t.bu.pk], "orgIds": [t.kosonsoy.pk, t.namangan.pk]})
    assert list(plan.pairs) == [(t.namangan.pk, world.j1.pk), (t.namangan.pk, world.j2.pk), (t.kosonsoy.pk, world.j1.pk)]
    assert list(plan.org_ids) == [t.namangan.pk, t.kosonsoy.pk]  # qamrov tartibida, so'rovdagi tartibda emas
    assert plan.reports == 3


def test_org_ids_rejimida_ham_arxivlangan_tashkilot_chiqadi(manager: APIClient, world: World) -> None:
    t = world.tree
    draft = create_draft(manager, [world.j1], audience={"levels": [], "orgIds": [t.kosonsoy.pk, t.olot.pk]})
    archive_org(t.olot)  # saqlangandan keyin arxivlangan
    plan = coverage.plan(campaign_obj(draft["id"]))
    assert (list(plan.org_ids), plan.reports) == ([t.kosonsoy.pk], 1)


# ───────────── plan: juftliklar (`appliesTo`) ─────────────


def test_juftlik_faqat_tashkilot_darajasi_applies_to_da_bolsa(manager: APIClient, world: World) -> None:
    t = world.tree
    district_form = published_template("TM", ["district"])
    plan = plan_of(manager, [world.j2, district_form], ALL_LEVELS)
    assert list(plan.pairs) == [
        (t.namangan.pk, world.j2.pk),
        (t.chust.pk, district_form.pk),
        (t.kosonsoy.pk, district_form.pk),
        (t.buxoro.pk, world.j2.pk),
        (t.kogon.pk, district_form.pk),
        (t.olot.pk, district_form.pk),
    ]


def test_hech_bir_shakl_mos_kelmagan_tashkilot_rejaga_kirmaydi(manager: APIClient, world: World) -> None:
    t = world.tree
    plan = plan_of(manager, [world.j2], ALL_LEVELS)  # J2 — faqat viloyat AKMlari
    assert list(plan.org_ids) == [t.namangan.pk, t.buxoro.pk]
    assert list(plan.pairs) == [(t.namangan.pk, world.j2.pk), (t.buxoro.pk, world.j2.pk)]

    empty = plan_of(manager, [world.j2], {"levels": ["district"]})
    assert (list(empty.pairs), list(empty.org_ids), empty.reports) == ([], [], 0)


def test_shahar_akm_tuman_darajasida(manager: APIClient, world: World) -> None:
    """Kogon — «Shahar AKM», darajasi `district`: tuman shakllari unga ham tegishli."""
    t = world.tree
    assert (t.kogon.type, t.kogon.level) == (T_CITY, DISTRICT)
    plan = plan_of(manager, [published_template("TM", ["district"])], {"levels": ["district"], "regionIds": [t.bu.pk]})
    assert list(plan.org_ids) == [t.kogon.pk, t.olot.pk]


# ───────────── plan: joriy reestr ─────────────


def test_elon_qilingan_elon_qamrovi_ham_joriy_reestrdan(manager: APIClient, world: World) -> None:
    """6-bosqichgacha: e'lon qilingandan keyin arxivlangan tashkilot chiqadi, yangi yaratilgani kiradi."""
    t = world.tree
    campaign = create_published(manager, [world.j1, world.j2])
    assert coverage.plan(campaign_obj(campaign["id"])).reports == 8

    archive_org(t.chust)
    fresh = make_org("Pop tuman axborot-kutubxona markazi", "Pop TAKM", T_DISTRICT, DISTRICT, t.nm, t.namangan)
    plan = coverage.plan(campaign_obj(campaign["id"]))
    assert list(plan.org_ids) == [t.namangan.pk, t.kosonsoy.pk, fresh.pk, t.buxoro.pk, t.kogon.pk, t.olot.pk]
    assert plan.reports == 8

    closed = close(manager, campaign["id"])
    assert coverage.plan(campaign_obj(closed["id"])).reports == 8


def test_yangi_viloyat_akm_ham_qamrovga_kiradi(manager: APIClient, world: World) -> None:
    t = world.tree
    campaign = create_published(manager, [world.j2])
    fergana = Region.objects.create(code="fa", name="Farg'ona viloyati", short_name="Farg'ona", position=0)
    fresh = make_org("Farg'ona viloyati axborot-kutubxona markazi", "Farg'ona AKM", T_REGION, REGION, fergana, t.national)
    plan = coverage.plan(campaign_obj(campaign["id"]))
    assert list(plan.org_ids) == [t.namangan.pk, t.buxoro.pk, fresh.pk]  # yangi hudud — oxirida (`position`, `id`)


def test_elon_shaklning_bog_langan_versiyasi_bilan_hisoblanadi(manager: APIClient, world: World) -> None:
    """Yangi versiya e'lon qilinib, eski versiya arxivga o'tgach ham reja e'londagi (endi arxiv) versiya bo'yicha."""
    campaign = create_published(manager, [world.j1])
    publish_template(manager, new_template_version(manager, world.j1.pk)["id"])
    plan = coverage.plan(campaign_obj(campaign["id"]))
    assert plan.reports == 6
    assert {template_id for _, template_id in plan.pairs} == {world.j1.pk}


# ───────────── effective_deadline ─────────────


def test_uzaytirishsiz_amaldagi_muddat_umumiy_muddat(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    obj = campaign_obj(campaign["id"])
    for org in world.tree.all():
        value = coverage.effective_deadline(obj, org.pk)
        assert isinstance(value, datetime)
        assert value == DEADLINE == obj.deadline


def test_alohida_uzaytirish_faqat_shu_tashkilot_muddatini_ozgartiradi(manager: APIClient, world: World) -> None:
    t = world.tree
    campaign = create_published(manager, [world.j1])
    extend(manager, campaign["id"], t.kosonsoy.pk, DEADLINE + 3 * DAY)
    obj = campaign_obj(campaign["id"])
    assert coverage.effective_deadline(obj, t.kosonsoy.pk) == DEADLINE + 3 * DAY
    assert coverage.effective_deadline(obj, t.chust.pk) == DEADLINE
    assert coverage.effective_deadline(obj, t.namangan.pk) == DEADLINE
    assert obj.deadline == DEADLINE


def test_bir_nechta_alohida_uzaytirishdan_eng_kechkisi(manager: APIClient, world: World) -> None:
    t = world.tree
    campaign = create_published(manager, [world.j1])
    for days in (2, 4, 7):
        extend(manager, campaign["id"], t.kosonsoy.pk, DEADLINE + days * DAY)
    assert coverage.effective_deadline(campaign_obj(campaign["id"]), t.kosonsoy.pk) == DEADLINE + 7 * DAY


def test_umumiy_uzaytirish_hammaning_amaldagi_muddati(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)
    obj = campaign_obj(campaign["id"])
    assert obj.deadline == DEADLINE + 5 * DAY
    for org in (world.tree.namangan, world.tree.kosonsoy, world.tree.olot):
        assert coverage.effective_deadline(obj, org.pk) == DEADLINE + 5 * DAY


def test_amaldagi_muddat_umumiy_va_alohida_muddatlarning_eng_kechkisi(manager: APIClient, world: World) -> None:
    t = world.tree
    campaign = create_published(manager, [world.j1])
    extend(manager, campaign["id"], t.kosonsoy.pk, DEADLINE + 3 * DAY)
    extend(manager, campaign["id"], t.chust.pk, DEADLINE + 9 * DAY)
    extend(manager, campaign["id"], None, DEADLINE + 5 * DAY)
    obj = campaign_obj(campaign["id"])
    assert coverage.effective_deadline(obj, t.kosonsoy.pk) == DEADLINE + 5 * DAY  # umumiy muddat kechroq
    assert coverage.effective_deadline(obj, t.chust.pk) == DEADLINE + 9 * DAY  # alohidasi kechroq
    assert coverage.effective_deadline(obj, t.olot.pk) == DEADLINE + 5 * DAY


def test_qamrovda_bolmagan_tashkilot_uchun_umumiy_muddat(manager: APIClient, world: World) -> None:
    t = world.tree
    campaign = create_published(manager, [world.j1], audience={"levels": ["district"], "regionIds": [t.nm.pk]})
    extend(manager, campaign["id"], t.kosonsoy.pk, DEADLINE + 3 * DAY)
    obj = campaign_obj(campaign["id"])
    for outsider in (t.national.pk, t.namangan.pk, t.kogon.pk, MISSING_ID):
        assert coverage.effective_deadline(obj, outsider) == DEADLINE


def test_qoralama_uchun_ham_amaldagi_muddat_umumiy_muddat(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1])
    assert coverage.effective_deadline(campaign_obj(draft["id"]), world.tree.kosonsoy.pk) == DEADLINE


def test_reja_hisoblash_bazani_ozgartirmaydi(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1, world.j2])
    obj = campaign_obj(campaign["id"])
    before = (Organization.objects.count(), obj.version)
    coverage.plan(obj)
    coverage.effective_deadline(obj, world.tree.kosonsoy.pk)
    assert (Organization.objects.count(), campaign_obj(campaign["id"]).version) == before
