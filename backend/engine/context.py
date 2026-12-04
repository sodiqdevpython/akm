"""Qoida konteksti va topilma (Finding) yaratish.

Finding — JSON ko'rinishidagi dict, frontend `Finding` turi bilan bir xil kalitlar:
key, ruleId, ruleType, templateCode, severity, penalty, cells, where, expected, actual, diff, message,
autoFix?, auto?, stamp.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .jscompat import canon, is_number, json_stringify, round6, to_base36, utf16_units
from .model import Template, TemplateModel
from .refs import format_ref
from .resolve import ResolvedGrid
from .values import ValueGrid

Rule = dict
Finding = dict
ScoringSettings = dict


@dataclass
class TemplateData:
    template: Template
    model: TemplateModel
    raw: ValueGrid
    grid: ResolvedGrid
    period: str | None = None
    attachments: list[dict] | None = None


@dataclass
class RuleContext:
    cur: TemplateData
    settings: ScoringSettings
    #: oldingi davr (stock ko'rsatkichlar solishtiruvi uchun)
    prev: TemplateData | None = None
    #: yig'ma davr ichidagi choraklar (flow ko'rsatkichlar uchun)
    sub_periods: list[TemplateData] = field(default_factory=list)
    #: shu tashkilot/davrning boshqa shablonlari (cross_table) — kod bo'yicha
    related: dict[str, TemplateData] = field(default_factory=dict)


RuleEvaluator = Callable[[Rule, RuleContext], list[Finding]]


def effective_penalty(rule: Rule, template: Template, settings: ScoringSettings) -> Any:
    """Qoidaning ayirmasi: qoida darajasi → shablon → global sozlama. Bloklovchi va ma'lumot — 0."""
    severity = rule.get("severity")
    if severity in ("block", "info"):
        return 0
    override = ((template.get("autoRuleOverrides") or {}).get(rule.get("id")) or {}).get("penalty")
    if override is not None:
        return override
    if rule.get("penalty") is not None:
        return rule["penalty"]
    tpl = ((template.get("scoring") or {}).get("severityPenalty") or {}).get(severity)
    if tpl is not None:
        return tpl
    sev = (settings.get("severity") or {}).get(severity) or {}
    p = sev.get("penalty")
    return p if p is not None else 0


def finding_stamp(actual: Any, expected: Any, cells: list[Any] | None = None) -> str:
    """Topilma qiymatlari muhri — qisqa FNV-1a xesh. Asoslash shu muhrga bog'lanadi:
    qiymat o'zgarsa muhr o'zgaradi va eski asoslash eskiradi (`stale`).

    TS versiyasi bilan bayt-ma-bayt bir xil: `JSON.stringify([actual, expected, cells])` ustidan xesh."""
    s = json_stringify([actual, expected, cells or []])
    h = 0x811C9DC5
    for unit in utf16_units(s):
        h ^= unit
        h = (h * 0x01000193) & 0xFFFFFFFF
    return to_base36(h)


def val(data: TemplateData, row: str, col: str) -> Any:
    """Samarali (hisoblangan) qiymat."""
    cols = data.grid.values.get(row)
    return cols.get(col) if cols else None


def _out(v: Any) -> Any:
    if isinstance(v, float):
        return canon(v)
    return v


def make_finding(
    rule: Rule,
    ctx: RuleContext,
    *,
    where: str,
    cells: list[dict],
    expected: Any,
    actual: Any,
    message: str | None = None,
    auto_fix: dict | None = None,
) -> Finding:
    tpl = ctx.cur.template
    code = tpl["code"]
    diff = canon(round6(actual - expected)) if is_number(actual) and is_number(expected) else None
    # topilma qaysi qiymatlar uchun chiqqani: asoslash izohi shu qiymatlarga bog'lanadi (qiymat o'zgarsa — izoh
    # eskiradi). Faqat shu shakldagi aniq kataklar olinadi.
    own = [val(ctx.cur, c["row"], c["col"]) for c in cells if (c.get("template") or code) == code and c.get("col")]
    f: Finding = {
        "key": f"{rule['id']}@{where}",
        "ruleId": rule["id"],
        "ruleType": rule["type"],
        "templateCode": code,
        "severity": rule.get("severity"),
        "penalty": effective_penalty(rule, tpl, ctx.settings),
        "cells": [format_ref(c.get("template") or code, c["row"], c.get("col")) for c in cells],
        "where": where,
        "expected": _out(expected),
        "actual": _out(actual),
        "diff": diff,
        "message": message if message is not None else rule.get("message"),
    }
    if auto_fix is not None:
        f["autoFix"] = auto_fix
    if rule.get("auto") is not None:
        f["auto"] = rule["auto"]
    f["stamp"] = finding_stamp(actual, expected, own)
    return f
