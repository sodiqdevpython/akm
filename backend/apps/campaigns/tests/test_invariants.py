"""16–20-invariantlar va reja ↔ prototip qarorlari — har biri uchun aniq nomlangan ssenariy.

Spetsifikatsiya: docs/campaigns-spec.md — 6-bo'lim («Qoidalar (invariantlar)»: 16, 17, 18, 20; «Qaror (reja ↔ prototip)»;
«Eslatma faqat faol e'londa»), 2.1–2.2 (baza cheklovlari), 2.5 (model darajasidagi himoya). 19-invariant («faol e'londa
ishlatilayotgan shakl arxivlanmaydi») va uning qarori — `apps/templates/tests/test_archive_in_campaign.py` da.
Har bir endpointning to'liq xato holatlari — mavzu fayllarida (`test_publish.py`, `test_extend.py`, …).
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.campaigns.models import Campaign, CampaignTemplate, PublishedCampaignImmutable
from apps.templates.tests.utils import make_template
from apps.templates.tests.utils import new_version as new_template_version
from apps.templates.tests.utils import publish as publish_template

from .utils import (
    DAY,
    DEADLINE,
    URL,
    World,
    assert_error,
    audit_actions,
    campaign_body,
    campaign_obj,
    change_settings,
    close,
    close_preview,
    create_closed,
    create_draft,
    create_published,
    database_state,
    extend,
    fetch,
    listing,
    monitoring,
    patch,
    post_close,
    post_extend,
    post_remind,
    publish,
    refs,
    row,
    save,
    text_of,
    url_of,
)

pytestmark = pytest.mark.django_db

PERIOD_TAKEN = "allaqachon mavjud"


# ───────────── 16: bitta davrga bitta e'lon; e'londa shakl kodlari unikal ─────────────


@pytest.mark.parametrize("holder_status", ["published", "closed"])
def test_invariant_16_band_davr_uchun_qoralama_yaratilmaydi_saqlanmaydi_va_elon_qilinmaydi(
    manager: APIClient, world: World, holder_status: str
) -> None:
    """Davr band — shu davr uchun e'lon qilingan yoki yopilgan e'lon bor: `POST`/`PATCH` → 400 (`errors.period`), `publish` → 409."""
    leftover = create_draft(manager, [world.j1], title="Ortib qolgan qoralama")
    holder = create_published(manager, [world.j1], title="Davr egasi")
    if holder_status == "closed":
        holder = close(manager, holder["id"])
    before = database_state()

    created = assert_error(manager.post(URL, campaign_body([world.j1]), format="json"), 400, "validation_error")
    assert PERIOD_TAKEN in text_of(created["errors"]["period"])

    saved = assert_error(patch(manager, leftover["id"], {"version": leftover["version"], "title": "Yangi nom"}), 400, "validation_error")
    assert PERIOD_TAKEN in text_of(saved["errors"]["period"])

    refused = assert_error(manager.post(url_of(leftover["id"], "publish")), 409, "invalid_state")
    assert PERIOD_TAKEN in refused["detail"]

    assert fetch(manager, leftover["id"]) == leftover
    assert fetch(manager, holder["id"]) == holder
    assert database_state() == before
    assert [c["id"] for c in listing(manager, "?period=2026-Q3") if c["status"] != "draft"] == [holder["id"]]


def test_invariant_16_davri_ozgartirilgan_qoralama_yana_saqlanadi_va_elon_qilinadi(manager: APIClient, world: World) -> None:
    leftover = create_draft(manager, [world.j1])
    create_published(manager, [world.j1])
    assert_error(manager.post(url_of(leftover["id"], "publish")), 409, "invalid_state")

    moved = save(manager, leftover, period="2026-Q4")
    assert (moved["period"], moved["version"]) == ("2026-Q4", leftover["version"] + 1)
    assert publish(manager, moved["id"])["status"] == "published"


def test_qaror_bir_davrga_bir_nechta_qoralama_bolishi_mumkin(manager: APIClient, world: World) -> None:
    """Reja ↔ prototip qarori: cheklov faqat e'lon qilingan / yopilgan e'lonlarga tegishli — qoralamalar davrni band qilmaydi."""
    drafts = [create_draft(manager, [world.j1], title=f"{n}-qoralama") for n in (1, 2, 3)]
    assert len({d["id"] for d in drafts}) == 3
    assert {d["period"] for d in drafts} == {"2026-Q3"}
    # qoralamalar bir-birini tahrirlashga ham xalaqit bermaydi
    assert save(manager, drafts[1], title="Tahrirlangan 2-qoralama")["version"] == 2
    assert sorted(c["id"] for c in listing(manager, "?period=2026-Q3&status=draft")) == sorted(d["id"] for d in drafts)

    # ulardan faqat bittasi e'lon qilinadi
    assert publish(manager, drafts[0]["id"])["status"] == "published"
    for other in drafts[1:]:
        assert_error(manager.post(url_of(other["id"], "publish")), 409, "invalid_state")
    # qolganlarini o'chirish mumkin
    for other in drafts[1:]:
        assert manager.delete(url_of(other["id"])).status_code == 204
    assert [c["id"] for c in listing(manager, "?period=2026-Q3")] == [drafts[0]["id"]]


def test_invariant_16_baza_bir_davrga_ikkita_elon_qilingan_elonga_yol_qoymaydi(manager: APIClient, world: World) -> None:
    """Qisman unikal indeks (`period`, `status != draft`): view va servisni chetlab o'tganda ham."""
    second = create_draft(manager, [world.j1])
    third = create_draft(manager, [world.j1])
    holder = create_published(manager, [world.j1])
    live = {"scoring_snapshot": holder["scoringSnapshot"], "published_at": timezone.now()}

    with pytest.raises(IntegrityError), transaction.atomic():
        Campaign.objects.filter(pk=second["id"]).update(status="published", **live)
    with pytest.raises(IntegrityError), transaction.atomic():
        Campaign.objects.filter(pk=third["id"]).update(status="closed", closed_at=timezone.now(), **live)
    assert (row(second["id"])["status"], row(third["id"])["status"]) == ("draft", "draft")

    # boshqa davrda — cheklov yo'q
    assert Campaign.objects.filter(pk=second["id"]).update(period="2026-Q4", status="published", **live) == 1
    assert row(second["id"])["status"] == "published"


