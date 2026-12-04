"""Model darajasidagi himoya va baza cheklovlari — view va servislarni chetlab o'tgan kod ham buzolmasligi kerak.

Spetsifikatsiya: docs/campaigns-spec.md — 2.5 (`PublishedCampaignImmutable`: qotgan maydonlar, holat faqat oldinga,
`deadline` faqat kechroqqa, `save()` / `update()` / `bulk_update`, shakl bog'lanishlari va qamrov; `CampaignNotDeletable`;
`ExtensionImmutable`; qoralama cheklanmaydi), 2.1 («Baza cheklovlari»), 2.2 (`(campaign, template)` va `(campaign, code)`
yagona — `test_invariants.py` da), 1 (davr ustunida faqat umumiy format cheklovi).

E'lonlar API orqali tayyorlanadi (yaratish → e'lon qilish → yopish), buzishga urinishlar esa to'g'ridan-to'g'ri ORM orqali.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.campaigns.models import (
    Campaign,
    CampaignAudience,
    CampaignNotDeletable,
    CampaignTemplate,
    DeadlineExtension,
    ExtensionImmutable,
    PublishedCampaignImmutable,
)
from apps.core.models import User
from apps.core.tests.utils import create_user

from .utils import (
    DAY,
    DEADLINE,
    MANAGER_LOGIN,
    OPENS_AT,
    TASHKENT,
    World,
    close,
    create_draft,
    extend,
    fetch,
    publish,
    published_template,
    row,
)

pytestmark = pytest.mark.django_db

LONG_AGO = datetime(2020, 1, 1, 9, 0, tzinfo=TASHKENT)
FROZEN = ["published", "closed"]
#: e'lon qilingandan keyin o'zgarmaydigan maydonlar (2.5)
FROZEN_FIELDS = (
    "title",
    "period",
    "opens_at",
    "reminders",
    "late_policy",
    "scoring_snapshot",
    "published_at",
    "published_by",
    "created_by",
)
#: bo'shatib (NULL qilib) ham bo'lmaydigan qotgan maydonlar
NULLABLE_FROZEN_FIELDS = ("scoring_snapshot", "published_at", "published_by", "created_by")


def campaign_in(status: str, manager: APIClient, world: World, **over: Any) -> int:
    """Berilgan holatdagi e'lon (API orqali): J1 + J2; qamrov — Namangan hududi va aniq Kosonsoy (ikkala M2M ham bo'sh emas)."""
    tree = world.tree
    over.setdefault("audience", {"levels": ["region", "district"], "regionIds": [tree.nm.pk], "orgIds": [tree.kosonsoy.pk]})
    campaign = create_draft(manager, [world.j1, world.j2], **over)
    if status != "draft":
        campaign = publish(manager, campaign["id"])
    if status == "closed":
        campaign = close(manager, campaign["id"])
    assert campaign["status"] == status
    return campaign["id"]


def other_user() -> User:
    return create_user("begona", ["manager"])


def frozen_value(field: str) -> Any:
    """Qotgan maydon uchun joriy qiymatdan farq qiladigan yangi qiymat."""
    if field in ("published_by", "created_by"):
        return other_user()
    return {
        "title": "Yashirin tahrir",
        "period": "2030-Y",
        "opens_at": OPENS_AT - DAY,
        "reminders": [10],
        "late_policy": {"perDay": 99, "cap": 99, "graceDays": 9},
        "scoring_snapshot": {"base": 1},
        "published_at": LONG_AGO,
    }[field]


def test_himoya_istisnolari_runtime_error_vorisi() -> None:
    for error in (PublishedCampaignImmutable, CampaignNotDeletable, ExtensionImmutable):
        assert issubclass(error, RuntimeError)


# ───────────── PublishedCampaignImmutable: qotgan maydonlar ─────────────


@pytest.mark.parametrize("status", FROZEN)
@pytest.mark.parametrize("field", FROZEN_FIELDS)
def test_qotgan_maydon_save_bilan_ozgarmaydi(manager: APIClient, world: World, status: str, field: str) -> None:
    pk = campaign_in(status, manager, world)
    before = row(pk)
    value = frozen_value(field)

    stored = Campaign.objects.get(pk=pk)
    assert getattr(stored, field) != value
    setattr(stored, field, value)
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save(update_fields=[field])
    assert row(pk) == before


@pytest.mark.parametrize("status", FROZEN)
@pytest.mark.parametrize("field", FROZEN_FIELDS)
def test_qotgan_maydon_queryset_update_bilan_ozgarmaydi(manager: APIClient, world: World, status: str, field: str) -> None:
    pk = campaign_in(status, manager, world)
    before = row(pk)
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(**{field: frozen_value(field)})
    assert row(pk) == before


@pytest.mark.parametrize("status", FROZEN)
@pytest.mark.parametrize("field", NULLABLE_FROZEN_FIELDS)
def test_qotgan_maydonni_boshatib_ham_bolmaydi(manager: APIClient, world: World, status: str, field: str) -> None:
    pk = campaign_in(status, manager, world)
    before = row(pk)
    stored = Campaign.objects.get(pk=pk)
    setattr(stored, field, None)
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(**{field: None})
    assert row(pk) == before


@pytest.mark.parametrize("status", FROZEN)
def test_tanlovda_qoralama_bolmagan_elon_bolsa_update_rad_etiladi(manager: APIClient, world: World, status: str) -> None:
    frozen = campaign_in(status, manager, world, period="2026-Q1")
    draft = campaign_in("draft", manager, world, period="2026-Q2")
    before = (row(frozen), row(draft))
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.all().update(title="Hammasiga yangi nom")
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk__in=[frozen, draft]).update(reminders=[2], late_policy={"perDay": 0, "cap": 0, "graceDays": 0})
    assert (row(frozen), row(draft)) == before


# ───────────── PublishedCampaignImmutable: holat faqat oldinga ─────────────

BACKWARD = [("published", "draft"), ("closed", "published"), ("closed", "draft")]


@pytest.mark.parametrize(("start", "target"), BACKWARD)
def test_holat_orqaga_qaytmaydi_save(manager: APIClient, world: World, start: str, target: str) -> None:
    pk = campaign_in(start, manager, world)
    before = row(pk)
    stored = Campaign.objects.get(pk=pk)
    stored.status = target
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save(update_fields=["status"])
    assert row(pk) == before


@pytest.mark.parametrize(("start", "target"), BACKWARD)
def test_holat_orqaga_qaytmaydi_queryset_update(manager: APIClient, world: World, start: str, target: str) -> None:
    pk = campaign_in(start, manager, world)
    before = row(pk)
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(status=target)
    assert row(pk) == before


def test_elon_qilingan_elonni_model_orqali_yopish_mumkin_save(manager: APIClient, world: World) -> None:
    """Yagona ruxsat etilgan holat o'tishi: `published → closed`."""
    pk = campaign_in("published", manager, world)
    before = row(pk)
    now = timezone.now()
    stored = Campaign.objects.get(pk=pk)
    stored.status, stored.closed_at, stored.closed_by = "closed", now, User.objects.get(login=MANAGER_LOGIN)
    stored.save()

    after = row(pk)
    assert (after["status"], after["closed_at"], after["closed_by_id"]) == ("closed", now, stored.closed_by.pk)
    for field in (*FROZEN_FIELDS[:7], "published_by_id", "created_by_id", "deadline"):
        assert after[field] == before[field], field


