"""Django admin uchun umumiy asoslar (docs/admin-spec.md).

Loyiha egasining talabi (2026-11-23): admin'da HAMMA jadval uchun to'liq CRUD — ro'yxat, ko'rish, qo'shish, tahrirlash,
o'chirish. Model darajasidagi himoyalar (e'lon qilingan e'lon / shakl o'zgarmasligi, hisobotlar o'chirilmasligi …) API va
sayt uchun o'z kuchida; admin ularni ataylab chetlab o'tadi:
  • saqlash — `models.Model.save` (modelning `save` dagi tekshiruvlarisiz);
  • o'chirish — Django `Collector` (modelning `delete` siz). PROTECT bog'lanishlar baribir hisobga olinadi: o'chirilayotgan
    obyektga boshqa yozuvlar bog'langan bo'lsa, admin ularni ko'rsatadi va o'chirmaydi (avval o'shalarni o'chirish kerak).
Har bir admin amali audit jurnaliga yoziladi (`admin.add`, `admin.change`, `admin.delete`). Audit jurnalining o'zi — faqat o'qish.
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.contrib import admin, messages
from django.db import models, router, transaction
from django.db.models.deletion import Collector
from django.http import HttpRequest

from . import audit


def _plain(value: Any) -> Any:
    if isinstance(value, models.Model):
        return value.pk
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (str, int, float, bool, type(None), list, dict)):
        return value
    return str(value)


def raw_save(obj: models.Model) -> None:
    """Modelning o'z `save` tekshiruvlarisiz saqlaydi (optimistik qulf versiyasi oshiriladi)."""
    if obj.pk is not None and hasattr(obj, "version"):
        obj.version = (obj.version or 0) + 1  # type: ignore[attr-defined]
    models.Model.save(obj)


def raw_delete(objs: list[models.Model]) -> dict[str, int]:
    """Modelning o'z `delete` tekshiruvlarisiz o'chiradi (Collector: CASCADE bog'lanishlar ham; PROTECT bo'lsa — xato)."""
    if not objs:
        return {}
    collector = Collector(using=router.db_for_write(type(objs[0])))
    collector.collect(objs)
    _, counts = collector.delete()
    return counts


class FullAdmin(admin.ModelAdmin):
    """To'liq CRUD + audit. Model himoyalari admin'da chetlab o'tiladi (modul izohiga qarang)."""

    list_per_page = 50

    def save_model(self, request: HttpRequest, obj: Any, form: Any, change: bool) -> None:
        with transaction.atomic():
            before: dict[str, Any] = {}
            changed = list(getattr(form, "changed_data", []) or [])
            if change and changed:
                old = type(obj)._base_manager.filter(pk=obj.pk).first()
                before = {f: _plain(getattr(old, f, None)) for f in changed} if old is not None else {}
            raw_save(obj)
            audit.record(
                "admin.change" if change else "admin.add",
                request=request,
                obj=obj,
                before=before or None,
                after={f: _plain(getattr(obj, f, None)) for f in changed} or None,
            )

    def _delete(self, request: HttpRequest, objs: list[Any]) -> None:
        with transaction.atomic():
            described = [{"id": o.pk, "text": str(o)[:200]} for o in objs]
            counts = raw_delete(objs)
            audit.record(
                "admin.delete",
                request=request,
                object_type=self.model._meta.label_lower,
                before=described,
                after=counts,
            )

    def delete_model(self, request: HttpRequest, obj: Any) -> None:
        self._delete(request, [obj])

    def delete_queryset(self, request: HttpRequest, queryset: Any) -> None:
        self._delete(request, list(queryset))


class ReadOnlyAdmin(admin.ModelAdmin):
    """Faqat ko'rish (audit jurnali uchun): qo'shish, o'zgartirish, o'chirish yo'q."""

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


def auto_admin(model: type[models.Model]) -> type[FullAdmin]:
    """Model maydonlaridan ro'yxat ustunlari, qidiruv va filtrlar bilan FullAdmin."""
    fields = [f for f in model._meta.concrete_fields if not isinstance(f, (models.JSONField, models.TextField))]
    shown = tuple(f.name for f in fields[:8])
    searchable = tuple(f.name for f in fields if isinstance(f, (models.CharField, models.SlugField)))[:5]
    filters = tuple(f.name for f in fields if (getattr(f, "choices", None) and not f.primary_key) or isinstance(f, models.BooleanField))[:4]
    related = tuple(f.name for f in fields if f.is_relation)[:4]
    attrs = {
        "list_display": shown,
        "search_fields": searchable,
        "list_filter": filters,
        "list_select_related": related,
        "ordering": ("-pk",),
    }
    return type(f"{model.__name__}AutoAdmin", (FullAdmin,), attrs)


def register_rest(app_label: str) -> None:
    """Ilovaning hali ro'yxatdan o'tmagan barcha modellarini FullAdmin bilan ro'yxatdan o'tkazadi."""
    for model in apps.get_app_config(app_label).get_models():
        if model._meta.auto_created or admin.site.is_registered(model):
            continue
        admin.site.register(model, auto_admin(model))


def report(modeladmin: admin.ModelAdmin, request: HttpRequest, done: list[str], failed: list[str], verb: str) -> None:
    """Ommaviy amal natijasi: nechtasi bajarildi, nechtasi va nima sababdan rad etildi."""
    if done:
        modeladmin.message_user(request, f"{verb}: {len(done)} ta — {', '.join(done)}", messages.SUCCESS)
    for item in failed:
        modeladmin.message_user(request, item, messages.ERROR)


def error_text(exc: BaseException) -> str:
    """DRF / servis xatosidan o'qiladigan o'zbekcha matn."""
    detail = getattr(exc, "detail", None)
    if isinstance(detail, dict):
        parts: list[str] = []
        for value in detail.values():
            parts.extend(str(v) for v in (value if isinstance(value, list) else [value]))
        return "; ".join(parts) or str(exc)
    if isinstance(detail, list):
        return "; ".join(str(v) for v in detail)
    return str(detail if detail is not None else exc)
