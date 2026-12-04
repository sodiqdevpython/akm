"""`manage.py reset_test_data` — sinov ma'lumotlarini tozalash (docs/admin-spec.md, 5-bo'lim).

- `--yes-i-have-a-backup` bayrog'isiz ishlamaydi (xato, hech narsa o'chmaydi);
- tasdiq: `TOZALASH` deb yozish; boshqa javob — hech narsa o'chmaydi (chiqish kodi 1); `--noinput` — so'ralmaydi;
- o'chadi: barcha e'lonlar (har qanday holatda) va ularning shakl bog'lanishlari, qamrovi, muddat uzaytirishlari; barcha
  hisobotlar va ularning yuborish nusxalari, holat tarixi, katak izohlari, fayl yozuvlari, asoslashlar; barcha
  bildirishnomalar va «o'qildi» belgilari;
- qoladi: foydalanuvchilar, tashkilotlar, hududlar, shakllar, ball va tizim sozlamalari, audit jurnali (mavjud yozuvlari
  bilan), moderatsiya so'rovlari, diskdagi fayllar;
- oxirida audit `system.reset_test_data` (`before` — jadval bo'yicha o'chirilgan yozuvlar soni).
"""

from __future__ import annotations

import os
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from apps.core.models import AuditLog, SystemSettings, User
from apps.organizations.models import Organization, ProfileChangeRequest, Region
from apps.organizations.tests.utils import client_as
from apps.templates.models import Template

from .utils import (
    DAY,
    World,
    attach,
    close_campaign,
    create_draft,
    extend,
    fill_and_submit,
    justify,
    manager_comment,
    only,
    open_campaign,
    open_dates,
    save,
    sub_id,
    warning_values,
)

pytestmark = pytest.mark.django_db

COMMAND = "reset_test_data"
BACKUP = "--yes-i-have-a-backup"


def removed_models() -> list[Any]:
    """§5 «O'chiradi» ro'yxatidagi modellar."""
    from apps.campaigns.models import Campaign, CampaignAudience, CampaignTemplate, DeadlineExtension
    from apps.notifications.models import Notification, NotificationRead
    from apps.submissions.models import Attachment, CellComment, Justification, Submission, SubmissionEvent, SubmissionVersion

    return [
        Campaign,
        CampaignTemplate,
        CampaignAudience,
        DeadlineExtension,
        Submission,
        SubmissionVersion,
        SubmissionEvent,
        CellComment,
        Attachment,
        Justification,
        Notification,
        NotificationRead,
    ]


def kept_models() -> list[Any]:
    """§5 «Qoldiradi» ro'yxatidagi modellar (audit jurnali alohida tekshiriladi)."""
    from apps.templates.models import ScoringSettings

    return [User, Organization, Region, Template, ScoringSettings, SystemSettings, ProfileChangeRequest]


def removed_counts() -> dict[str, int]:
    return {model._meta.label: model.objects.count() for model in removed_models()}


def kept_rows() -> dict[str, list[Any]]:
    return {model._meta.label: sorted(model.objects.values_list("pk", flat=True)) for model in kept_models()}


def audience_links() -> int:
    """Qamrovning tashkilot / hudud bog'lanishlari (M2M oraliq jadvallari)."""
    from apps.campaigns.models import CampaignAudience

    return CampaignAudience.organizations.through.objects.count() + CampaignAudience.regions.through.objects.count()


def run(*args: str, **options: Any) -> str:
    out = StringIO()
    call_command(COMMAND, *args, stdout=out, stderr=StringIO(), **options)
    return out.getvalue()


