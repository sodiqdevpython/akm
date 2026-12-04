"""Testlar uchun umumiy yordamchilar: seed namunalari, kichik qo'lda yozilgan shablon, tekshiruvni ishga tushirish.

Bu yerda kutilgan qiymatlar YO'Q — faqat kirish ma'lumotini qurish. Kutilgan natijalar testlarning o'zida,
spetsifikatsiyadan (TS testlar, fixture, hujjatlar) olinadi.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from engine import TemplateInput, validate
from engine.seed import seed_samples, seed_scoring_settings, seed_templates

H1 = "2026-H1"


@lru_cache(maxsize=1)
def _seed() -> tuple[list[dict], list[dict], dict]:
    templates = seed_templates()
    return templates, seed_samples(templates), seed_scoring_settings()


def all_templates() -> list[dict]:
    """Seed shablonlari (umumiy obyekt — o'zgartirmang, kerak bo'lsa copy.deepcopy qiling)."""
    return _seed()[0]


def all_samples() -> list[dict]:
    return _seed()[1]


def default_settings() -> dict:
    """Seed'dagi ball sozlamalari (umumiy obyekt — o'zgartirmang)."""
    return _seed()[2]


def seed_tpl(code: str) -> dict:
    return next(t for t in all_templates() if t["code"] == code)


def seed_sample(code: str, period: str = H1) -> dict:
    return next(s for s in all_samples() if s["code"] == code and s["period"] == period)


def seed_input(code: str, period: str = H1) -> TemplateInput:
    s = seed_sample(code, period)
    return TemplateInput(template=seed_tpl(code), values=s["values"], dynamic_rows=s.get("dynamicRows"), period=period)


# ───────────────────────── kichik shablon quruvchilari ─────────────────────────


def col(key: str, label: str | None = None, **extra: Any) -> dict:
    return {"key": key, "label": label or key.upper(), **extra}


def row(code: str, label: str | None = None, children: list[dict] | None = None, **extra: Any) -> dict:
    node: dict = {"code": code, "label": label or f"Qator {code}", **extra}
    if children:
        node["children"] = children
    return node


def rule(rule_id: str, rule_type: str, *, severity: str = "error", message: str = "Qoida buzildi", **extra: Any) -> dict:
    return {"id": rule_id, "type": rule_type, "severity": severity, "message": message, **extra}


def make_template(
    code: str = "T1",
    *,
    columns: list[dict] | None = None,
    rows: list[dict] | None = None,
    rules: list[dict] | None = None,
    **extra: Any,
) -> dict:
    """Minimal shablon: sukut bo'yicha 2 sonli ustun (a, b) va 3 ta tekis qator (1, 2, 3)."""
    return {
        "id": f"tpl-{code.lower()}",
        "familyId": f"fam-{code}",
        "code": code,
        "title": "Sinov shakli",
        "kind": "matrix",
        "periodicity": "quarter",
        "version": 1,
        "status": "published",
        "columns": columns if columns is not None else [col("a"), col("b")],
        "rows": rows if rows is not None else [row("1"), row("2"), row("3")],
        "rules": rules or [],
        "scoring": {"maxScore": 100, "weight": 10},
        "appliesTo": ["region"],
        "createdAt": "2026-01-01T00:00:00+05:00",
        "updatedAt": "2026-01-01T00:00:00+05:00",
        **extra,
    }


def inp(template: dict, values: dict, period: str | None = None, **extra: Any) -> TemplateInput:
    return TemplateInput(template=template, values=values, period=period, **extra)


def run(
    template: dict,
    values: dict,
    *,
    period: str | None = None,
    dynamic_rows: dict | None = None,
    attachments: list[dict] | None = None,
    settings: dict | None = None,
    **ctx: Any,
) -> list[dict]:
    """Bitta shaklni tekshiradi va topilmalarni qaytaradi. ctx: previous, sub_periods, related (TemplateInput)."""
    current = inp(template, values, period, dynamic_rows=dynamic_rows, attachments=attachments)
    return validate(current, settings or default_settings(), **ctx).findings


def of_rule(findings: list[dict], rule_id: str) -> list[dict]:
    return [f for f in findings if f["ruleId"] == rule_id]


def of_type(findings: list[dict], rule_type: str) -> list[dict]:
    return [f for f in findings if f["ruleType"] == rule_type]