def test_invariant_16_elonda_shakl_kodlari_takrorlanmaydi(manager: APIClient, world: World) -> None:
    """Bir shakl ikki marta yoki bir kodning ikki versiyasi — `400`, `errors.templateIds`."""
    v2 = publish_template(manager, new_template_version(manager, world.j1.pk)["id"])  # v1 arxivga o'tdi
    before = database_state()

    twice = assert_error(manager.post(URL, campaign_body([v2["id"], v2["id"]]), format="json"), 400, "validation_error")
    assert "shaklining bir nechta versiyasi tanlangan" in text_of(twice["errors"]["templateIds"])

    both_versions = assert_error(manager.post(URL, campaign_body([world.j1.pk, v2["id"]]), format="json"), 400, "validation_error")
    assert "templateIds" in both_versions["errors"]
    assert database_state() == before

    draft = create_draft(manager, [v2["id"], world.j2])
    assert_error(patch(manager, draft["id"], {"version": 1, "templateIds": refs([world.j2, v2["id"], world.j2])}), 400, "validation_error")
    assert fetch(manager, draft["id"]) == draft


def test_invariant_16_baza_elonda_bir_xil_kodli_ikki_shaklga_yol_qoymaydi(manager: APIClient, world: World) -> None:
    """`(campaign, code)` va `(campaign, template)` unikal cheklovlari."""
    draft = campaign_obj(create_draft(manager, [world.j2])["id"])
    same_code = make_template("J1", status="archived")  # J1 kodli boshqa yozuv
    CampaignTemplate.objects.create(campaign=draft, template=world.j1, code="J1")

    with pytest.raises(IntegrityError), transaction.atomic():
        CampaignTemplate.objects.create(campaign=draft, template=same_code, code="J1")
    with pytest.raises(IntegrityError), transaction.atomic():
        CampaignTemplate.objects.create(campaign=draft, template=world.j2, code="J2")  # shu shakl allaqachon bog'langan
    assert sorted(CampaignTemplate.objects.filter(campaign=draft).values_list("code", flat=True)) == ["J1", "J2"]


# ───────────── 17: faqat qoralama tahrirlanadi va o'chiriladi; e'lon qilish bir marta ─────────────


