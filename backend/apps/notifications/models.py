"""Bildirishnomalar (reja 4.7). Faqat tizim ichida — e-pochta / SMS / Telegram yo'q.

Kimga: `role` (akm / manager / leader) + ixtiyoriy `organization` (AKM uchun: bo'sh — barcha AKMlarga) + ixtiyoriy `user`.
«O'qildi» belgisi har bir foydalanuvchi uchun alohida (`NotificationRead`) — bitta AKM o'qisa, boshqalarga o'qilgan bo'lib
qolmaydi. `dedup_key` unikal: bitta eslatma (e'lon, tashkilot, kun) ikki marta yozilmaydi (25-invariant).
"""

from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.core.models import Role


class Kind(models.TextChoices):
    CAMPAIGN_PUBLISHED = "campaign_published", "Yangi e'lon"
    DEADLINE_SOON = "deadline_soon", "Muddat yaqin"
    DEADLINE_MISSED = "deadline_missed", "Muddat o'tdi"
    REMINDER = "reminder", "Eslatma"
    REPORT_RECEIVED = "report_received", "Hisobot keldi"
    REPORT_RETURNED = "report_returned", "Hisobot qaytarildi"
    REPORT_ACCEPTED = "report_accepted", "Hisobot qabul qilindi"
    JUSTIFICATION_RECEIVED = "justification_received", "Asoslash keldi"
    JUSTIFICATION_DECIDED = "justification_decided", "Asoslash bo'yicha qaror"
    PROFILE_APPROVED = "profile_approved", "Profil o'zgarishi"
    MODERATION_REQUEST = "moderation_request", "Moderatsiya so'rovi"


class Notification(models.Model):
    role = models.CharField("kimga (rol)", max_length=16, choices=Role.choices)
    organization = models.ForeignKey(
        "organizations.Organization", verbose_name="tashkilot", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="foydalanuvchi", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    kind = models.CharField("turi", max_length=32, choices=Kind.choices)
    title = models.CharField("sarlavha", max_length=300)
    body = models.TextField("matn", blank=True)
    href = models.CharField("havola", max_length=300, blank=True)
    dedup_key = models.CharField("takrorlanmaslik kaliti", max_length=200, null=True, blank=True, unique=True)
    created_at = models.DateTimeField("qachon", auto_now_add=True, editable=False)

    class Meta:
        verbose_name = "bildirishnoma"
        verbose_name_plural = "bildirishnomalar"
        ordering = ["-id"]
        indexes = [models.Index(fields=["role", "organization", "-id"], name="notification_target_idx")]

    def __str__(self) -> str:
        return f"{self.kind}: {self.title}"


class NotificationRead(models.Model):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    read_at = models.DateTimeField(auto_now_add=True, editable=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["notification", "user"], name="notification_read_once")]
