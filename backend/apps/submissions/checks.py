"""Hisobot mazmunini shaklga nisbatan tekshirish (docs/submissions-spec.md, 4.3, 4.5, 4.6).

Tuzilma (`check_values`, `check_dynamic_rows`) — dvigatel API'si bilan bitta qoidada (`apps/engine_api/validators.py`);
bu yerda qo'shimcha: qator va ustunlar shu shaklda borligi, dinamik qatorlar ruxsat etilgan joydaligi.
Katak TURI (son ustuniga matn) bu yerda tekshirilmaydi — bu dvigatel topilmasi.
"""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.engine_api import validators as engine_validators
from engine import TemplateModel, get_model

MAX_DYNAMIC_ROWS = 500
MAX_ROW_CODE = 100
ROOT = "__root__"


def _field_error(field: str, error: serializers.ValidationError) -> serializers.ValidationError:
    detail = error.detail
    return serializers.ValidationError({field: detail if isinstance(detail, list) else [detail]})


def _walk(nodes: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for node in nodes if isinstance(nodes, list) else []:
        if isinstance(node, dict):
            out.append(node)
            out.extend(_walk(node.get("children")))
    return out


def model_of(template: dict[str, Any], dynamic_rows: Any) -> TemplateModel:
    return get_model(template, dynamic_rows or None)


def dynamic_rows(template: dict[str, Any], value: Any) -> dict[str, Any]:
    """`dynamicRows` — `{ota qator kodi: [qator tugunlari]}`: ota shablonda `allowDynamicRows: true` bo'lgan qator
    (`__root__` — faqat `dynamic_list` shaklida); kodlar takrorlanmaydi; bo'sh ro'yxatlar tashlab yuboriladi."""
    if not isinstance(value, dict):
        raise serializers.ValidationError({"dynamicRows": ["Obyekt bo'lishi kerak: {ota qator kodi: [qatorlar]}"]})
    try:
        engine_validators.reject_broken_text(value, "dynamicRows")
        engine_validators.check_dynamic_rows(value, "dynamicRows")
    except serializers.ValidationError as e:
        raise _field_error("dynamicRows", e) from e

    template_rows = _walk(template.get("rows"))
    template_codes = {str(node.get("code")) for node in template_rows}
    parents = {str(node.get("code")) for node in template_rows if node.get("allowDynamicRows")}
    if template.get("kind") == "dynamic_list":
        parents.add(ROOT)

    seen: set[str] = set()
    out: dict[str, Any] = {}
    for parent, rows in value.items():
        if parent not in parents:
            raise serializers.ValidationError({"dynamicRows": [f"«{parent}» qatoriga dinamik qator qo'shib bo'lmaydi"]})
        for node in _walk(rows):
            code = node.get("code")
            if not isinstance(code, str) or "/" in code or len(code) > MAX_ROW_CODE:
                raise serializers.ValidationError({"dynamicRows": [f"«{code}» — qator kodi noto'g'ri"]})
            if code in template_codes or code in seen:
                raise serializers.ValidationError({"dynamicRows": [f"«{code}» qator kodi takrorlangan"]})
            seen.add(code)
        if rows:
            out[parent] = rows
    if len(seen) > MAX_DYNAMIC_ROWS:
        raise serializers.ValidationError({"dynamicRows": [f"Dinamik qatorlar juda ko'p (ko'pi bilan {MAX_DYNAMIC_ROWS})"]})
    return out


def values(template: dict[str, Any], rows: Any, value: Any) -> dict[str, Any]:
    """`values` — `{qator kodi: {ustun yo'li: qiymat}}`: tuzilma to'g'ri, har bir qator va barg ustun shaklda bor."""
    if not isinstance(value, dict):
        raise serializers.ValidationError({"values": ["Obyekt bo'lishi kerak: {qator kodi: {ustun yo'li: qiymat}}"]})
    try:
        engine_validators.reject_broken_text(value, "values")
        engine_validators.check_values(value, "values")
    except serializers.ValidationError as e:
        raise _field_error("values", e) from e
    model = model_of(template, rows)
    for row, cols in value.items():
        if row not in model.row_by_code:
            raise serializers.ValidationError({"values": [f"«{row}» — shaklda bunday qator yo'q"]})
        for col in cols:
            if col not in model.column_by_path:
                raise serializers.ValidationError({"values": [f"«{row}/{col}» — shaklda bunday ustun yo'q"]})
    return value


def cell(model: TemplateModel, value: str) -> str:
    """Katak manzili `qator/ustun` — shakldagi mavjud qator va barg ustun."""
    row, sep, col = value.partition("/")
    if not sep or row not in model.row_by_code or col not in model.column_by_path:
        raise serializers.ValidationError({"cell": [f"«{value}» — shaklda bunday katak yo'q (qatorKodi/ustun.yo'li)"]})
    return value


def row_code(model: TemplateModel, value: str) -> str:
    if value not in model.row_by_code:
        raise serializers.ValidationError({"rowCode": [f"«{value}» — shaklda bunday qator yo'q"]})
    return value


def changed_cells(old: dict[str, Any], new: dict[str, Any]) -> list[tuple[str, Any, Any]]:
    """O'zgargan kataklar: [(«qator/ustun», eski, yangi)] — audit uchun."""
    out: list[tuple[str, Any, Any]] = []
    for row in sorted(set(old) | set(new)):
        before, after = old.get(row) or {}, new.get(row) or {}
        for col in sorted(set(before) | set(after)):
            a, b = before.get(col), after.get(col)
            if a != b:
                out.append((f"{row}/{col}", a, b))
    return out
