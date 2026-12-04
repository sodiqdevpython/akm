"""Katak qiymatlari: bo'sh / nol / "tatbiq etilmaydi" farqi, solishtirish aniqligi, formatlash.

Qiymat semantikasi (eng ko'p xato chiqadigan joy):
    None  — kiritilmagan (to'liqlik qoidasi ushlaydi)
    0     — haqiqatan nol
    'NA'  — tatbiq etilmaydi (sababi izohda)
Juftlik qiymat: {"a": son|None, "b": son|None} (masalan "7/64").
"""

from __future__ import annotations

import math
import re
from typing import Any

from .jscompat import (
    JS_WS,
    is_finite_number,
    is_number,
    js_is_blank,
    js_trim,
    num_to_str,
    round3,
    to_fixed,
)

#: Solishtirish aniqligi
EPS = 0.001

CellValue = Any  # int | float | str | {"a","b"} | None
ValueGrid = dict  # qator kodi → {ustun yo'li → CellValue}

#: minglik ajratgich (tor uzilmas bo'shliq) va manfiy belgisi — TS formatNumber bilan bir xil
THOUSANDS_SEP = " "
MINUS = "−"

_NUMERIC_TYPES = frozenset({"int", "decimal", "pair"})
_TEXT_TYPES = frozenset({"text", "longtext", "url", "date", "enum", "file"})


def is_pair(v: Any) -> bool:
    return isinstance(v, dict) and "a" in v and "b" in v


def is_empty(v: Any) -> bool:
    """None — kiritilmagan. Bo'sh satr ham kiritilmagan. 0 va 'NA' — kiritilgan."""
    if v is None:
        return True
    if isinstance(v, str):
        return js_is_blank(v)
    if is_pair(v):
        return v["a"] is None and v["b"] is None
    return False


def is_na(v: Any) -> bool:
    return isinstance(v, str) and v == "NA"


def num(v: Any) -> float | None:
    """Qoidalar uchun son: faqat haqiqiy (chekli) son qaytadi; NA, matn, bo'sh → None.

    Har doim float qaytadi — arifmetika JS'dagi kabi IEEE-754 double'da bajariladi."""
    if is_finite_number(v):
        return float(v)
    return None


def approx_equal(a: float, b: float) -> bool:
    return abs(a - b) <= EPS


def is_numeric_type(t: str | None) -> bool:
    return t is None or t in _NUMERIC_TYPES


_COMPOSITE_RE = re.compile(rf"^[{JS_WS}]*-?[0-9]+(?:[.,][0-9]+)?[{JS_WS}]*[/;|\\][{JS_WS}]*-?[0-9]+(?:[.,][0-9]+)?[{JS_WS}]*\Z")


def looks_composite(s: str) -> bool:
    """ "28/17" kabi — bitta katakka ikki qiymat."""
    return _COMPOSITE_RE.match(s) is not None


_WS_OR_NBSP = re.compile(f"[{JS_WS}]")
_PLAIN_NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z")


def to_number_or_none(s: str) -> float | None:
    """ "1 234,5" → 1234.5; son bo'lmasa None. O'nli vergul ham, nuqta ham qabul qilinadi."""
    cleaned = _WS_OR_NBSP.sub("", s).replace(",", ".", 1)
    if not _PLAIN_NUMBER.match(cleaned):
        return None
    n = float(cleaned)
    return n if math.isfinite(n) else None


_PAIR_INPUT = re.compile(
    rf"^[{JS_WS}]*([0-9][0-9{JS_WS}]*(?:[.,][0-9]+)?)?[{JS_WS}]*/[{JS_WS}]*([0-9][0-9{JS_WS}]*(?:[.,][0-9]+)?)?[{JS_WS}]*\Z"
)


def _pair_part(s: str) -> float:
    cleaned = _WS_OR_NBSP.sub("", s).replace(",", ".", 1)
    try:
        return float(cleaned)
    except ValueError:
        return math.nan


