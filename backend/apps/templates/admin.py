"""Django admin — hisobot shakllari va ball sozlamalari: to'liq CRUD. docs/admin-spec.md."""

from __future__ import annotations

from django.contrib import admin

from apps.core.admin_base import FullAdmin, register_rest

from .models import Template


@admin.register(Template)
class TemplateAdmin(FullAdmin):
    list_display = ("code", "title", "number", "status", "kind", "periodicity", "updated_at")
    list_filter = ("status", "kind", "periodicity")
    search_fields = ("code", "title")
    ordering = ("code", "-number")


register_rest("report_templates")
