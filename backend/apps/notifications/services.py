"""Bildirishnoma yozish va o'qish. `notify()` — yozishning YAGONA yo'li: chaqiruvchining tranzaksiyasida yoziladi
(amal bekor bo'lsa, xabar ham yo'q)."""

from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone

from apps.campaigns import coverage
from apps.campaigns.models import Campaign, CampaignStatus
from apps.core.models import Role

from .models import Notification, NotificationRead


def notify(
    *, role: str, kind: str, title: str, body: str = "", href: str = "", org_id: Any = None, user: Any = None, dedup_key: str | None = None
) -> Notification | None:
    """Bildirishnoma yozadi. `dedup_key` berilgan va shunday yozuv bor bo'lsa — hech narsa yozilmaydi (None)."""
    fields = {"role": role, "kind": kind, "title": title[:300], "body": body, "href": href[:300], "organization_id": org_id, "user": user}
    if dedup_key is None:
        return Notification.objects.create(**fields)
    if Notification.objects.filter(dedup_key=dedup_key).exists():
        return None
    try:
        with transaction.atomic():
            return Notification.objects.create(dedup_key=dedup_key, **fields)
    except IntegrityError:  # parallel jarayon bir vaqtda yozgan
        return None


def visible(user: Any, role: str) -> QuerySet[Notification]:
    """Foydalanuvchiga tegishli bildirishnomalar: o'z roli bo'yicha; AKM uchun — umumiy yoki o'z tashkilotiga."""
    rows = Notification.objects.filter(role=role).filter(Q(user__isnull=True) | Q(user=user))
    if role == Role.AKM:
        rows = rows.filter(Q(organization__isnull=True) | Q(organization_id=getattr(user, "organization_id", None)))
    read = NotificationRead.objects.filter(notification=OuterRef("pk"), user=user)
    return rows.annotate(is_read=Exists(read))


def _body(n: Any) -> str:
    """AKMga ball ko'rsatilmaydi: 2026-12-27 gacha yozilgan xabarlardagi ball ham (yozuvning o'zi o'zgartirilmaydi)."""
    if n.role == Role.AKM and n.kind == "report_accepted" and n.body.startswith("Yakuniy ball"):
        return "Ma'lumotlar tasdiqlandi"
    if n.role == Role.AKM and n.kind == "justification_decided":
        return str(n.body).replace("ball qaytarildi", "asoslash qabul qilindi")
    return str(n.body)


def payload(n: Any) -> dict[str, Any]:
    return {
        "id": n.pk,
        "kind": n.kind,
        "title": n.title,
        "body": _body(n),
        "href": n.href,
        "orgId": n.organization_id,
        "at": timezone.localtime(n.created_at).isoformat(),
        "read": bool(getattr(n, "is_read", False)),
    }


def mark_read(user: Any, role: str, ids: list[int] | None = None) -> int:
    """O'qildi deb belgilaydi (faqat o'ziga tegishlilarini). `ids` berilmasa — hammasini."""
    rows = visible(user, role).filter(is_read=False)
    if ids is not None:
        rows = rows.filter(pk__in=ids)
    fresh = [NotificationRead(notification_id=pk, user=user) for pk in rows.values_list("pk", flat=True)]
    NotificationRead.objects.bulk_create(fresh, ignore_conflicts=True)
    return len(fresh)


def local(value: Any) -> str:
    return timezone.localtime(value).strftime("%d.%m.%Y %H:%M")


# ───────────── rejali ish: muddat eslatmalari ─────────────


def send_deadline_reminders(now: Any = None) -> int:
    """Faol e'lonlar bo'yicha ishi qolgan tashkilotlarga «Muddatga N kun qoldi» eslatmasi (e'londagi `reminders` kunlari).
    Har bir (e'lon, tashkilot, kun) uchun bir marta — `dedup_key`. Idempotent: qayta ishga tushsa hech narsa takrorlanmaydi."""
    from apps.submissions.models import EDITABLE, Submission

    now = now or timezone.now()
    sent = 0
    for campaign in Campaign.objects.filter(status=CampaignStatus.PUBLISHED, opens_at__lte=now):
        days = sorted(campaign.reminders or [])
        if not days:
            continue
        individual = coverage.individual_deadlines(campaign)
        pending = set(Submission.objects.filter(campaign=campaign, status__in=EDITABLE).values_list("organization_id", flat=True))
        for org_id in pending:
            deadline = max(campaign.deadline, individual.get(org_id, campaign.deadline))
            left = (deadline - now).total_seconds()
            if left <= 0:
                continue
            due = next((d for d in days if left <= d * 86400), None)  # eng yaqin kelgan eslatma
            if due is None:
                continue
            with transaction.atomic():
                created = notify(
                    role="akm",
                    org_id=org_id,
                    kind="deadline_soon",
                    title=f"Muddatga {due} kun qoldi",
                    body=f"{campaign.title}: hisobotlarni {local(deadline)} gacha yuboring.",
                    href="/akm/reports",
                    dedup_key=f"rem-{campaign.pk}-{org_id}-{due}",
                )
            sent += 1 if created else 0
    return sent