def test_elon_qilingan_elonni_model_orqali_yopish_mumkin_update(manager: APIClient, world: World) -> None:
    pk = campaign_in("published", manager, world)
    now = timezone.now()
    assert Campaign.objects.filter(pk=pk).update(status="closed", closed_at=now) == 1
    after = row(pk)
    assert (after["status"], after["closed_at"]) == ("closed", now)


def test_yopish_bilan_birga_qotgan_maydonni_ozgartirib_bolmaydi(manager: APIClient, world: World) -> None:
    pk = campaign_in("published", manager, world)
    before = row(pk)
    stored = Campaign.objects.get(pk=pk)
    stored.status, stored.closed_at, stored.title = "closed", timezone.now(), "Yashirin tahrir"
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(status="closed", closed_at=timezone.now(), scoring_snapshot={"base": 1})
    assert row(pk) == before


# ───────────── PublishedCampaignImmutable: deadline va yopilish belgilari ─────────────


def test_elon_qilingan_elonda_muddat_faqat_kechroqqa_suriladi(manager: APIClient, world: World) -> None:
    pk = campaign_in("published", manager, world)
    before = row(pk)
    for earlier in (DEADLINE - DAY, DEADLINE - 30 * DAY):
        stored = Campaign.objects.get(pk=pk)
        stored.deadline = earlier
        with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
            stored.save()
        with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
            stored.save(update_fields=["deadline"])
        with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
            Campaign.objects.filter(pk=pk).update(deadline=earlier)
    assert row(pk) == before

    # kechroqqa — mumkin (umumiy uzaytirish shunday ishlaydi)
    stored = Campaign.objects.get(pk=pk)
    stored.deadline = DEADLINE + 3 * DAY
    stored.save()
    assert row(pk)["deadline"] == DEADLINE + 3 * DAY
    assert Campaign.objects.filter(pk=pk).update(deadline=DEADLINE + 5 * DAY) == 1
    assert row(pk)["deadline"] == DEADLINE + 5 * DAY
    # endi +5 kundan oldingi har qanday qiymat — orqaga surish
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(deadline=DEADLINE + 4 * DAY)
    assert row(pk)["deadline"] == DEADLINE + 5 * DAY


