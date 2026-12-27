"""Django admin — tashkilotlar, hududlar va bog'liq jadvallar: to'liq CRUD + «Arxivlash» / «Faollashtirish». docs/admin-spec.md.

O'chirish: tashkilotga boshqa yozuvlar (foydalanuvchilar, hisobotlar …) bog'langan bo'lsa, admin ularni ko'rsatadi va
o'chirmaydi — avval o'shalarni o'chirish yoki arxivlash kerak. Har bir amal audit jurnaliga yoziladi."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpRequest

from apps.core.admin_base import FullAdmin, error_text, register_rest, report

from . import services
from .models import Organization, OrgStatus, Region


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = "__all__"

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        level, type_ = cleaned.get("level"), cleaned.get("type")
        if level and type_:
            try:
                services.check_type(level, type_)
            except Exception as e:
                raise ValidationError({"type": error_text(e)}) from None
        return cleaned


@admin.register(Organization)
class OrganizationAdmin(FullAdmin):
    form = OrganizationForm
    list_display = ("code", "short_name", "sigla", "type", "level", "region", "status")
    list_filter = ("level", "status", "region")
    search_fields = ("name", "short_name", "code", "sigla")
    ordering = ("region__position", "level", "short_name")
    list_select_related = ("region",)
    readonly_fields = ("created_at", "updated_at", "version")
    actions = ("archive", "activate")

    def _set_status(self, request: HttpRequest, queryset: Any, status: str, verb: str) -> None:
        done: list[str] = []
        failed: list[str] = []
        for org in queryset.order_by("level"):
            try:
                with transaction.atomic():
                    services.set_status(request, org.pk, status)  # type: ignore[arg-type]
                done.append(org.short_name)
            except Exception as e:
                failed.append(f"{org.short_name}: {error_text(e)}")
        report(self, request, done, failed, verb)

    @admin.action(description="Arxivlash")
    def archive(self, request: HttpRequest, queryset: Any) -> None:
        self._set_status(request, queryset, str(OrgStatus.ARCHIVED), "Arxivlandi")

    @admin.action(description="Faollashtirish")
    def activate(self, request: HttpRequest, queryset: Any) -> None:
        self._set_status(request, queryset, str(OrgStatus.ACTIVE), "Faollashtirildi")


@admin.register(Region)
class RegionAdmin(FullAdmin):
    list_display = ("code", "name", "short_name", "population", "position")
    search_fields = ("name", "short_name", "code")
    ordering = ("position",)


register_rest("organizations")
