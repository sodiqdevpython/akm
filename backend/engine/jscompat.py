"""JavaScript bilan bir xil natija berish uchun yordamchilar.

Dvigatelning TS versiyasi (frontend/lib/validation) brauzerda jonli tekshiruv uchun qoladi; server natijasi u bilan
AYNAN bir xil bo'lishi shart (topilma kalitlari, xabar matnlari, qiymat muhri). Buning uchun sonni satrga aylantirish,
yaxlitlash, JSON.stringify, obyekt kalitlari tartibi va bo'sh joy (whitespace) qoidalari JS'dagidek bo'lishi kerak.
Bu modul Python'ning o'z qoidalari farq qiladigan joylarni yopadi.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Iterator
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

# ECMAScript WhiteSpace + LineTerminator (\s va String.prototype.trim shu to'plamni ishlatadi).
# Python'ning \s / str.strip() to'plami boshqacha: \x1c-\x1f ni qo'shadi, U+FEFF ni qo'shmaydi.
JS_WS_CHARS = "\t\n\x0b\x0c\r                  　﻿"
#: regex belgilar sinfi ichida ishlatish uchun (masalan f"[{JS_WS}]" yoki f"[^{JS_WS}@]")
JS_WS = re.escape(JS_WS_CHARS)
_WS_SET = frozenset(JS_WS_CHARS)

MAX_SAFE_INT = 2**53
_MAX_FLOAT_INT = int(1.7976931348623157e308)


def is_number(v: Any) -> bool:
    """JS `typeof v === 'number'` (bool — son emas)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_finite_number(v: Any) -> bool:
    """JS `typeof v === 'number' && Number.isFinite(v)`."""
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        # JS'da 1e400 — Infinity; Python int cheksiz, lekin float'ga sig'masa "chekli son" emas
        return -_MAX_FLOAT_INT <= v <= _MAX_FLOAT_INT
    return isinstance(v, float) and math.isfinite(v)


def is_integer(v: Any) -> bool:
    """JS `Number.isInteger(v)`."""
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return True
    return isinstance(v, float) and math.isfinite(v) and v.is_integer()


def canon(v: Any) -> Any:
    """Butun qiymatli float'ni int'ga aylantiradi (JS'da 20.0 va 20 bitta son; JSON'da "20" bo'lib chiqadi)."""
    if isinstance(v, float) and math.isfinite(v) and v.is_integer() and abs(v) < MAX_SAFE_INT:
        return int(v)
    return v


def js_round(x: float) -> float:
    """JS `Math.round`: yarim qiymat +∞ tomonga yaxlitlanadi (Python `round` — juft songa)."""
    if isinstance(x, int) and not isinstance(x, bool):
        return x
    if not math.isfinite(x):
        return x
    f = math.floor(x)
    return f + 1 if x - f >= 0.5 else f


def _round_scaled(v: float, k: float) -> float:
    # float(v): arifmetika JS'dagidek IEEE-754 double'da (Python int cheksiz aniqlikda hisoblaydi)
    scaled = float(v) * k
    if not math.isfinite(scaled):
        return scaled
    return js_round(scaled) / k


def round6(v: float) -> float:
    """`Math.round(v * 1e6) / 1e6`"""
    return _round_scaled(v, 1e6)


def round3(v: float) -> float:
    """`Math.round(v * 1000) / 1000`"""
    return _round_scaled(v, 1000.0)


def round1(v: float) -> float:
    """`Math.round(v * 10) / 10`"""
    return _round_scaled(v, 10.0)


def js_trim(s: str) -> str:
    """JS `String.prototype.trim`."""
    start, end = 0, len(s)
    while start < end and s[start] in _WS_SET:
        start += 1
    while end > start and s[end - 1] in _WS_SET:
        end -= 1
    return s[start:end]


def js_is_blank(s: str) -> bool:
    """`s.trim() === ''`"""
    return all(ch in _WS_SET for ch in s)


