"""`core` modellari: umumiy abstrakt model, foydalanuvchi, audit jurnali, kirish urinishlari.

Reja: frontend/docs/DRF-BACKEND-REJA.md, 4.0-bo'lim.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.postgres.fields import ArrayField
from django.core.serializers.json import DjangoJSONEncoder
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from .exceptions import VersionConflict

# ───────────── umumiy abstrakt model ─────────────


class BaseModel(models.Model):
    """Barcha asosiy jadvallar uchun: yaratilgan/o'zgartirilgan vaqt va optimistik qulf versiyasi.

    `version` har saqlashda 1 ga oshadi. Mijozdan kelgan o'zgarish `save_versioned(expected_version=…)` orqali
    saqlanadi: bazadagi versiya boshqa bo'lsa — `VersionConflict` (HTTP 409), hech kimning ma'lumoti jim
    yo'qolmaydi (26-invariant)."""

    created_at = models.DateTimeField("yaratilgan", auto_now_add=True, editable=False)
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True, editable=False)
    version = models.PositiveIntegerField("versiya", default=1, editable=False)

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        update_fields = kwargs.get("update_fields")
        # update_fields=[] — Django'da "hech narsa saqlanmaydi" degani; unda versiya ham o'zgarmaydi
        if not self._state.adding and (update_fields is None or len(update_fields) > 0):
            self.version = (self.version or 0) + 1
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "version", "updated_at"}
        super().save(*args, **kwargs)

    def save_versioned(self, *, expected_version: int, update_fields: Iterable[str]) -> None:
        """Faqat bazadagi versiya `expected_version` bo'lsa saqlaydi (bitta shartli UPDATE), aks holda 409.

        `update_fields` — o'zgargan maydonlar; `version` va `updated_at` o'zi yangilanadi."""
        now = timezone.now()
        values: dict[str, Any] = {name: getattr(self, name) for name in update_fields}
        values.update(version=expected_version + 1, updated_at=now)
        updated = type(self)._base_manager.filter(pk=self.pk, version=expected_version).update(**values)
        if not updated:
            raise VersionConflict()
        self.version = expected_version + 1
        self.updated_at = now


# ───────────── foydalanuvchi ─────────────


class Role(models.TextChoices):
    """Texnik rollar. Tuman va viloyat AKM — bitta rol (`akm`); farqi tashkilot darajasida (qamrov: `scope_for`)."""

    AKM = "akm", "AKM"
    MANAGER = "manager", "Boshqaruvchi"
    LEADER = "leader", "Rahbar"


def normalize_login(login: str) -> str:
    return (login or "").strip().lower()


def normalize_roles(roles: Iterable[str] | None) -> list[str]:
    """Takrorlarsiz, doimiy tartibda. Noma'lum rol — ValueError."""
    given = list(roles or [])
    unknown = [r for r in given if r not in Role.values]
    if unknown:
        raise ValueError(f"Noma'lum rol: {', '.join(map(repr, unknown))}. Mumkin: {', '.join(Role.values)}")
    return [r for r in Role.values if r in given]


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, login: str, password: str | None = None, **extra: Any) -> User:
        login = normalize_login(login)
        if not login:
            raise ValueError("Login bo'sh bo'lishi mumkin emas")
        extra["roles"] = normalize_roles(extra.get("roles"))
        user = self.model(login=login, **extra)
        user.set_password(password)  # None → kirib bo'lmaydigan parol
        user.save(using=self._db)
        return user

    def create_superuser(self, login: str, password: str | None = None, **extra: Any) -> User:
        """`manage.py createsuperuser` uchun: boshqaruvchi yaratadi (alohida «superuser» tushunchasi yo'q)."""
        extra.setdefault("roles", [str(Role.MANAGER)])
        return self.create_user(login, password, **extra)

    def get_by_natural_key(self, login: str | None) -> User:
        return self.get(login=normalize_login(login or ""))