@pytest.mark.parametrize("shift", [-DAY, DAY], ids=["oldinroq", "kechroq"])
def test_yopilgan_elonda_muddat_umuman_ozgarmaydi(manager: APIClient, world: World, shift: Any) -> None:
    pk = campaign_in("closed", manager, world)
    before = row(pk)
    stored = Campaign.objects.get(pk=pk)
    stored.deadline = DEADLINE + shift
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        stored.save()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(deadline=DEADLINE + shift)
    assert row(pk) == before


def test_yopilgan_elonda_yopilish_vaqti_va_muallifi_ozgarmaydi(manager: APIClient, world: World) -> None:
    pk = campaign_in("closed", manager, world)
    before = row(pk)
    other = other_user()
    for field, value in (("closed_at", LONG_AGO), ("closed_at", None), ("closed_by", other), ("closed_by", None)):
        stored = Campaign.objects.get(pk=pk)
        setattr(stored, field, value)
        with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
            stored.save()
        with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
            Campaign.objects.filter(pk=pk).update(**{field: value})
    assert row(pk) == before


# ───────────── PublishedCampaignImmutable: bulk_update ─────────────


@pytest.mark.parametrize("status", FROZEN)
@pytest.mark.parametrize(
    "fields",
    [["title"], ["deadline"], ["status", "closed_at"], ["reminders", "late_policy"], ["updated_at"]],
    ids=lambda fields: "+".join(fields),
)
def test_bulk_update_qoralama_bolmagan_elonni_maydondan_qati_nazar_rad_etadi(
    manager: APIClient, world: World, status: str, fields: list[str]
) -> None:
    pk = campaign_in(status, manager, world)
    before = row(pk)
    stored = Campaign.objects.get(pk=pk)
    stored.title, stored.deadline, stored.reminders = "Yashirin tahrir", DEADLINE + 30 * DAY, [10]
    stored.late_policy = {"perDay": 0, "cap": 0, "graceDays": 0}
    stored.status, stored.closed_at, stored.updated_at = "closed", timezone.now(), timezone.now()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.bulk_update([stored], fields)
    assert row(pk) == before


def test_bulk_update_royxatida_bitta_qoralama_bolmagan_elon_ham_yetarli(manager: APIClient, world: World) -> None:
    frozen = Campaign.objects.get(pk=campaign_in("published", manager, world, period="2026-Q1"))
    draft = Campaign.objects.get(pk=campaign_in("draft", manager, world, period="2026-Q2"))
    before = (row(frozen.pk), row(draft.pk))
    frozen.title = draft.title = "Hammasiga yangi nom"
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        Campaign.objects.bulk_update([draft, frozen], ["title"])
    assert (row(frozen.pk), row(draft.pk)) == before