def parse_input(raw: str, value_type: str | None) -> dict:
    """Foydalanuvchi kiritgan (yoki Excel'dan kelgan) matnni katak qiymatiga aylantiradi.

    "—" yoki "-" → 'NA'. Natija: {"ok": bool, "value": ..., "error"?: str, "hint"?: str}."""
    s = js_trim(raw.replace(" ", " "))
    if s == "":
        return {"ok": True, "value": None}
    if s in ("—", "–", "-") or s.upper() == "NA":
        return {"ok": True, "value": "NA"}

    if value_type in _TEXT_TYPES:
        return {"ok": True, "value": s}

    if value_type == "pair":
        m = _PAIR_INPUT.match(s)
        if m:
            return {
                "ok": True,
                "value": {
                    "a": _pair_part(m.group(1)) if m.group(1) else None,
                    "b": _pair_part(m.group(2)) if m.group(2) else None,
                },
            }
        n = to_number_or_none(s)
        if n is not None:
            return {"ok": True, "value": {"a": n, "b": None}}
        return {"ok": False, "value": s, "error": "Juftlik qiymati \"nomda / adabiyotlar\" ko'rinishida bo'lishi kerak"}

    n = to_number_or_none(s)
    if n is not None:
        return {"ok": True, "value": n}
    if looks_composite(s):
        return {
            "ok": False,
            "value": s,
            "error": "Bitta katakka ikki qiymat yozib bo'lmaydi",
            "hint": "Gazeta va jurnalni (yoki ikki ko'rsatkichni) alohida kataklarga kiriting",
        }
    return {"ok": False, "value": s, "error": "Son kiritilishi kerak"}


_GROUP_RE = re.compile(r"\B(?=(\d{3})+(?!\d))", re.ASCII)


def format_number(n: float, decimals: int | None = None) -> str:
    """459756 → "459 756"; 5.5 → "5,5" (minglik ajratgich — tor uzilmas bo'shliq)."""
    fixed = to_fixed(n, decimals) if decimals is not None else num_to_str(round3(n))
    int_part, _, frac = fixed.partition(".")
    neg = int_part.startswith("-")
    digits = int_part[1:] if neg else int_part
    grouped = _GROUP_RE.sub(THOUSANDS_SEP, digits)
    return f"{MINUS if neg else ''}{grouped}{',' + frac if frac else ''}"


def format_value(v: Any, decimals: int | None = None) -> str:
    if v is None:
        return ""
    if is_na(v):
        return "—"
    if is_number(v):
        return format_number(v, decimals)
    if is_pair(v):
        a, b = v["a"], v["b"]
        return f"{'' if a is None else format_number(a)}/{'' if b is None else format_number(b)}"
    return js_string(v)


def js_string(v: Any) -> str:
    """JS `String(v)` — oddiy qiymatlar uchun."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if is_number(v):
        return num_to_str(v)
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return "[object Object]"
    if isinstance(v, (list, tuple)):
        return ",".join("" if x is None else js_string(x) for x in v)
    return str(v)


def value_to_input(v: Any) -> str:
    """Tahrirlash rejimi uchun (minglik ajratgichsiz)."""
    if v is None:
        return ""
    if is_na(v):
        return "—"
    if is_number(v):
        return num_to_str(v).replace(".", ",", 1)
    if is_pair(v):
        a, b = v["a"], v["b"]
        return f"{'' if a is None else js_string(a)}/{'' if b is None else js_string(b)}"
    return js_string(v)


def strict_eq(a: Any, b: Any) -> bool:
    """JS `a === b` — oddiy qiymatlar uchun (son va bool aralashmaydi; obyektlar — bir xil obyekt bo'lsa)."""
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if is_number(a) and is_number(b):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return a is b


def values_equal(a: Any, b: Any) -> bool:
    if is_empty(a) and is_empty(b):
        return True
    if is_number(a) and is_number(b):
        return approx_equal(a, b)
    if is_pair(a) and is_pair(b):
        return strict_eq(a["a"], b["a"]) and strict_eq(a["b"], b["b"])
    return strict_eq(a, b)


def pct_change(cur: float, prev: float) -> float | None:
    if prev == 0:
        return None
    return (cur - prev) / abs(prev)