@pytest.mark.parametrize("status", ["published", "closed"])
def test_invariant_17_elon_qilingan_elon_tahrirlanmaydi_ochirilmaydi_qayta_elon_qilinmaydi(
    manager: APIClient, world: World, status: str
) -> None:
    campaign = create_published(manager, [world.j1, world.j2])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    before = database_state()

    changes: list[dict[str, Any]] = [
        {"title": "Yashirin tahrir"},
        {"period": "2026-Q4"},
        {"deadline": (DEADLINE + DAY).isoformat()},
        {"reminders": [7]},
        {"latePolicy": {"perDay": 0, "cap": 0, "graceDays": 0}},
        {"templateIds": refs([world.j1])},
        {"audience": {"levels": ["region"]}},
    ]
    for fields in changes:
        error = assert_error(patch(manager, campaign["id"], {"version": campaign["version"], **fields}), 409, "invalid_state")
        assert "Faqat qoralama e'lonni tahrirlash mumkin" in error["detail"]

    error = assert_error(manager.delete(url_of(campaign["id"])), 409, "invalid_state")
    assert "Faqat qoralama e'lonni o'chirish mumkin" in error["detail"]

    error = assert_error(manager.post(url_of(campaign["id"], "publish")), 409, "invalid_state")
    assert "E'lon allaqachon e'lon qilingan" in error["detail"]

    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before
    assert audit_actions(campaign["id"]).count("campaign.publish") == 1


@pytest.mark.parametrize("status", ["published", "closed"])
def test_invariant_17_model_ham_himoyalaydi(manager: APIClient, world: World, status: str) -> None:
    """View'ni chetlab o'tgan kod ham qotgan maydonni o'zgartira olmaydi (to'liq ro'yxat — `test_model_protection.py`)."""
    campaign = create_published(manager, [world.j1])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    before = row(campaign["id"])

    stored = Campaign.objects.get(pk=campaign["id"])
    stored.title = "Yashirin tahrir"
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk=campaign["id"]).update(status="draft")
    assert row(campaign["id"]) == before


def test_holat_faqat_oldinga_ozgaradi(manager: APIClient, world: World) -> None:
    """`draft → published → closed`: API'da orqaga qaytaradigan amal yo'q, `status` ni tana orqali ham o'zgartirib bo'lmaydi."""
    draft = create_draft(manager, [world.j1])
    assert_error(patch(manager, draft["id"], {"version": 1, "status": "published"}), 400, "validation_error")
    assert_error(post_close(manager, draft["id"]), 409, "invalid_state")  # qoralamadan to'g'ridan-to'g'ri yopilmaydi

    published = publish(manager, draft["id"])
    closed = close(manager, published["id"])
    assert [draft["status"], published["status"], closed["status"]] == ["draft", "published", "closed"]
    assert audit_actions(draft["id"]) == ["campaign.create", "campaign.publish", "campaign.close"]


# ───────────── 18: ball sozlamalari va shakl versiyalari e'lon paytida qotiriladi ─────────────


def test_invariant_18_snapshot_va_shakl_versiyalari_elon_paytida_qotadi(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1, world.j2])
    frozen = campaign["scoringSnapshot"]
    assert frozen is not None
    linked = [(ref["templateId"], ref["version"], ref["code"]) for ref in campaign["templateIds"]]
    assert linked == [(world.j1.pk, 1, "J1"), (world.j2.pk, 1, "J2")]

    # sozlamalar o'zgaradi, J1 ning yangi versiyasi e'lon qilinadi
    change_settings(manager, perRuleCap=frozen["perRuleCap"] + 7, templateWeights={"J1": 40, "J2": 1})
    v2 = publish_template(manager, new_template_version(manager, world.j1.pk)["id"])
    assert v2["id"] != world.j1.pk

    after = fetch(manager, campaign["id"])
    assert after["scoringSnapshot"] == frozen
    assert [(ref["templateId"], ref["version"], ref["code"]) for ref in after["templateIds"]] == linked  # hanuz v1
    assert (after["status"], after["version"]) == ("published", campaign["version"])

    # yopilgandan keyin ham
    closed = close(manager, campaign["id"])
    change_settings(manager, perRuleCap=frozen["perRuleCap"] + 9)
    final = fetch(manager, closed["id"])
    assert final["scoringSnapshot"] == frozen
    assert [(ref["templateId"], ref["version"], ref["code"]) for ref in final["templateIds"]] == linked