def test_bulk_update_qoralamalar_uchun_ishlaydi(manager: APIClient, world: World) -> None:
    first = Campaign.objects.get(pk=campaign_in("draft", manager, world, period="2026-Q1"))
    second = Campaign.objects.get(pk=campaign_in("draft", manager, world, period="2026-Q2"))
    first.title, second.title = "Birinchi", "Ikkinchi"
    Campaign.objects.bulk_update([first, second], ["title"])
    assert (row(first.pk)["title"], row(second.pk)["title"]) == ("Birinchi", "Ikkinchi")


# ───────────── PublishedCampaignImmutable: shakl bog'lanishlari va qamrov ─────────────


@pytest.mark.parametrize("status", FROZEN)
def test_qoralama_bolmagan_elonning_shakl_boglanishlari_ozgarmaydi(manager: APIClient, world: World, status: str) -> None:
    """`CampaignTemplate`: yaratish, o'zgartirish, o'chirish — obyekt orqali ham, queryset orqali ham."""
    pk = campaign_in(status, manager, world)
    before = fetch(manager, pk)
    campaign = Campaign.objects.get(pk=pk)
    extra = published_template("J3")
    links = CampaignTemplate.objects.filter(campaign_id=pk)
    assert links.count() == 2

    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        CampaignTemplate.objects.create(campaign=campaign, template=extra, code="J3")
    link = links.get(template=world.j1)
    link.template, link.code = extra, "J3"
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        link.save()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        links.get(template=world.j2).delete()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        CampaignTemplate.objects.filter(campaign_id=pk).update(code="ZZ9")
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        CampaignTemplate.objects.filter(campaign_id=pk, template=world.j1).update(template=extra)
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        CampaignTemplate.objects.filter(campaign_id=pk).delete()

    assert sorted(links.values_list("template_id", "code")) == sorted([(world.j1.pk, "J1"), (world.j2.pk, "J2")])
    assert fetch(manager, pk) == before


@pytest.mark.parametrize("status", FROZEN)
def test_qoralama_bolmagan_elonning_qamrov_yozuvi_ozgarmaydi(manager: APIClient, world: World, status: str) -> None:
    """`CampaignAudience`: yaratish, o'zgartirish, o'chirish — obyekt orqali ham, queryset orqali ham."""
    pk = campaign_in(status, manager, world)
    before = fetch(manager, pk)
    campaign = Campaign.objects.get(pk=pk)

    audience = CampaignAudience.objects.get(campaign_id=pk)
    audience.levels = ["district"]
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        audience.save()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        CampaignAudience.objects.get(campaign_id=pk).delete()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        CampaignAudience.objects.filter(campaign_id=pk).update(levels=["district"])
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        CampaignAudience.objects.filter(campaign_id=pk).delete()
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        CampaignAudience.objects.create(campaign=campaign, levels=["region"])

    assert CampaignAudience.objects.filter(campaign_id=pk).count() == 1
    assert fetch(manager, pk) == before


@pytest.mark.parametrize("status", FROZEN)
@pytest.mark.parametrize("action", ["add", "remove", "set", "clear"])
def test_qoralama_bolmagan_elon_qamrovining_hududlar_royxati_ozgarmaydi(manager: APIClient, world: World, status: str, action: str) -> None:
    tree = world.tree
    pk = campaign_in(status, manager, world)  # `regions` = [Namangan]
    before = fetch(manager, pk)
    regions = CampaignAudience.objects.get(campaign_id=pk).regions
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        if action == "add":
            regions.add(tree.bu)
        elif action == "remove":
            regions.remove(tree.nm)
        elif action == "set":
            regions.set([tree.bu])
        else:
            regions.clear()
    assert list(CampaignAudience.objects.get(campaign_id=pk).regions.values_list("pk", flat=True)) == [tree.nm.pk]
    assert fetch(manager, pk) == before


