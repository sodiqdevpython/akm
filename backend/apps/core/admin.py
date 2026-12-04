"""Django admin (`/admin/`) — `core`: tizim sozlamalari, foydalanuvchilar, audit jurnali (docs/admin-spec.md).

Kirish: boshqaruvchi roli (`User.is_staff`). Har bir o'zgarish audit jurnaliga yoziladi — o'zgarish bilan bitta tranzaksiyada.
Boshqa modullarning admin'i — o'z `admin.py` ida (organizations, templates, campaigns, submissions, notifications)."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.urls import reverse

from . import audit, system_settings, throttling
from .admin_base import ReadOnlyAdmin, register_rest
from .models import AuditLog, Role, SystemSettings, User, normalize_login
from .net import client_ip


class ThrottledAdminLoginForm(AdminAuthenticationForm):
    """Admin kirish sahifasi ham `/api/auth/login` dagi urinishlar cheklovidan o'tadi (login va IP bo'yicha)."""

    def clean(self) -> dict[str, Any]:
        login = normalize_login(str(self.data.get("username") or ""))
        ip = client_ip(self.request) if self.request is not None else None
        wait = throttling.blocked_seconds(login, ip)
        if wait:
            raise ValidationError(f"Urinishlar juda ko'p. {wait} soniyadan keyin qayta urinib ko'ring.", code="throttled")
        try:
            return super().clean()
        except ValidationError:
            throttling.record_failure(login, ip)
            raise


admin.site.login_form = ThrottledAdminLoginForm
# `django.contrib.auth` o'zi qo'shadigan «Groups» — bizda guruh va ruxsatlar jadvali ishlatilmaydi (rollar — `User.roles`)
if admin.site.is_registered(Group):
    admin.site.unregister(Group)
admin.site.site_header = "AKM MONITORING — boshqaruv"
admin.site.site_title = "AKM MONITORING"
admin.site.index_title = "Boshqaruv"

FIELDS = ("validation_enabled",)


@admin.register(SystemSettings)
class SystemSettingsAdmin(admin.ModelAdmin):
    fields = ("validation_enabled", "updated_at", "updated_by")
    readonly_fields = ("updated_at", "updated_by")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False  # bitta yozuv — `system_settings.row()` o'zi yaratadi

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def changelist_view(self, request: HttpRequest, extra_context: Any = None) -> HttpResponse:
        """Ro'yxat o'rniga to'g'ridan-to'g'ri yagona yozuvning sahifasi."""
        obj = system_settings.row()
        return HttpResponseRedirect(reverse("admin:core_systemsettings_change", args=[obj.pk]))

    def save_model(self, request: HttpRequest, obj: SystemSettings, form: Any, change: bool) -> None:
        with transaction.atomic():
            old = SystemSettings.objects.select_for_update().filter(pk=obj.pk).first()
            before = {name: getattr(old, name) for name in FIELDS} if old is not None else {}
            after = {name: getattr(obj, name) for name in FIELDS}
            obj.updated_by = request.user  # type: ignore[assignment]
            super().save_model(request, obj, form, change)
            if before != after:
                audit.record("settings.system_update", request=request, obj=obj, before=before, after=after)


# ───────────── foydalanuvchilar ─────────────

ROLE_CHOICES = Role.choices


def _check_roles(cleaned: dict[str, Any]) -> list[str]:
    roles = [r for r in Role.values if r in (cleaned.get("roles") or [])]
    if not roles:
        raise ValidationError({"roles": "Kamida bitta rol tanlang"})
    if Role.AKM in roles and not cleaned.get("organization"):
        raise ValidationError({"organization": "AKM roli uchun tashkilot majburiy"})
    return roles


class UserAddForm(forms.ModelForm):
    roles = forms.MultipleChoiceField(label="Rollar", choices=ROLE_CHOICES, widget=forms.CheckboxSelectMultiple)
    password1 = forms.CharField(label="Parol", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Parol (takror)", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    class Meta:
        model = User
        fields = ("login", "full_name", "position", "phone", "organization")

    def clean_login(self) -> str:
        login = normalize_login(self.cleaned_data.get("login") or "")
        if User.objects.filter(login=login).exists():
            raise ValidationError(f"«{login}» loginli foydalanuvchi allaqachon mavjud")
        return login

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        cleaned["roles"] = _check_roles(cleaned)
        p1, p2 = cleaned.get("password1") or "", cleaned.get("password2") or ""
        if not p1:
            raise ValidationError({"password1": "Parol bo'sh bo'lishi mumkin emas"})
        if p1 != p2:
            raise ValidationError({"password2": "Parollar mos kelmadi"})
        probe = User(login=cleaned.get("login") or "", full_name=cleaned.get("full_name") or "", roles=cleaned["roles"])
        try:
            validate_password(p1, probe)
        except ValidationError as e:
            raise ValidationError({"password1": e.messages}) from None
        return cleaned

    def save(self, commit: bool = True) -> User:
        user: User = super().save(commit=False)
        user.roles = self.cleaned_data["roles"]
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class UserEditForm(forms.ModelForm):
    roles = forms.MultipleChoiceField(label="Rollar", choices=ROLE_CHOICES, widget=forms.CheckboxSelectMultiple)
    password = ReadOnlyPasswordHashField(label="Parol")

    class Meta:
        model = User
        fields = ("full_name", "position", "phone", "roles", "organization", "is_active")

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        cleaned["roles"] = _check_roles(cleaned)
        return cleaned

    def save(self, commit: bool = True) -> User:
        user: User = super().save(commit=False)
        user.roles = self.cleaned_data["roles"]
        if commit:
            user.save()
        return user


def _user_state(user: User) -> dict[str, Any]:
    return {
        "fullName": user.full_name,
        "position": user.position,
        "phone": user.phone,
        "roles": list(user.roles or []),
        "orgId": user.organization_id,
        "isActive": user.is_active,
    }


class RoleFilter(admin.SimpleListFilter):
    title = "rol"
    parameter_name = "rol"

    def lookups(self, request: HttpRequest, model_admin: Any) -> Any:
        return ROLE_CHOICES

    def queryset(self, request: HttpRequest, queryset: Any) -> Any:
        return queryset.filter(roles__contains=[self.value()]) if self.value() else queryset


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    """Foydalanuvchilar: qo'shish, tahrirlash, parolni almashtirish, faolsizlantirish, o'chirish (bog'liq yozuvi bo'lmasa)."""

    form = UserEditForm
    add_form = UserAddForm
    fieldsets = (
        (None, {"fields": ("login", "password")}),
        ("Ma'lumotlar", {"fields": ("full_name", "position", "phone")}),
        ("Kirish huquqi", {"fields": ("roles", "organization", "is_active")}),
        ("Vaqtlar", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("login", "full_name", "position", "phone", "roles", "organization", "password1", "password2"),
            },
        ),
    )
    readonly_fields = ("login", "last_login", "created_at", "updated_at")
    list_display = ("login", "full_name", "roles_display", "organization", "is_active", "last_login")
    list_filter = ("is_active", RoleFilter)
    search_fields = ("login", "full_name")
    ordering = ("login",)
    filter_horizontal = ()
    autocomplete_fields = ("organization",)
    list_select_related = ("organization",)

    @admin.display(description="rollar")
    def roles_display(self, obj: User) -> str:
        labels = dict(ROLE_CHOICES)
        return ", ".join(str(labels.get(r, r)) for r in (obj.roles or []))

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        return self.readonly_fields if obj is not None else ()

    def save_model(self, request: HttpRequest, obj: User, form: Any, change: bool) -> None:
        with transaction.atomic():
            if not change:
                super().save_model(request, obj, form, change)
                audit.record(
                    "user.create",
                    request=request,
                    obj=obj,
                    after={
                        "login": obj.login,
                        "fullName": obj.full_name,
                        "position": obj.position,
                        "phone": obj.phone,
                        "roles": obj.roles,
                        "orgId": obj.organization_id,
                    },
                )
                return
            old = User.objects.select_for_update().get(pk=obj.pk)
            before_all, after_all = _user_state(old), _user_state(obj)
            changed = [k for k in after_all if before_all[k] != after_all[k]]
            super().save_model(request, obj, form, change)
            if changed:
                audit.record(
                    "user.update",
                    request=request,
                    obj=obj,
                    before={k: before_all[k] for k in changed},
                    after={k: after_all[k] for k in changed},
                )

    def user_change_password(self, request: HttpRequest, id: str, form_url: str = "") -> HttpResponse:
        response = super().user_change_password(request, id, form_url)
        if request.method == "POST" and response.status_code == 302:
            audit.record("user.password_change", request=request, obj=User.objects.filter(pk=id).first())
        return response


# ───────────── audit jurnali (faqat o'qish) ─────────────


@admin.register(AuditLog)
class AuditLogAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "actor", "role", "action", "object_type", "object_id", "ip")
    list_filter = ("action", "role", "object_type")
    search_fields = ("action", "object_type", "object_id", "actor__login")
    list_select_related = ("actor",)
    date_hierarchy = "created_at"


register_rest("core")