@pytest.fixture
def filled(
    manager: APIClient,
    world: World,
    campaign: dict[str, Any],
    district_akm: APIClient,
    own: int,
    chust_sub: int,
    neighbour_akm: APIClient,
) -> dict[str, Any]:
    """Har bir «o'chadigan» jadvalda kamida bitta yozuv; «qoladigan» jadvallarda ham yozuvlar bor."""
    from apps.notifications.models import Notification, NotificationRead
    from apps.notifications.services import notify
    from apps.submissions.models import Attachment
    from apps.templates import scoring_settings

    tree = world.tree
    # faol e'lon: hisobot — saqlangan, asoslangan, fayl, izoh; qo'shnisi — yuborilgan (nusxa, tarix)
    save(district_akm, own, warning_values())
    justify(district_akm, own)
    attach(district_akm, own)
    manager_comment(own)
    fill_and_submit(neighbour_akm, chust_sub)
    # alohida muddat uzaytirish
    from django.utils import timezone

    extend(manager, campaign["id"], tree.kosonsoy.pk, timezone.now() + 40 * DAY)
    # yopilgan e'lon (boshqa davr) va qoralama (qamrov — darajalar bo'yicha; tashkilotlar ro'yxati — alohida testda)
    closed = open_campaign(manager, [world.j2], period="2026-Q2")
    close_campaign(manager, closed["id"])
    draft = create_draft(manager, [world.j1], period="2026-Q4", audience={"levels": ["district"]}, **open_dates())
    # bildirishnoma va «o'qildi» belgisi
    note = notify(role="akm", kind="reminder", title="Sinov eslatmasi", org_id=tree.kosonsoy.pk)
    NotificationRead.objects.create(notification=note, user=User.objects.get(login="kosonsoy"))
    # qoladiganlar: moderatsiya so'rovi, sozlamalar
    ProfileChangeRequest.objects.create(organization=tree.chust, changes=[], requested_by=User.objects.get(login="chust"))
    SystemSettings.objects.get_or_create(pk=1)
    scoring_settings.current()
    client_as("rahbar", ["leader"])

    assert Notification.objects.exists()
    return {
        "campaign": campaign,
        "closed": closed,
        "draft": draft,
        "file": Attachment.objects.get().file.path,
        "own": sub_id(campaign, tree.kosonsoy, world.j1),
    }


def test_namunaviy_malumot_hamma_jadvalni_toldiradi(filled: dict[str, Any]) -> None:
    """Tayyorgarlik tekshiruvi: tozalanadigan har bir jadvalda yozuv bor (aks holda quyidagi testlar hech narsani tekshirmaydi)."""
    assert all(removed_counts().values()), removed_counts()
    assert all(kept_rows().values()), kept_rows()


def test_zaxira_bayrogisiz_ishlamaydi(filled: dict[str, Any]) -> None:
    before = removed_counts(), kept_rows(), AuditLog.objects.count()
    with pytest.raises(CommandError) as exc:
        run()
    assert "zaxira" in str(exc.value).lower()
    with pytest.raises(CommandError):
        run("--noinput")  # --noinput yolg'iz yetmaydi
    assert (removed_counts(), kept_rows(), AuditLog.objects.count()) == before


@pytest.mark.parametrize("answer", ["", "ha", "yes", "tozalash", "TOZALASH!"])
def test_notogri_tasdiq_hech_narsani_ochirmaydi(filled: dict[str, Any], monkeypatch: pytest.MonkeyPatch, answer: str) -> None:
    monkeypatch.setattr("builtins.input", lambda *a, **k: answer)
    before = removed_counts(), kept_rows(), AuditLog.objects.count()
    with pytest.raises((CommandError, SystemExit)) as exc:
        run(BACKUP)
    if isinstance(exc.value, SystemExit):
        assert exc.value.code == 1
    else:
        assert exc.value.returncode == 1
    assert (removed_counts(), kept_rows(), AuditLog.objects.count()) == before
    assert not AuditLog.objects.filter(action="system.reset_test_data").exists()