@pytest.mark.parametrize("status", FROZEN)
@pytest.mark.parametrize("action", ["add", "remove", "set", "clear"])
def test_qoralama_bolmagan_elon_qamrovining_tashkilotlar_royxati_ozgarmaydi(
    manager: APIClient, world: World, status: str, action: str
) -> None:
    tree = world.tree
    pk = campaign_in(status, manager, world)  # `organizations` = [Kosonsoy]
    before = fetch(manager, pk)
    organizations = CampaignAudience.objects.get(campaign_id=pk).organizations
    with pytest.raises(PublishedCampaignImmutable), transaction.atomic():
        if action == "add":
            organizations.add(tree.chust)
        elif action == "remove":
            organizations.remove(tree.kosonsoy)
        elif action == "set":
            organizations.set([tree.chust])
        else:
            organizations.clear()
    assert list(CampaignAudience.objects.get(campaign_id=pk).organizations.values_list("pk", flat=True)) == [tree.kosonsoy.pk]
    assert fetch(manager, pk) == before


# ───────────── CampaignNotDeletable ─────────────


@pytest.mark.parametrize("status", FROZEN)
def test_qoralama_bolmagan_elon_ochirilmaydi(manager: APIClient, world: World, status: str) -> None:
    pk = campaign_in(status, manager, world, period="2026-Q1")
    campaign_in("draft", manager, world, period="2026-Q2")
    before = fetch(manager, pk)
    with pytest.raises(CampaignNotDeletable), transaction.atomic():
        Campaign.objects.get(pk=pk).delete()
    with pytest.raises(CampaignNotDeletable), transaction.atomic():
        Campaign.objects.filter(pk=pk).delete()
    with pytest.raises(CampaignNotDeletable), transaction.atomic():
        Campaign.objects.all().delete()  # tanlovda qoralama ham bor
    assert Campaign.objects.count() == 2
    assert fetch(manager, pk) == before


def test_qoralama_boglanishlari_va_qamrovi_bilan_jismonan_ochiriladi(manager: APIClient, world: World) -> None:
    first = campaign_in("draft", manager, world, period="2026-Q1")
    second = campaign_in("draft", manager, world, period="2026-Q2")
    assert CampaignTemplate.objects.count() == 4 and CampaignAudience.objects.count() == 2

    Campaign.objects.get(pk=first).delete()
    assert not Campaign.objects.filter(pk=first).exists()
    assert not CampaignTemplate.objects.filter(campaign_id=first).exists()
    assert not CampaignAudience.objects.filter(campaign_id=first).exists()

    Campaign.objects.filter(pk=second).delete()
    assert (Campaign.objects.count(), CampaignTemplate.objects.count(), CampaignAudience.objects.count()) == (0, 0, 0)


# ───────────── ExtensionImmutable ─────────────


def test_uzaytirish_yozuvi_ozgarmaydi_va_ochirilmaydi(manager: APIClient, world: World) -> None:
    """`DeadlineExtension` — faqat qo'shiladi: obyekt orqali ham, queryset orqali ham."""
    pk = campaign_in("published", manager, world)
    extend(manager, pk, None, DEADLINE + DAY, "Umumiy uzaytirish")
    current = extend(manager, pk, world.tree.kosonsoy.pk, DEADLINE + 3 * DAY, "Alohida uzaytirish")
    assert DeadlineExtension.objects.filter(campaign_id=pk).count() == 2

    for extension in DeadlineExtension.objects.filter(campaign_id=pk):
        changes: dict[str, Any] = {"reason": "Yashirin tahrir", "deadline": DEADLINE + 30 * DAY, "previous_deadline": LONG_AGO}
        for field, value in changes.items():
            stored = DeadlineExtension.objects.get(pk=extension.pk)
            setattr(stored, field, value)
            with pytest.raises(ExtensionImmutable), transaction.atomic():
                stored.save()
            with pytest.raises(ExtensionImmutable), transaction.atomic():
                DeadlineExtension.objects.filter(pk=extension.pk).update(**{field: value})
        with pytest.raises(ExtensionImmutable), transaction.atomic():
            DeadlineExtension.objects.get(pk=extension.pk).delete()
        with pytest.raises(ExtensionImmutable), transaction.atomic():
            DeadlineExtension.objects.filter(pk=extension.pk).delete()
    with pytest.raises(ExtensionImmutable), transaction.atomic():
        DeadlineExtension.objects.all().delete()
    with pytest.raises(ExtensionImmutable), transaction.atomic():
        DeadlineExtension.objects.all().update(organization=world.tree.chust)

    assert fetch(manager, pk) == current


