"""Xodimlar moduli admin'i: barcha jadvallar uchun to'liq CRUD (lavozimlar ro'yxatini ham shu yerdan boshqarish mumkin)."""

from __future__ import annotations

from django.contrib import admin

from apps.core.admin_base import FullAdmin, register_rest

from .models import Department, DepartmentPosition, Position


@admin.register(Position)
class PositionAdmin(FullAdmin):
    list_display = ("name", "is_management", "is_active", "position")
    list_filter = ("is_management", "is_active")
    list_editable = ("is_management", "is_active", "position")
    search_fields = ("name",)


@admin.register(Department)
class DepartmentAdmin(FullAdmin):
    list_display = ("name", "level", "parent", "position", "is_active")
    list_filter = ("level", "is_active")
    list_editable = ("position", "is_active")
    search_fields = ("name",)


@admin.register(DepartmentPosition)
class DepartmentPositionAdmin(FullAdmin):
    """Bo'limda tanlanadigan lavozimlar: qo'shish, tartibi, olib tashlash (xodim yozuvlari o'zgarmaydi)."""

    list_display = ("department", "position", "order")
    list_filter = ("department__level", "department")
    list_editable = ("order",)
    search_fields = ("department__name", "position__name")
    autocomplete_fields = ("department", "position")


register_rest("staff")
