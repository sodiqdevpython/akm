"""Kichik ifoda tili: hisoblanadigan ustunlar ("kitob.nomda + jurnal.nomda"),
shartlar ("posts > 0 || subs > 0") va solishtirish operandlari ("plan * 3") uchun.

Bo'sh qiymat semantikasi:
    a + b        — ikkalasi bo'sh bo'lsa bo'sh, biri bo'sh bo'lsa 0 deb olinadi (Excel yig'indisi kabi)
    a * b, a / b — biri bo'sh bo'lsa bo'sh; nolga bo'lish → bo'sh
    solishtirish — biri bo'sh bo'lsa "noma'lum" (None) → shart bajarilmagan hisoblanadi
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from .jscompat import JS_WS_CHARS, is_number, num_to_str
from .values import is_na, is_pair, to_number_or_none


class ExprError(ValueError):
    """Formulani tahlil qilib bo'lmadi (xabar foydalanuvchiga ko'rsatiladi)."""


# Server himoyasi (TS versiyasida bunday cheklov yo'q): haddan tashqari uzun yoki chuqur formula Python'da
# rekursiya chegarasiga yetib, so'rovni yiqitishi mumkin. Real formulalar 10–20 elementdan oshmaydi.
MAX_TOKENS = 400
MAX_NESTING = 60


# AST: ("num", v) | ("id", name) | ("un", op, e) | ("bin", op, l, r)
Node = tuple

_OPS = ("||", "&&", "==", "!=", "<=", ">=", "<", ">", "+", "-", "*", "/", "(", ")", "!")
_WS = frozenset(JS_WS_CHARS)
_DIGITS = frozenset("0123456789")
_NUM_CHARS = frozenset("0123456789.,")
_ID_START = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_")
_ID_CHARS = _ID_START | _DIGITS | {"."}


def _number_literal(text: str) -> float:
    """JS `Number("1.5")`: "1." → 1, "1.2.3" → NaN."""
    s = text.replace(",", ".", 1)
    head, dot, tail = s.partition(".")
    if head.isdigit() and head.isascii() and (not dot or tail == "" or (tail.isdigit() and tail.isascii())):
        return float(s)
    return math.nan


def _tokenize(src: str) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch in _WS:
            i += 1
            continue
        op = next((o for o in _OPS if src.startswith(o, i)), None)
        if op:
            out.append(("op", op))
            i += len(op)
            continue
        if ch in _DIGITS:
            j = i
            while j < n and src[j] in _NUM_CHARS:
                j += 1
            # "1.2" raqam; lekin "y2026.mablag" identifikator — raqamdan keyin harf kelsa identifikator
            if j < n and src[j] in _ID_START:
                while j < n and src[j] in _ID_CHARS:
                    j += 1
                out.append(("id", src[i:j]))
            else:
                out.append(("num", _number_literal(src[i:j])))
            i = j
            continue
        if ch in _ID_START:
            j = i
            while j < n and src[j] in _ID_CHARS:
                j += 1
            out.append(("id", src[i:j]))
            i = j
            continue
        raise ExprError(f'Formulada kutilmagan belgi: "{ch}" ({i + 1}-o\'rin)')
    if len(out) > MAX_TOKENS:
        raise ExprError(f"Formula juda uzun (ko'pi bilan {MAX_TOKENS} ta element)")
    return out


def _tok_text(tok: tuple[str, Any]) -> str:
    return num_to_str(tok[1]) if tok[0] == "num" else str(tok[1])


class _Parser:
    def __init__(self, toks: list[tuple[str, Any]]):
        self.toks = toks
        self.i = 0
        self.depth = 0

    def _enter(self) -> None:
        self.depth += 1
        if self.depth > MAX_NESTING:
            raise ExprError(f"Formula juda murakkab (ichma-ich daraja {MAX_NESTING} dan oshmasligi kerak)")

    def parse(self) -> Node:
        n = self._or()
        if self.i < len(self.toks):
            raise ExprError(f'Formula oxirida ortiqcha belgi: "{_tok_text(self.toks[self.i])}"')
        return n

    def _is_op(self, *ops: str) -> bool:
        if self.i >= len(self.toks):
            return False
        k, v = self.toks[self.i]
        return k == "op" and v in ops

    def _take(self) -> tuple[str, Any] | None:
        if self.i >= len(self.toks):
            self.i += 1
            return None
        t = self.toks[self.i]
        self.i += 1
        return t

    def _or(self) -> Node:
        left = self._and()
        while self._is_op("||"):
            self._take()
            left = ("bin", "||", left, self._and())
        return left

    def _and(self) -> Node:
        left = self._cmp()
        while self._is_op("&&"):
            self._take()
            left = ("bin", "&&", left, self._cmp())
        return left

    def _cmp(self) -> Node:
        left = self._add()
        if self._is_op("==", "!=", "<=", ">=", "<", ">"):
            op = self._take()[1]  # type: ignore[index]
            return ("bin", op, left, self._add())
        return left

    def _add(self) -> Node:
        left = self._mul()
        while self._is_op("+", "-"):
            op = self._take()[1]  # type: ignore[index]
            left = ("bin", op, left, self._mul())
        return left

    def _mul(self) -> Node:
        left = self._unary()
        while self._is_op("*", "/"):
            op = self._take()[1]  # type: ignore[index]
            left = ("bin", op, left, self._unary())
        return left

    def _unary(self) -> Node:
        if self._is_op("-", "!"):
            op = self._take()[1]  # type: ignore[index]
            self._enter()
            node = ("un", op, self._unary())
            self.depth -= 1
            return node
        return self._primary()

    def _primary(self) -> Node:
        t = self._take()
        if t is None:
            raise ExprError("Formula to'liq emas")
        kind, v = t
        if kind == "num":
            return ("num", v)
        if kind == "id":
            return ("id", v)
        if v == "(":
            self._enter()
            e = self._or()
            self.depth -= 1
            if not self._is_op(")"):
                raise ExprError('Yopuvchi qavs ")" yetishmaydi')
            self._take()
            return e
        raise ExprError(f'Kutilmagan belgi: "{v}"')


_cache: dict[str, Node] = {}


def parse_expr(src: str) -> Node:
    n = _cache.get(src)
    if n is None:
        n = _Parser(_tokenize(src)).parse()
        if len(_cache) > 2000:
            _cache.clear()
        _cache[src] = n
    return n


def expr_identifiers(src: str) -> list[str]:
    """Formuladagi identifikatorlar (birinchi uchrash tartibida, takrorsiz)."""
    out: dict[str, None] = {}

    def walk(n: Node) -> None:
        if n[0] == "id":
            out.setdefault(n[1])
        elif n[0] == "un":
            walk(n[2])
        elif n[0] == "bin":
            walk(n[2])
            walk(n[3])

    walk(parse_expr(src))
    return list(out)


def check_expr(src: str, known: Callable[[str], bool] | None = None) -> dict:
    """Formulani sintaktik tekshirish (konstruktor uchun): {"ok": True} yoki {"ok": False, "error": ...}."""
    try:
        ids = expr_identifiers(src)
        if known:
            unknown = [i for i in ids if not known(i)]
            if unknown:
                return {"ok": False, "error": f"Noma'lum ustun: {', '.join(unknown)}"}
        return {"ok": True}
    except ExprError as e:
        return {"ok": False, "error": str(e)}


def _to_expr_value(v: Any) -> Any:
    if v is None or is_na(v):
        return None
    if isinstance(v, bool):
        return None
    if is_number(v):
        return float(v)
    if is_pair(v):
        return v
    if isinstance(v, str):
        return to_number_or_none(v)
    return None


def _truthy(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if is_number(v):
        return v != 0
    return v["a"] is not None or v["b"] is not None


def _add_values(left: Any, right: Any, sign: int) -> Any:
    if left is None and right is None:
        return None
    if is_pair(left) or is_pair(right):
        lp = left if is_pair(left) else ({"a": None, "b": None} if left is None else None)
        rp = right if is_pair(right) else ({"a": None, "b": None} if right is None else None)
        if lp is None or rp is None:
            return None

        def comp(x: Any, y: Any) -> Any:
            if x is None and y is None:
                return None
            return (0.0 if x is None else float(x)) + sign * (0.0 if y is None else float(y))

        return {"a": comp(lp["a"], rp["a"]), "b": comp(lp["b"], rp["b"])}
    if isinstance(left, bool) or isinstance(right, bool):
        return None
    return (0.0 if left is None else left) + sign * (0.0 if right is None else right)


def _cmp(op: str, left: Any, right: Any) -> bool | None:
    if not is_number(left) or not is_number(right):
        return None
    eps = 0.001
    if op == "==":
        return abs(left - right) <= eps
    if op == "!=":
        return abs(left - right) > eps
    if op == "<":
        return left < right - eps
    if op == "<=":
        return left <= right + eps
    if op == ">":
        return left > right + eps
    if op == ">=":
        return left >= right - eps
    return None


def eval_expr(src: str | Node, resolve: Callable[[str], Any]) -> Any:
    """Ifodani hisoblaydi. Natija: son | juftlik | bool | None (bo'sh / noma'lum)."""
    node = parse_expr(src) if isinstance(src, str) else src

    def ev(n: Node) -> Any:
        t = n[0]
        if t == "num":
            return n[1]
        if t == "id":
            return _to_expr_value(resolve(n[1]))
        if t == "un":
            v = ev(n[2])
            if n[1] == "!":
                # noma'lum (bo'sh) shartning inkori ham noma'lum — "shart bajarilmagan" hisoblanadi
                return None if v is None else not _truthy(v)
            return -v if is_number(v) else None
        op = n[1]
        if op == "||":
            return _truthy(ev(n[2])) or _truthy(ev(n[3]))
        if op == "&&":
            return _truthy(ev(n[2])) and _truthy(ev(n[3]))
        left = ev(n[2])
        right = ev(n[3])
        if op == "+":
            return _add_values(left, right, 1)
        if op == "-":
            return _add_values(left, right, -1)
        if op in ("*", "/"):
            if not is_number(left) or not is_number(right):
                return None
            if op == "/":
                return None if right == 0 else left / right
            return left * right
        return _cmp(op, left, right)

    return ev(node)


def is_truthy(v: Any) -> bool:
    return _truthy(v)


def resolve_column_ident(ident: str, parent_path: str, exists: Callable[[str], bool]) -> str | None:
    """Hisoblanadigan ustun formulasidagi identifikatorni yo'lga aylantiradi:
    avval ota ustun ichida (nisbiy: J2 "yosh.jami" = "y6_15 + …"), keyin mutlaq yo'l."""
    if parent_path:
        rel = f"{parent_path}.{ident}"
        if exists(rel):
            return rel
    if exists(ident):
        return ident
    return None