def num_to_str(x: Any) -> str:
    """JS `String(number)` (ECMAScript Number::toString, 10-lik asos)."""
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, int):
        if abs(x) < MAX_SAFE_INT:
            return str(x)
        x = float(x)
    if x != x:
        return "NaN"
    if x == math.inf:
        return "Infinity"
    if x == -math.inf:
        return "-Infinity"
    if x == 0:
        return "0"
    sign = "-" if x < 0 else ""
    r = repr(abs(x))  # eng qisqa "round-trip" raqamlar — JS bilan bir xil raqamlar, lekin yozilishi boshqacha
    mant, _, exp_s = r.partition("e")
    exp = int(exp_s) if exp_s else 0
    int_part, _, frac_part = mant.partition(".")
    digits = int_part + frac_part
    n = len(int_part) + exp  # qiymat = 0.<digits> × 10^n
    stripped = digits.lstrip("0")
    n -= len(digits) - len(stripped)
    digits = stripped.rstrip("0")
    k = len(digits)
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + "0" * (-n) + digits
    e = n - 1
    e_str = ("+" if e >= 0 else "-") + str(abs(e))
    if k == 1:
        return sign + digits + "e" + e_str
    return sign + digits[0] + "." + digits[1:] + "e" + e_str


def to_fixed(x: Any, digits: int) -> str:
    """JS `Number.prototype.toFixed`: aniq ikkilik qiymat bo'yicha, yarim — noldan uzoqqa."""
    x = float(x)
    if x != x:
        return "NaN"
    if not math.isfinite(x) or abs(x) >= 1e21:
        return num_to_str(x)
    if x == 0:
        x = 0.0  # (-0).toFixed(1) === "0.0"
    q = Decimal(x).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return format(q, "f")


def js_number(s: str) -> float:
    """JS `Number(string)` — faqat o'nli yozuv uchun (ifoda tili va import shu ko'rinishni beradi)."""
    t = js_trim(s)
    if t == "":
        return 0.0
    if re.fullmatch(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", t):
        return float(t)
    return math.nan


_INDEX_RE = re.compile(r"(?:0|[1-9][0-9]*)\Z")
_MAX_INDEX = 2**32 - 2


def _is_index_key(k: Any) -> bool:
    return isinstance(k, str) and _INDEX_RE.match(k) is not None and int(k) <= _MAX_INDEX


def js_keys(d: dict) -> list:
    """JS obyektining kalitlar tartibi: avval butun-sonli kalitlar ("1", "2", "10") o'sish tartibida,
    keyin qolganlari qo'shilish tartibida. `Object.entries(values)` aynan shu tartibda aylanadi —
    topilmalar tartibi (va demak ball taqsimotidagi xabar) shunga bog'liq."""
    idx = [k for k in d if _is_index_key(k)]
    if not idx:
        return list(d)
    idx.sort(key=int)
    return idx + [k for k in d if not _is_index_key(k)]


def js_items(d: dict) -> Iterator[tuple[Any, Any]]:
    for k in js_keys(d):
        yield k, d[k]


_LONE_SURROGATE = re.compile(r"[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]")


def _json_str(s: str) -> str:
    out = json.dumps(s, ensure_ascii=False)
    if _LONE_SURROGATE.search(out):
        out = _LONE_SURROGATE.sub(lambda m: f"\\u{ord(m.group()):04x}", out)
    return out


def json_stringify(v: Any) -> str:
    """JS `JSON.stringify(v)` (bo'sh joysiz)."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return num_to_str(v) if is_finite_number(v) else "null"
    if isinstance(v, str):
        return _json_str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(json_stringify(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ",".join(_json_str(str(k)) + ":" + json_stringify(x) for k, x in js_items(v)) + "}"
    return "null"


def utf16_units(s: str) -> Iterable[int]:
    """JS satri UTF-16 birliklaridan iborat: `s.charCodeAt(i)` ketma-ketligi."""
    raw = s.encode("utf-16-le", "surrogatepass")
    for i in range(0, len(raw), 2):
        yield raw[i] | (raw[i + 1] << 8)


def to_base36(n: int) -> str:
    """`(n >>> 0).toString(36)`"""
    if n == 0:
        return "0"
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    while n:
        n, r = divmod(n, 36)
        out.append(chars[r])
    return "".join(reversed(out))
