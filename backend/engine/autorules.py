"""Daraxtdan (Σ, "shundan", "teng bo'lishi kerak") va global sozlamadan kelib chiqadigan qoidalar.

Konstruktorda "avtomatik" belgisi bilan ko'rinadi: ballini va jiddiyligini o'zgartirish mumkin,
o'chirish mumkin emas.
"""

from __future__ import annotations

from collections.abc import Callable

from .model import RowNode, Template

Rule = dict


def _walk(rows: list[RowNode], fn: Callable[[RowNode], None]) -> None:
    for r in rows:
        fn(r)
        kids = r.get("children")
        if kids:
            _walk(kids, fn)


def tree_rules(template: Template, rows: list[RowNode] | None = None) -> list[Rule]:
    code = template["code"]
    out: list[Rule] = []
    explicit_eq: set[str] = set()
    for r in template.get("rules") or []:
        if r.get("type") == "row_equals":
            explicit_eq.add(f"{r.get('left')}={r.get('right')}")
            explicit_eq.add(f"{r.get('right')}={r.get('left')}")

    def visit(r: RowNode) -> None:
        has_kids = bool(r.get("children"))
        rel = r.get("childrenRelation")
        if rel is None:
            rel = "none" if has_kids else None
        rc, label = r["code"], r.get("label")
        if has_kids and rel == "sum" and r.get("aggregateMode") != "auto":
            out.append(
                {
                    "id": f"{code}-AUTO-SUM-{rc}",
                    "type": "tree_sum",
                    "target": rc,
                    "columns": "*",
                    "severity": "error",
                    "message": f'"{rc}. {label}" bolalar yig\'indisiga teng emas',
                    "auto": True,
                }
            )
        if has_kids and rel == "subset":
            out.append(
                {
                    "id": f"{code}-AUTO-SUB-{rc}",
                    "type": "tree_subset",
                    "target": rc,
                    "columns": "*",
                    "severity": "error",
                    "message": f'"Shundan" qatori "{rc}. {label}" dan oshmasligi kerak',
                    "auto": True,
                }
            )
        must = r.get("mustEqualRow")
        if must and f"{rc}={must}" not in explicit_eq:
            out.append(
                {
                    "id": f"{code}-AUTO-EQ-{rc}",
                    "type": "row_equals",
                    "left": rc,
                    "right": must,
                    "columns": "*",
                    "severity": "error",
                    "message": f'"{rc}. {label}" {must}-qatorga teng bo\'lishi kerak',
                    "auto": True,
                }
            )

    _walk(rows if rows is not None else (template.get("rows") or []), visit)
    return out


def global_rules(template: Template) -> list[Rule]:
    code = template["code"]
    return [
        {"id": f"{code}-G-REQ", "type": "required", "severity": "error", "message": "Majburiy katak to'ldirilmagan", "auto": True},
        {"id": f"{code}-G-NEG", "type": "non_negative", "severity": "error", "message": "Manfiy qiymat bo'lishi mumkin emas", "auto": True},
        {
            "id": f"{code}-G-NUM",
            "type": "format",
            "format": "no_composite",
            "severity": "block",
            "message": "Sonli katakka noto'g'ri qiymat",
            "auto": True,
        },
        {
            "id": f"{code}-G-CALC",
            "type": "computed_mismatch",
            "severity": "info",
            "message": "Import qilingan jami formula natijasidan farq qiladi",
            "auto": True,
        },
        {
            "id": f"{code}-G-EMPTY",
            "type": "not_empty",
            "severity": "block",
            "message": "Shakl bo'sh: kamida bitta ko'rsatkich kiritilishi kerak",
            "auto": True,
        },
        {"id": f"{code}-G-FILL", "type": "min_fill", "severity": "warning", "message": "Shakl kam to'ldirilgan", "auto": True},
    ]


def apply_overrides(template: Template, rules: list[Rule]) -> list[Rule]:
    """Avtomatik qoidalar uchun boshqaruvchi o'zgartirgan ball/jiddiylik."""
    ov = template.get("autoRuleOverrides") or {}
    out = []
    for r in rules:
        o = ov.get(r["id"])
        if not o:
            out.append(r)
            continue
        merged = {**r}
        if o.get("severity") is not None:
            merged["severity"] = o["severity"]
        if o.get("penalty") is not None:
            merged["penalty"] = o["penalty"]
        out.append(merged)
    return out


def effective_rules(template: Template, rows: list[RowNode] | None = None) -> list[Rule]:
    """Shablonning amaldagi barcha qoidalari: avtomatik + qo'lda yozilgan (yoqilganlari)."""
    tree = apply_overrides(template, tree_rules(template, rows))
    glob = apply_overrides(template, global_rules(template))
    manual = [r for r in (template.get("rules") or []) if r.get("enabled") is not False]
    return [*tree, *manual, *glob]
