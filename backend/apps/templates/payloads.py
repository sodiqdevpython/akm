"""Shakl → API javobi. Javob kalitlari frontend `ReportTemplate` bilan bir xil (camelCase)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from .models import Template

_CODE_PARTS = re.compile(r"^([A-Z]+)([0-9]*)(.*)$")

#: qisqa ro'yxat elementida bo'lmaydigan og'ir maydonlar
HEAVY_KEYS = ("columns", "rows", "rules", "disabledCells", "autoRuleOverrides", "sections", "note")


def template(t: Template) -> dict[str, Any]:
    """To'liq shakl obyekti: dvigatel dict'i + `revision` (optimistik qulf)."""
    return {**t.to_engine_dict(), "revision": t.version}


def _count_rows(nodes: Any) -> int:
    if not isinstance(nodes, list):
        return 0
    return sum(1 + _count_rows(n.get("children")) for n in nodes if isinstance(n, dict))


def _count_leaf_columns(nodes: Any) -> int:
    if not isinstance(nodes, list):
        return 0
    total = 0
    for n in nodes:
        if not isinstance(n, dict):
            continue
        kids = n.get("children")
        total += _count_leaf_columns(kids) if isinstance(kids, list) and kids else 1
    return total


def summary(t: Template) -> dict[str, Any]:
    """Ro'yxat uchun qisqa element: tuzilmasiz, lekin hajmi (qator, ustun, qoida soni) bilan."""
    full = template(t)
    out = {k: v for k, v in full.items() if k not in HEAVY_KEYS}
    out["rowCount"] = _count_rows(t.rows)
    out["columnCount"] = _count_leaf_columns(t.columns)
    out["ruleCount"] = len(t.rules) if isinstance(t.rules, list) else 0
    return out


def sort_key(t: Template) -> tuple[str, int, str, int]:
    """Kod bo'yicha tabiiy tartib (IR, J1, J2, …, J10), bir xil kodda — yangi versiya birinchi."""
    m = _CODE_PARTS.match(t.code)
    letters, digits, rest = m.groups() if m else (t.code, "", "")
    return (letters, int(digits) if digits else -1, rest, -t.number)


def ordered(templates: Iterable[Template]) -> list[Template]:
    return sorted(templates, key=sort_key)