def test_yopilgan_elonning_uzaytirish_yozuvlari_ham_ozgarmaydi(manager: APIClient, world: World) -> None:
    pk = campaign_in("published", manager, world)
    extend(manager, pk, None, DEADLINE + DAY)
    closed = close(manager, pk)
    extension = DeadlineExtension.objects.get(campaign_id=pk)
    extension.reason = "Yashirin tahrir"
    with pytest.raises(ExtensionImmutable), transaction.atomic():
        extension.save()
    with pytest.raises(ExtensionImmutable), transaction.atomic():
        DeadlineExtension.objects.filter(campaign_id=pk).delete()
    assert fetch(manager, pk) == closed


@pytest.mark.parametrize("status", ["draft", "closed"])
def test_faol_bolmagan_elonga_uzaytirish_yozuvi_yaratilmaydi(manager: APIClient, world: World, status: str) -> None:
    pk = campaign_in(status, manager, world)
    campaign = Campaign.objects.get(pk=pk)
    author = User.objects.get(login=MANAGER_LOGIN)
    for organization in (None, world.tree.kosonsoy):
        with pytest.raises(ExtensionImmutable), transaction.atomic():
            DeadlineExtension.objects.create(
                campaign=campaign,
                organization=organization,
                deadline=DEADLINE + DAY,
                previous_deadline=DEADLINE,
                reason="Model orqali uzaytirish",
                created_by=author,
            )
    assert not DeadlineExtension.objects.filter(campaign_id=pk).exists()


def test_faol_elonga_uzaytirish_yozuvi_qoshiladi(manager: APIClient, world: World) -> None:
    pk = campaign_in("published", manager, world)
    extension = DeadlineExtension.objects.create(
        campaign=Campaign.objects.get(pk=pk),
        organization=world.tree.kosonsoy,
        deadline=DEADLINE + DAY,
        previous_deadline=DEADLINE,
        reason="Model orqali uzaytirish",
        created_by=User.objects.get(login=MANAGER_LOGIN),
    )
    assert list(DeadlineExtension.objects.filter(campaign_id=pk).values_list("pk", flat=True)) == [extension.pk]
    (shown,) = fetch(manager, pk)["extensions"]
    assert (shown["id"], shown["orgId"], shown["reason"]) == (extension.pk, world.tree.kosonsoy.pk, "Model orqali uzaytirish")


# ───────────── qoralama model darajasida cheklanmaydi ─────────────


def test_qoralama_model_darajasida_cheklanmaydi(manager: APIClient, world: World) -> None:
    """Biznes qoidalari — `services.py` / `transitions.py` da; model faqat e'lon qilingan e'lonni himoyalaydi."""
    tree = world.tree
    pk = campaign_in("draft", manager, world)
    other = other_user()

    stored = Campaign.objects.get(pk=pk)
    stored.title, stored.period, stored.reminders, stored.created_by = "Yangi nom", "2030-Y", [10], other
    stored.opens_at, stored.deadline = OPENS_AT - DAY, DEADLINE - DAY  # muddatni oldinga surish ham mumkin
    stored.save()
    after = row(pk)
    assert (after["title"], after["period"], after["reminders"], after["created_by_id"]) == ("Yangi nom", "2030-Y", [10], other.pk)
    assert (after["opens_at"], after["deadline"]) == (OPENS_AT - DAY, DEADLINE - DAY)

    assert Campaign.objects.filter(pk=pk).update(title="Yana yangi nom", late_policy={"perDay": 0, "cap": 0, "graceDays": 0}) == 1
    assert row(pk)["title"] == "Yana yangi nom"

    # shakl bog'lanishlari va qamrov
    extra = published_template("J3")
    CampaignTemplate.objects.create(campaign=stored, template=extra, code="J3")
    CampaignTemplate.objects.filter(campaign_id=pk, template=world.j2).delete()
    assert sorted(CampaignTemplate.objects.filter(campaign_id=pk).values_list("code", flat=True)) == ["J1", "J3"]

    audience = CampaignAudience.objects.get(campaign_id=pk)
    audience.levels = ["district"]
    audience.save()
    audience.regions.add(tree.bu)
    audience.regions.remove(tree.nm)
    audience.organizations.set([tree.chust, tree.olot])
    assert fetch(manager, pk)["audience"] == {
        "levels": ["district"],
        "regionIds": [tree.bu.pk],
        "orgIds": sorted([tree.chust.pk, tree.olot.pk]),
    }
    audience.organizations.clear()
    assert fetch(manager, pk)["audience"]["orgIds"] == []


