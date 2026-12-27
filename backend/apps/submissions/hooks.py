"""Hisobot amallaridan bildirishnomalarga — YAGONA ulanish joyi. `transitions.py` / `services.py` bu funksiyalarni amal
tranzaksiyasi ICHIDA, yozuvlar saqlangandan keyin, modul orqali chaqiradi (`hooks.on_submitted(...)`): ilgak xato bersa —
butun amal bekor bo'ladi (reja 4.7: «bildirishnoma uni keltirib chiqargan amal bilan bitta tranzaksiyada»).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .models import Justification, Submission


def _shown(submission: Submission) -> Any:
    """Ko'rsatiladigan ball: qotirilgan ball − qaytarilganlik jarimasi (jarima e'lon balida ayriladi; bu faqat xabar uchun)."""
    from apps.engine_api.services import clean

    settings = submission.campaign.scoring_snapshot or {}
    penalty = (settings.get("returnedForRevision") or {}).get("penalty") or 0
    return clean(max(0, (submission.frozen_score or 0) - submission.return_count * penalty))


def _notify(**fields: Any) -> None:
    from apps.notifications.services import notify

    notify(**fields)


def on_submitted(submission: Submission, resubmitted: bool) -> None:
    """Hisobot yuborildi → boshqaruvchiga `report_received`."""
    _notify(
        role="manager",
        kind="report_received",
        title="Tuzatilgan hisobot qayta yuborildi" if submission.return_count else "Yangi hisobot keldi",
        body=f"{submission.organization.short_name} — {submission.template.title} ({_shown(submission)} ball)",
        href=f"/manager/review/{submission.pk}",
    )


def on_justified(submission: Submission, justification: Justification) -> None:
    """Yuborilgan hisobotga asoslash yozildi → boshqaruvchiga `justification_received`."""
    _notify(
        role="manager",
        kind="justification_received",
        title="Asoslash izohi keldi",
        body=f"{submission.organization.short_name} — {justification.rule_id}: {justification.text[:80]}",
        href=f"/manager/review/{submission.pk}",
    )


def on_returned(submission: Submission, reason: str) -> None:
    """Hisobot qaytarildi → AKMga `report_returned`."""
    _notify(
        role="akm",
        org_id=submission.organization_id,
        kind="report_returned",
        title=f"Hisobot qaytarildi: {submission.template.title}",
        body=reason,
        href=f"/akm/reports/{submission.pk}",
    )


def on_accepted(submission: Submission) -> None:
    """Hisobot qabul qilindi → AKMga `report_accepted`."""
    _notify(
        role="akm",
        org_id=submission.organization_id,
        kind="report_accepted",
        title=f"Hisobot qabul qilindi: {submission.template.title}",
        body="Ma'lumotlar tasdiqlandi",  # ball AKMga ko'rsatilmaydi
        href=f"/akm/reports/{submission.pk}",
    )


def on_justification_decided(submission: Submission, justification: Justification) -> None:
    """Asoslash bo'yicha qaror → AKMga `justification_decided`."""
    accepted = justification.status == "accepted"
    _notify(
        role="akm",
        org_id=submission.organization_id,
        kind="justification_decided",
        title="Izohingiz qabul qilindi" if accepted else "Izohingiz rad etildi",
        body=f"{justification.rule_id}: {'asoslash qabul qilindi' if accepted else justification.decision_note}",
        href=f"/akm/reports/{submission.pk}",
    )
