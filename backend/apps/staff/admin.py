"""Xodimlar moduli admin'i: barcha jadvallar uchun to'liq CRUD (lavozimlar ro'yxatini ham shu yerdan boshqarish mumkin)."""

from __future__ import annotations

from django.contrib import admin

from apps.core.admin_base import FullAdmin, register_rest

from .models import Position


@admin.register(Position)
class PositionAdmin(FullAdmin):
    list_display = ("name", "is_management", "is_active", "position")
    list_filter = ("is_management", "is_active")
    list_editable = ("is_management", "is_active", "position")
    search_fields = ("name",)


register_rest("staff")
