"""E'lon amallaridan hisobotlar (`submissions`) va bildirishnomalarga (`notifications`) — YAGONA ulanish joyi.

`transitions.py` / `services.py` / `coverage.py` bu funksiyalarni modul orqali chaqiradi (`hooks.on_published(...)`). Amal
ilgaklari (`on_*`) amal tranzaksiyasi ICHIDA, holat o'zgarganidan keyin chaqiriladi: ilgak xato bersa — butun amal bekor
bo'ladi (reja 4.4: «hisobotlar va bildirishnoma — bitta tranzaksiyada»).

`apps.submissions` va `apps.notifications` faqat funksiya ichida import qilinadi: bog'liqlik bir tomonlama qoladi.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .coverage import Plan
    from .models import Campaign, DeadlineExtension


def _notify_akm(org_id: int, kind: str, title: str, body: str, href: str = "/akm/reports") -> None:
    from apps.notifications.services import notify

    notify(role="akm", org_id=org_id, kind=kind, title=title, body=body, href=href)


def _local(value: Any) -> str:
    from apps.notifications.services import local

    return local(value)


def on_published(campaign: Campaign, plan: Plan) -> None:
    """E'lon qilindi: rejadagi har bir (tashkilot, shakl) uchun `not_started` hisobot (bor juftlik qayta yaratilmaydi);
    hisobot yaratilgan har bir tashkilotga `campaign_published`."""
    from apps.submissions import transitions

    if not transitions.create_for_campaign(campaign, plan):
        return
    for org_id, forms in Counter(org_id for org_id, _ in plan.pairs).items():
        _notify_akm(
            org_id, "campaign_published", "Yangi hisobot yuborildi", f"{campaign.title} — {forms} ta shakl to'ldirish uchun yuborildi."
        )


def on_extended(campaign: Campaign, extension: DeadlineExtension) -> None:
    """Muddat uzaytirildi: `missed` hisobotlar → `not_started` (alohida uzaytirishda — faqat shu tashkilotniki);
    tashkilotga (yoki qamrovdagilarning hammasiga) «Muddat uzaytirildi»."""
    from apps.submissions import transitions

    from . import coverage

    transitions.reopen_missed(campaign, extension)
    targets = [extension.organization_id] if extension.organization_id else coverage.current(campaign).org_ids
    for org_id in targets:
        _notify_akm(
            org_id,
            "reminder",
            "Muddat uzaytirildi",
            f"{campaign.title}: yangi muddat {_local(extension.deadline)}. {extension.reason}",
            "/akm/dashboard",
        )


def on_closed(campaign: Campaign) -> None:
    """E'lon yopildi: `not_started` / `draft` / `returned` hisobotlar → `missed`; shunday shakli bor tashkilotlarga
    `deadline_missed`."""
    from apps.submissions import transitions
    from apps.submissions.models import EDITABLE, Submission

    pending = list(
        Submission.objects.filter(campaign=campaign, status__in=EDITABLE).order_by("pk").values_list("organization_id", "template__code")
    )
    transitions.close_campaign(campaign)
    codes: dict[int, list[str]] = {}
    for org_id, code in pending:
        codes.setdefault(org_id, []).append(code)
    for org_id, missed in codes.items():
        _notify_akm(org_id, "deadline_missed", "Hisobot muddati o'tdi", f"{campaign.title}: {', '.join(missed)} yuborilmadi — 0 ball")


def on_reminded(campaign: Campaign, org_ids: list[int]) -> bool:
    """Eslatma: har bir tashkilotga `reminder` (tashkilotning amaldagi muddati bilan). Qaytaradi: yozildimi."""
    from . import coverage

    for org_id in org_ids:
        deadline = coverage.effective_deadline(campaign, org_id)
        _notify_akm(org_id, "reminder", "Eslatma: hisobotni topshiring", f"{campaign.title} — muddat {_local(deadline)}")
    return bool(org_ids)


def remaining_org_ids(campaign: Campaign, org_ids: list[int]) -> list[int]:
    """Berilgan tashkilotlardan ishi qolganlari — shu e'londa kamida bitta `not_started` / `draft` / `returned` hisoboti
    borlari, berilgan tartibda."""
    from apps.submissions.models import EDITABLE, Submission

    wanted = list(org_ids)
    pending = set(
        Submission.objects.filter(campaign=campaign, organization_id__in=wanted, status__in=EDITABLE).values_list(
            "organization_id", flat=True
        )
    )
    return [org_id for org_id in wanted if org_id in pending]


def report_rows(campaign: Campaign) -> list[tuple[int, int, str]]:
    """E'londagi barcha hisobotlar: (tashkilot id, shakl id, holat). E'lonning qotgan qamrovi va holat sonlari shundan
    olinadi (`coverage.current`)."""
    from apps.submissions.models import Submission

    return list(Submission.objects.filter(campaign=campaign).order_by("pk").values_list("organization_id", "template_id", "status"))
