"""Davr kalitlari: "2026-Q3" (chorak), "2026-H1" (yarim yil), "2026-Y" (yil).

"9-oylik" kabi yig'ma davr hozircha yo'q (mijoz qarori kutilmoqda) — `parse_period` shu yerda kengaytiriladi.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PERIOD_RE = re.compile(r"^([0-9]{4})-(Q|H|Y)([0-9])?\Z")
_SPAN = {"Q": 1, "H": 2, "Y": 4}


@dataclass(frozen=True)
class Period:
    year: int
    kind: str  # 'Q' | 'H' | 'Y'
    n: int


def parse_period(p: str) -> Period:
    m = _PERIOD_RE.match(p) if isinstance(p, str) else None
    if not m:
        raise ValueError(f"Noto'g'ri davr: {p}")
    return Period(int(m.group(1)), m.group(2), int(m.group(3)) if m.group(3) else 0)


def period_title(p: str) -> str:
    """ "2026-yil 1-yarim yillik" """
    x = parse_period(p)
    if x.kind == "Q":
        return f"{x.year}-yil {x.n}-chorak"
    if x.kind == "H":
        return f"{x.year}-yil {x.n}-yarim yillik"
    return f"{x.year}-yil"


def period_short(p: str) -> str:
    """Qisqa: "2026 H1", "2025 Q3" """
    x = parse_period(p)
    return f"{x.year}" if x.kind == "Y" else f"{x.year} {x.kind}{x.n}"


def periodicity_of(p: str) -> str:
    kind = parse_period(p).kind
    return "quarter" if kind == "Q" else "half_year" if kind == "H" else "year"


def period_end_index(p: str) -> int:
    """Davr oxiridagi oxirgi chorak tartib raqami (solishtirish uchun): 2025-Q1 → 100"""
    x = parse_period(p)
    last_q = x.n if x.kind == "Q" else x.n * 2 if x.kind == "H" else 4
    return (x.year - 2000) * 4 + (last_q - 1)


def quarter_key(index: int) -> str:
    year = 2000 + index // 4
    return f"{year}-Q{index % 4 + 1}"


def previous_stock_period(p: str) -> str:
    """stock ko'rsatkichlar uchun oldingi holat: davr boshidan oldingi chorak oxiri."""
    return quarter_key(period_end_index(p) - _SPAN[parse_period(p).kind])


def sub_quarters(p: str) -> list[str]:
    """Yig'ma davr ichidagi choraklar (H1 → Q1, Q2)."""
    x = parse_period(p)
    if x.kind == "Q":
        return []
    qs = ([1, 2] if x.n == 1 else [3, 4]) if x.kind == "H" else [1, 2, 3, 4]
    return [f"{x.year}-Q{q}" for q in qs]


def suggest_campaign_title(p: str) -> str:
    x = parse_period(p)
    if x.kind == "Q":
        return f"{x.year}-yil {x.n}-chorak hisoboti"
    if x.kind == "H":
        return f"{x.year}-yil {x.n}-yarim yillik hisoboti"
    return f"{x.year}-yil yillik hisoboti"


def compare_periods(a: str, b: str) -> int:
    """Xronologik tartib: avval tugash choragi, so'ng uzunlik — bir chorakda tugaydigan davrlardan qisqasi oldin
    (2026-Q2 → 2026-H1)."""
    return (period_end_index(a) - period_end_index(b)) or (_SPAN[parse_period(a).kind] - _SPAN[parse_period(b).kind])