# ───────────── baza cheklovlari (2.1) ─────────────


def test_baza_muddat_ochilishdan_keyin_bolishini_talab_qiladi(manager: APIClient, world: World) -> None:
    pk = campaign_in("draft", manager, world)
    for deadline in (OPENS_AT, OPENS_AT - DAY):
        with pytest.raises(IntegrityError), transaction.atomic():
            Campaign.objects.filter(pk=pk).update(deadline=deadline)
    with pytest.raises(IntegrityError), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(opens_at=DEADLINE)
    assert row(pk)["deadline"] == DEADLINE


@pytest.mark.parametrize("status", ["archived", "open", "", "DRAFT"])
def test_baza_nomalum_holatni_qabul_qilmaydi(manager: APIClient, world: World, status: str) -> None:
    pk = campaign_in("draft", manager, world)
    with pytest.raises(IntegrityError), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(status=status)
    assert row(pk)["status"] == "draft"


@pytest.mark.parametrize("period", ["2026-q3", "26-Q3", "2026-", "2026 Q3", "2026_Q3", "Q3-2026", ""], ids=repr)
def test_baza_davrning_umumiy_formatini_tekshiradi(manager: APIClient, world: World, period: str) -> None:
    pk = campaign_in("draft", manager, world)
    with pytest.raises(IntegrityError), transaction.atomic():
        Campaign.objects.filter(pk=pk).update(period=period)
    assert row(pk)["period"] == "2026-Q3"


@pytest.mark.parametrize("period", ["2026-9M", "2026-M9", "2026-Q5", "2026-ABCD1234"])
def test_baza_yangi_davr_turi_uchun_migratsiya_talab_qilmaydi(manager: APIClient, world: World, period: str) -> None:
    """Ustunda faqat umumiy format cheklovi bor (`^[0-9]{4}-[A-Z0-9]{1,8}$`): «9-oylik» kabi kalit bazaga sig'adi."""
    pk = campaign_in("draft", manager, world)
    assert Campaign.objects.filter(pk=pk).update(period=period) == 1
    assert row(pk)["period"] == period


def test_baza_qoralama_bolmagan_elonda_snapshot_va_elon_vaqtini_talab_qiladi(manager: APIClient, world: World) -> None:
    pk = campaign_in("draft", manager, world)
    snapshot = {"base": 100}
    now = timezone.now()
    incomplete: list[dict[str, Any]] = [
        {"status": "published"},
        {"status": "published", "scoring_snapshot": snapshot},
        {"status": "published", "published_at": now},
        {"status": "closed", "scoring_snapshot": snapshot, "published_at": now},  # `closed_at` yo'q
        {"status": "closed", "closed_at": now},
    ]
    for values in incomplete:
        with pytest.raises(IntegrityError), transaction.atomic():
            Campaign.objects.filter(pk=pk).update(**values)
    assert row(pk)["status"] == "draft"

    assert Campaign.objects.filter(pk=pk).update(status="published", scoring_snapshot=snapshot, published_at=now) == 1
    assert row(pk)["status"] == "published"