def test_tasdiq_sozi_bilan_tozalaydi(filled: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def fake_input(prompt: str = "") -> str:
        asked.append(prompt)
        return "TOZALASH"

    monkeypatch.setattr("builtins.input", fake_input)
    run(BACKUP)
    assert asked, "tasdiq so'ralmadi"
    assert not any(removed_counts().values()), removed_counts()


def test_noinput_bilan_hammasini_tozalaydi(filled: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def no_input(*a: Any, **k: Any) -> str:
        raise AssertionError("--noinput bilan tasdiq so'ralmasligi kerak")

    monkeypatch.setattr("builtins.input", no_input)
    counts = removed_counts()
    kept = kept_rows()
    audit_ids = list(AuditLog.objects.order_by("id").values_list("pk", "action", "object_id"))
    assert audit_ids

    run(BACKUP, "--noinput")

    # o'chdi: e'lonlar (har qanday holatda) va bog'langan hamma narsa, hisobotlar, bildirishnomalar
    assert removed_counts() == dict.fromkeys(counts, 0)
    # qoldi: foydalanuvchilar, tashkilotlar, hududlar, shakllar, sozlamalar, moderatsiya so'rovlari
    assert kept_rows() == kept
    # audit jurnali: eski yozuvlar joyida + bitta yangi `system.reset_test_data`
    after = list(AuditLog.objects.order_by("id").values_list("pk", "action", "object_id"))
    assert after[: len(audit_ids)] == audit_ids
    assert [action for _, action, _ in after[len(audit_ids) :]] == ["system.reset_test_data"]
    # diskdagi fayl o'chirilmaydi
    assert os.path.exists(filled["file"])


def test_audit_jadval_boyicha_ochirilgan_yozuvlar_soni(filled: dict[str, Any]) -> None:
    counts = removed_counts()
    run(BACKUP, "--noinput")
    (entry,) = AuditLog.objects.filter(action="system.reset_test_data")
    assert isinstance(entry.before, dict)
    assert all(isinstance(v, int) for v in entry.before.values()), entry.before
    # jadval nomlari spetsifikatsiyada aytilmagan — sonlar tekshiriladi: har bir o'chirilgan jadval bo'yicha
    reported = sorted(v for v in entry.before.values() if v)
    expected = sorted(v for v in counts.values() if v)
    assert sum(entry.before.values()) >= sum(counts.values())  # M2M oraliq jadvallari alohida hisoblanishi mumkin
    for value in expected:
        assert value in reported, (value, entry.before)


def test_natijada_jadval_boyicha_sonlar_chiqadi(filled: dict[str, Any]) -> None:
    counts = removed_counts()
    out = run(BACKUP, "--noinput")
    for value in counts.values():
        assert str(value) in out


def test_qayta_ishga_tushirish_hech_narsa_qilmaydi(filled: dict[str, Any]) -> None:
    run(BACKUP, "--noinput")
    kept = kept_rows()
    audit_count = AuditLog.objects.count()
    run(BACKUP, "--noinput")
    assert not any(removed_counts().values())
    assert kept_rows() == kept
    assert AuditLog.objects.count() == audit_count


def test_tozalangandan_keyin_yangi_elon_ishlaydi(filled: dict[str, Any], manager: APIClient, world: World) -> None:
    """Tozalangan baza yaroqli: o'sha davr uchun yangi e'lon e'lon qilinadi va hisobotlar yaratiladi."""
    from apps.submissions.models import Submission

    run(BACKUP, "--noinput")
    campaign = open_campaign(manager, [world.j1])
    assert Submission.objects.filter(campaign_id=campaign["id"]).exists()


@pytest.mark.django_db(transaction=True)
def test_tashkilot_va_hudud_royxatli_qamrov_ham_ochadi(manager: APIClient, world: World) -> None:
    """Qamrov (§5: «qamrov» o'chadi) tashkilotlar / hududlar ro'yxati bilan berilgan bo'lsa ham buyruq ishlaydi.

    Haqiqiy tranzaksiya (`transaction=True`): buyruqning tranzaksiyasi o'zi yakunlanadi — bog'langan yozuv qolib ketsa,
    xato shu yerda chiqadi (test oxirida emas)."""
    tree = world.tree
    create_draft(manager, [world.j1], period="2026-Q4", audience=only(tree.kosonsoy, tree.olot), **open_dates())
    create_draft(manager, [world.j1], period="2027-Q1", audience={"levels": ["district"], "regionIds": [tree.nm.pk]}, **open_dates())
    open_campaign(manager, [world.j1], audience=only(tree.chust))
    assert audience_links() > 0
    kept = kept_rows()

    run(BACKUP, "--noinput")

    assert not any(removed_counts().values()), removed_counts()
    assert audience_links() == 0
    assert kept_rows() == kept
    assert AuditLog.objects.filter(action="system.reset_test_data").count() == 1
