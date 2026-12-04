"""Django admin — bildirishnomalar: to'liq CRUD. docs/admin-spec.md."""

from __future__ import annotations

from django.contrib import admin

from apps.core.admin_base import FullAdmin, register_rest

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(FullAdmin):
    list_display = ("created_at", "kind", "role", "organization", "user", "title")
    list_filter = ("kind", "role")
    search_fields = ("title", "body")
    list_select_related = ("organization", "user")
    ordering = ("-id",)


register_rest("notifications")