class User(AbstractBaseUser, BaseModel):
    """Tizim foydalanuvchisi. Kirish — login va parol (argon2).

    `organization` — AKM foydalanuvchining tashkiloti (boshqaruvchi va rahbarda bo'sh). Qamrov (`scope_for`) tashkilotni
    shu yerdan o'qiydi: tashkilotsiz AKM hech narsani ko'rmaydi.
    O'chirilmaydi: ishdan ketgan foydalanuvchi `is_active=False` qilinadi."""

    login = models.CharField(
        "login",
        max_length=64,
        unique=True,
        validators=[RegexValidator(r"^[a-z0-9][a-z0-9._-]{2,63}$", "Login 3–64 belgi: lotin harflari, raqam, nuqta, chiziqcha")],
    )
    full_name = models.CharField("F.I.Sh.", max_length=200)
    position = models.CharField("lavozim", max_length=200, blank=True)
    phone = models.CharField("telefon", max_length=32, blank=True)
    roles = ArrayField(models.CharField(max_length=16, choices=Role.choices), verbose_name="rollar", default=list, blank=True)
    organization = models.ForeignKey(
        "organizations.Organization",
        verbose_name="tashkilot",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="users",
        help_text="AKM foydalanuvchining tashkiloti (boshqaruvchi va rahbarda bo'sh)",
    )
    external_id = models.CharField(
        "tashqi identifikator",
        max_length=128,
        null=True,
        blank=True,
        unique=True,
        help_text="OneID identifikatori (hozircha ishlatilmaydi)",
    )
    is_active = models.BooleanField("faol", default=True)

    objects = UserManager()

    USERNAME_FIELD = "login"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        verbose_name = "foydalanuvchi"
        verbose_name_plural = "foydalanuvchilar"
        constraints = [
            models.CheckConstraint(condition=models.Q(login=Lower("login")), name="core_user_login_lowercase"),
            models.CheckConstraint(condition=models.Q(roles__contained_by=Role.values), name="core_user_roles_known"),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.login})"

    def save(self, **kwargs: Any) -> None:
        self.login = normalize_login(self.login)
        self.roles = normalize_roles(self.roles)
        self.external_id = self.external_id or None  # bo'sh qiymatlar unikal cheklovda to'qnashmasin
        super().save(**kwargs)

    def has_role(self, role: str) -> bool:
        return role in (self.roles or [])

    # ── Django admin (/admin/) uchun: faqat boshqaruvchi kiradi. Admin'da faqat tizim sozlamalari ro'yxatdan o'tgan
    # (apps/core/admin.py) — alohida «superuser» va ruxsatlar jadvali yo'q.
    @property
    def is_staff(self) -> bool:
        return bool(self.is_active and self.has_role(str(Role.MANAGER)))

    @property
    def is_superuser(self) -> bool:
        return False

    def has_perm(self, perm: str, obj: Any = None) -> bool:
        return self.is_staff

    def has_module_perms(self, app_label: str) -> bool:
        return self.is_staff


# ───────────── tizim sozlamalari (Django admin) ─────────────


class SystemSettingsNotDeletable(RuntimeError):
    """Tizim sozlamalari — bitta yozuv, o'chirilmaydi."""