def test_invariant_18_model_snapshotni_ozgartirishga_yol_qoymaydi(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    before = row(campaign["id"])
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk=campaign["id"]).update(scoring_snapshot={"base": 1})
    stored = Campaign.objects.get(pk=campaign["id"])
    stored.scoring_snapshot = {**stored.scoring_snapshot, "perRuleCap": 0}
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save()
    assert row(campaign["id"]) == before


def test_qaror_shaklning_yangi_versiyasi_elon_qilinsa_faol_elon_eski_versiya_bilan_davom_etadi(manager: APIClient, world: World) -> None:
    """19-invariant qarori (e'lon tomoni): avvalgi versiya avtomatik arxivga o'tadi, faol e'lon esa buzilmaydi."""
    campaign = create_published(manager, [world.j1, world.j2])
    plan_before = monitoring(manager, campaign["id"])
    preview_before = close_preview(manager, campaign["id"])

    v2 = publish_template(manager, new_template_version(manager, world.j1.pk)["id"])
    assert v2["status"] == "published"

    after = fetch(manager, campaign["id"])
    assert after["status"] == "published"
    assert after["templateIds"][0] == {**campaign["templateIds"][0], "status": "archived"}  # o'sha yozuv, endi arxivda
    assert after["templateIds"][1] == campaign["templateIds"][1]
    assert {key: value for key, value in after.items() if key != "templateIds"} == {
        key: value for key, value in campaign.items() if key != "templateIds"
    }
    # qamrov va kutilayotgan hisobotlar soni o'zgarmagan
    assert monitoring(manager, campaign["id"]) == plan_before
    assert close_preview(manager, campaign["id"]) == preview_before
    # e'lon ustidagi amallar ham ishlayveradi
    assert extend(manager, campaign["id"], None, DEADLINE + DAY)["status"] == "published"
    assert close(manager, campaign["id"])["status"] == "closed"


# ───────────── 20: uzaytirilgan muddat amaldagidan keyin; yopilgan e'londa uzaytirish yo'q ─────────────


def test_invariant_20_uzaytirilgan_muddat_amaldagidan_keyin_boladi(manager: APIClient, world: World) -> None:
    campaign = create_published(manager, [world.j1])
    org = world.tree.kosonsoy

    for org_id in (None, org.pk):
        for not_later in (DEADLINE - DAY, DEADLINE):
            error = assert_error(post_extend(manager, campaign["id"], org_id, not_later), 400, "validation_error")
            assert "Yangi muddat amaldagi muddatdan keyin bo'lishi kerak" in text_of(error["errors"]["deadline"])
    assert fetch(manager, campaign["id"]) == campaign

    extend(manager, campaign["id"], org.pk, DEADLINE + 4 * DAY)
    # tashkilot uchun endi amaldagi muddat — +4 kun
    error = assert_error(post_extend(manager, campaign["id"], org.pk, DEADLINE + 2 * DAY), 400, "validation_error")
    assert "deadline" in error["errors"]
    # umumiy muddat uchun esa hanuz `DEADLINE`
    assert extend(manager, campaign["id"], None, DEADLINE + 2 * DAY)["extensions"][-1]["orgId"] is None


def test_invariant_20_yopilgan_elonda_uzaytirish_yoq(manager: APIClient, world: World) -> None:
    closed = create_closed(manager, [world.j1])
    before = database_state()
    for org_id in (None, world.tree.kosonsoy.pk):
        error = assert_error(post_extend(manager, closed["id"], org_id, DEADLINE + 30 * DAY), 409, "invalid_state")
        assert "Faqat faol e'lon muddatini uzaytirish mumkin" in error["detail"]
    assert fetch(manager, closed["id"]) == closed
    assert database_state() == before


# ───────────── eslatma faqat faol e'londa ─────────────


def test_eslatma_faqat_faol_elonda(manager: APIClient, world: World) -> None:
    org_ids = [world.tree.kosonsoy.pk]
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    closed = create_closed(manager, [world.j1], period="2026-Q2")
    active = create_published(manager, [world.j1], period="2026-Q3")

    for campaign in (draft, closed):
        error = assert_error(post_remind(manager, campaign["id"], org_ids), 409, "invalid_state")
        assert "Eslatma faqat faol e'lon bo'yicha yuboriladi" in error["detail"]
    r = post_remind(manager, active["id"], org_ids)
    assert r.status_code == 200, r.content
    assert r.json()["count"] == 1
