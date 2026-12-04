"""Shakllar ustidagi amallar: yaratish, qoralamani saqlash, nusxa olish, e'lon oldi tekshiruvi.

Holat o'tishlari (e'lon qilish, arxivlash, yangi versiya, o'chirish) — `transitions.py`.
Har bir amal bitta tranzaksiyada bajariladi va audit jurnaliga yoziladi (`apps.core.audit.record`).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import StateConflict, VersionConflict
from engine import precheck_errors, rename_template_code, template_precheck

from . import scoring_settings
from .models import Template, TemplateStatus
from .serializers import DuplicateSerializer, TemplateCreateSerializer, TemplatePatchSerializer

#: JSON kaliti → model maydoni (o'zgartiriladigan maydonlar)
FIELD_MAP: dict[str, str] = {
    "code": "code",
    "title": "title",
    "description": "description",
    "kind": "kind",
    "periodicity": "periodicity",
    "unit": "unit",
    "appliesTo": "applies_to",
    "columns": "columns",
    "rows": "rows",
    "rules": "rules",
    "disabledCells": "disabled_cells",
    "scoring": "scoring",
    "autoRuleOverrides": "auto_rule_overrides",
    "sections": "sections",
    "note": "note",
}
#: auditda to'liq yozilmaydigan (katta) maydonlar — o'rniga qisqa xulosa
_BULKY = ("columns", "rows", "rules", "disabledCells", "autoRuleOverrides")


def locked(pk: int) -> Template:
    """Yozuvni tranzaksiya oxirigacha qulflab o'qiydi (amallar ketma-ket bajarilsin). Yo'q bo'lsa — 404."""
    obj = Template.objects.select_for_update().filter(pk=pk).first()
    if obj is None:
        raise NotFound()
    return obj


def lock_code(code: str) -> None:
    """Shu kodli barcha yozuvlarni qulflaydi — kod bandligi tekshiruvi va yozish orasida boshqa tranzaksiya kirmasin."""
    list(Template.objects.select_for_update().filter(code=code).values_list("pk", flat=True))


def code_clash(code: str, family: uuid.UUID | None) -> Template | None:
    """Kod BOSHQA oilada band bo'lsa — o'sha yozuv. Band = arxivlanmagan (qoralama yoki e'lon qilingan) versiya bor."""
    clash = Template.objects.filter(code=code).exclude(status=TemplateStatus.ARCHIVED)
    if family is not None:
        clash = clash.exclude(family=family)
    return clash.order_by("-number").first()


def code_problem(code: str, family: uuid.UUID | None = None) -> str | None:
    clash = code_clash(code, family)
    return f"«{code}» kodi band — «{clash.title}» (v{clash.number}) shu kodda" if clash else None


def _summary(value: Any) -> dict[str, Any]:
    """Katta JSON maydon uchun audit xulosasi: hajmi va mazmun xeshi (o'zgarganini ko'rsatish uchun yetarli)."""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return {"count": len(value) if isinstance(value, (list, dict)) else None, "sha256": hashlib.sha256(text.encode()).hexdigest()[:16]}


def audit_value(key: str, value: Any) -> Any:
    return _summary(value) if key in _BULKY else value


def identity(t: Template) -> dict[str, Any]:
    return {"code": t.code, "title": t.title, "version": t.number, "status": t.status, "familyId": str(t.family)}


def default_settings() -> dict[str, Any]:
    """Joriy global ball sozlamalari (`ScoringSettings` yozuvi; yo'q bo'lsa seed qiymatlari bilan yaratiladi).
    Keshlanmaydi: boshqaruvchi sozlamani o'zgartirsa, keyingi tekshiruv yangi qiymatlar bilan o'tadi."""
    return scoring_settings.current()


# ───────────── e'lon oldi tekshiruvi ─────────────


def run_precheck(t: Template) -> dict[str, Any]:
    """`engine.template_precheck`: tuzilma, havolalar, formulalar; qoidalar bo'sh qiymatlarda ishga tushirib ko'riladi.
    Kontekst — bazadagi barcha shakllar (jadvallararo havolalar uchun)."""
    others = [x.to_engine_dict() for x in Template.objects.exclude(pk=t.pk)]
    issues = template_precheck(t.to_engine_dict(), templates=others, settings=default_settings())
    errors = precheck_errors(issues)
    return {"issues": issues, "errors": len(errors), "warnings": len(issues) - len(errors), "ok": not errors}


