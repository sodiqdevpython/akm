"""Django admin — hisobotlar va ularga bog'liq yozuvlar: to'liq CRUD. docs/admin-spec.md.

Hisobotni o'chirish uning yuborish nusxalari, tarixi, izohlari, fayl yozuvlari va asoslashlarini ham o'chiradi
(`purge.purge_submissions`); audit — `admin.delete`."""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.db import transaction
from django.http import HttpRequest

from apps.core import audit
from apps.core.admin_base import FullAdmin, register_rest

from .models import Submission
from .purge import purge_submissions


@admin.register(Submission)
class SubmissionAdmin(FullAdmin):
    list_display = ("id", "campaign", "organization", "template", "status", "frozen_score", "late_days", "submitted_at", "accepted_at")
    list_filter = ("status", "campaign", "region")
    search_fields = ("organization__name", "organization__short_name", "organization__code", "template__code")
    list_select_related = ("campaign", "organization", "template")
    ordering = ("-id",)

    def get_deleted_objects(self, objs: Any, request: HttpRequest) -> Any:
        items = [f"{s} (barcha nusxalari, tarixi, izohlari, fayllari bilan)" for s in objs]
        return items, {"hisobotlar": len(items)}, set(), []

    def _purge(self, request: HttpRequest, objs: list[Submission]) -> None:
        with transaction.atomic():
            described = [{"id": s.pk, "text": str(s)[:200]} for s in objs]
            deleted = purge_submissions([s.pk for s in objs])
            audit.record("admin.delete", request=request, object_type=Submission._meta.label_lower, before=described, after=deleted)

    def delete_model(self, request: HttpRequest, obj: Submission) -> None:
        self._purge(request, [obj])

    def delete_queryset(self, request: HttpRequest, queryset: Any) -> None:
        self._purge(request, list(queryset))


register_rest("submissions")