class SystemSettings(BaseModel):
    """Tizim bo'yicha sozlamalar — bitta yozuv (`pk = 1`). O'qish va yozish — `apps/core/system_settings.py`;
    o'zgartirish — Django admin (`/admin/`, faqat boshqaruvchi), har o'zgarish audit jurnaliga yoziladi."""

    SINGLETON_PK = 1

    validation_enabled = models.BooleanField(
        "Jadval tekshiruvi yoqilgan",
        default=True,
        help_text=(
            "Belgi olib tashlansa — hisobot jadvallaridagi xatolar (tekshiruv qoidalari) umuman hisobga olinmaydi: "
            "topilmalar chiqmaydi, bloklovchi xato yuborishni to'xtatmaydi, ball jarimasiz. Qiymatlarni saqlash, "
            "holat va muddat tekshiruvlari, bo'sh shaklni yubormaslik qoidasi o'zgarmaydi. Vaqtinchalik choraga mo'ljallangan."
        ),
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="o'zgartirgan", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        verbose_name = "tizim sozlamalari"
        verbose_name_plural = "tizim sozlamalari"

    def __str__(self) -> str:
        return "Tizim sozlamalari"

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        raise SystemSettingsNotDeletable("Tizim sozlamalarini o'chirib bo'lmaydi")


# ───────────── audit jurnali ─────────────


class AuditLogImmutableError(RuntimeError):
    """Audit jurnaliga faqat yoziladi: mavjud yozuvni o'zgartirish yoki o'chirishga urinish."""

    def __init__(self) -> None:
        super().__init__("Audit jurnaliga faqat yoziladi — yozuvni o'zgartirib yoki o'chirib bo'lmaydi")


class AuditLogQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        raise AuditLogImmutableError()

    def delete(self) -> tuple[int, dict[str, int]]:
        raise AuditLogImmutableError()

    def bulk_update(self, objs: Any, fields: Any, batch_size: int | None = None) -> int:
        raise AuditLogImmutableError()


class AuditLog(models.Model):
    """Kim, qachon, qaysi rol bilan, nima qildi (24-invariant: faqat yoziladi).

    Yozish faqat `apps.core.audit.record()` orqali. Obyekt umumiy havola bilan ko'rsatiladi (`object_type` — masalan
    `core.user`, `object_id` — matn), shuning uchun modul qo'shilganda bu jadval o'zgarmaydi."""

    created_at = models.DateTimeField("qachon", auto_now_add=True, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="kim",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Bo'sh — tizim (rejali ish, buyruq satri) yoki tizimga kirmagan mijoz",
    )
    role = models.CharField("rol", max_length=16, blank=True, choices=Role.choices)
    action = models.CharField("amal", max_length=100)
    object_type = models.CharField("obyekt turi", max_length=100, blank=True)
    object_id = models.CharField("obyekt", max_length=100, blank=True)
    before = models.JSONField("oldingi qiymat", null=True, blank=True, encoder=DjangoJSONEncoder)
    after = models.JSONField("keyingi qiymat", null=True, blank=True, encoder=DjangoJSONEncoder)
    ip = models.GenericIPAddressField("IP", null=True, blank=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        db_table = "audit_log"
        verbose_name = "audit yozuvi"
        verbose_name_plural = "audit jurnali"
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["action", "-id"], name="audit_log_action_idx"),
            models.Index(fields=["object_type", "object_id", "-id"], name="audit_log_object_idx"),
            models.Index(fields=["actor", "-id"], name="audit_log_actor_idx"),
            models.Index(fields=["created_at"], name="audit_log_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding or kwargs.get("force_update") or kwargs.get("update_fields") is not None:
            raise AuditLogImmutableError()
        kwargs["force_insert"] = True  # mavjud pk ustidan yozib yuborilmasin
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise AuditLogImmutableError()


# ───────────── kirish urinishlari ─────────────


class LoginAttempt(models.Model):
    """Muvaffaqiyatsiz kirish urinishi — cheklov hisobi uchun (`apps.core.throttling`).

    Login ochiq matnda saqlanmaydi (foydalanuvchi login o'rniga parolini yozib yuborishi mumkin) — faqat kalitli xesh."""

    created_at = models.DateTimeField(auto_now_add=True, editable=False)
    login_hash = models.CharField(max_length=64)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "core_login_attempt"
        indexes = [
            models.Index(fields=["login_hash", "created_at"], name="login_attempt_login_idx"),
            models.Index(fields=["ip", "created_at"], name="login_attempt_ip_idx"),
        ]