# ───────────── yaratish ─────────────


def _insert(fields: dict[str, Any]) -> Template:
    """Yangi qoralama yozadi. Bir vaqtda kelgan ikki so'rov bir xil kodni olsa — baza cheklovi ushlaydi (400)."""
    try:
        with transaction.atomic():
            return Template.objects.create(status=TemplateStatus.DRAFT, **fields)
    except IntegrityError as e:
        raise serializers.ValidationError({"code": [f"«{fields['code']}» kodi band"]}) from e


@transaction.atomic
def create(request: Request, data: Any) -> Template:
    """`POST /api/templates` — yangi oila, 1-versiya, qoralama."""
    body = TemplateCreateSerializer(data=data)
    body.is_valid(raise_exception=True)
    values = body.validated_data
    lock_code(values["code"])
    problem = code_problem(values["code"])
    if problem:
        raise serializers.ValidationError({"code": [problem]})
    t = _insert({FIELD_MAP[key]: value for key, value in values.items()})
    audit.record("template.create", request=request, obj=t, after=identity(t))
    return t


# ───────────── qoralamani saqlash ─────────────


@transaction.atomic
def update(request: Request, pk: int, data: Any) -> Template:
    """`PATCH /api/templates/<id>` — faqat qoralama. Tartib: mavjudlik → holat → tana → revision → kod qoidalari."""
    t = locked(pk)
    if t.status != TemplateStatus.DRAFT:
        raise StateConflict("E'lon qilingan versiyani o'zgartirib bo'lmaydi — yangi versiya yarating")

    body = TemplatePatchSerializer(data=data)
    body.is_valid(raise_exception=True)
    values = dict(body.validated_data)
    revision = values.pop("revision")
    if t.version != revision:
        raise VersionConflict()

    changes = {key: value for key, value in values.items() if getattr(t, FIELD_MAP[key]) != value}
    if not changes:
        return t

    if "code" in changes:
        if Template.objects.filter(family=t.family).exclude(status=TemplateStatus.DRAFT).exists():
            raise StateConflict(f"Kod e'lon qilingandan keyin o'zgarmaydi ({t.code}) — hisobotlar va havolalar shu kodga bog'langan")
        lock_code(changes["code"])
        problem = code_problem(changes["code"], t.family)
        if problem:
            raise serializers.ValidationError({"code": [problem]})

    before = {key: audit_value(key, getattr(t, FIELD_MAP[key])) for key in changes}
    for key, value in changes.items():
        setattr(t, FIELD_MAP[key], value)
    try:
        with transaction.atomic():
            t.save_versioned(expected_version=revision, update_fields=[FIELD_MAP[key] for key in changes])
    except IntegrityError as e:
        raise serializers.ValidationError({"code": [f"«{t.code}» kodi band"]}) from e
    audit.record(
        "template.update", request=request, obj=t, before=before, after={key: audit_value(key, value) for key, value in changes.items()}
    )
    return t


# ───────────── nusxa ─────────────


@transaction.atomic
def duplicate(request: Request, pk: int, data: Any) -> Template:
    """`POST /api/templates/<id>/duplicate` — yangi oila, yangi kod; o'z havolalari yangi kodga ko'chiriladi."""
    source = Template.objects.filter(pk=pk).first()
    if source is None:
        raise NotFound()
    body = DuplicateSerializer(data=data)
    body.is_valid(raise_exception=True)
    code, title = body.validated_data["code"], body.validated_data["title"]
    lock_code(code)
    problem = code_problem(code)
    if problem:
        raise serializers.ValidationError({"code": [problem]})

    renamed = rename_template_code(source.to_engine_dict(), code)
    t = _insert(
        {
            "code": code,
            "title": title,
            "description": source.description,
            "kind": source.kind,
            "periodicity": source.periodicity,
            "unit": source.unit,
            "applies_to": list(source.applies_to or []),
            "columns": renamed["columns"],
            "rows": renamed["rows"],
            "rules": renamed["rules"],
            "disabled_cells": renamed["disabledCells"],
            "scoring": renamed["scoring"],
            "auto_rule_overrides": renamed.get("autoRuleOverrides") or {},
            "sections": renamed["sections"],
            "note": source.note,
        }
    )
    audit.record("template.duplicate", request=request, obj=t, before={"sourceId": source.pk, **identity(source)}, after=identity(t))
    return t
