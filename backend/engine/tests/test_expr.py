"""Ifoda tili (`expr`): `audit.test.ts` dagi "ifodalar" bloki + `expr.ts` sarlavhasidagi bo'sh qiymat semantikasi.

a + b        — ikkalasi bo'sh bo'lsa bo'sh, biri bo'sh bo'lsa 0 deb olinadi (Excel yig'indisi kabi)
a * b, a / b — biri bo'sh bo'lsa bo'sh; nolga bo'lish → bo'sh
solishtirish — biri bo'sh bo'lsa "noma'lum" (None) → shart bajarilmagan hisoblanadi
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from engine import ExprError, check_expr, eval_expr, expr_identifiers, is_truthy


def env(**values: Any) -> Callable[[str], Any]:
    """Identifikator → qiymat; yo'q identifikator — bo'sh (None)."""
    return lambda name: values.get(name)


# ───────────────────────── audit.test.ts: ifodalar ─────────────────────────


def test_negation_of_unknown_condition_is_unknown():
    assert eval_expr("!(x > 0)", lambda _id: None) is None
    assert eval_expr("!(x > 0)", lambda _id: 5) is False


# ───────────────────────── qo'shish / ayirish ─────────────────────────


def test_add_both_filled():
    assert eval_expr("a + b", env(a=2, b=3)) == 5


@pytest.mark.parametrize(("values", "expected"), [({"a": 7}, 7), ({"b": 4}, 4), ({"a": 0}, 0)])
def test_add_one_empty_operand_gives_other_operand(values, expected):
    r = eval_expr("a + b", env(**values))
    assert r == expected
    assert r is not None


def test_add_both_empty_is_empty():
    assert eval_expr("a + b", env()) is None


def test_subtract_one_empty_operand_counts_as_zero():
    assert eval_expr("a - b", env(a=7)) == 7
    assert eval_expr("a - b", env(b=4)) == -4
    assert eval_expr("a - b", env()) is None


def test_add_chain_skips_empty_operands():
    assert eval_expr("a + b + c", env(a=1, c=5)) == 6
    assert eval_expr("a + b + c", env()) is None


def test_na_is_treated_as_empty():
    assert eval_expr("a + b", env(a="NA", b=3)) == 3
    assert eval_expr("a + b", env(a="NA", b="NA")) is None
    assert eval_expr("a * b", env(a="NA", b=3)) is None
    assert eval_expr("a > 0", env(a="NA")) is None


# ───────────────────────── ko'paytirish / bo'lish ─────────────────────────


def test_multiply_and_divide_filled():
    assert eval_expr("a * b", env(a=4, b=2.5)) == 10
    assert eval_expr("a / b", env(a=9, b=2)) == 4.5


@pytest.mark.parametrize("src", ["a * b", "a / b"])
@pytest.mark.parametrize("values", [{"a": 5}, {"b": 5}, {}])
def test_multiply_divide_with_empty_operand_is_empty(src, values):
    assert eval_expr(src, env(**values)) is None


def test_division_by_zero_is_empty():
    assert eval_expr("a / b", env(a=5, b=0)) is None
    assert eval_expr("a / 0", env(a=5)) is None
    assert eval_expr("fact / plan * 100", env(fact=3, plan=0)) is None


def test_zero_is_a_value_not_empty():
    assert eval_expr("a * b", env(a=0, b=5)) == 0
    assert eval_expr("a / b", env(a=0, b=5)) == 0
    assert eval_expr("a >= 0", env(a=0)) is True


# ───────────────────────── solishtirish ─────────────────────────


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("a > b", True),
        ("a >= b", True),
        ("a < b", False),
        ("a <= b", False),
        ("a == b", False),
        ("a != b", True),
        ("a == a", True),
        ("a >= a", True),
        ("a <= a", True),
        ("a < a", False),
        ("a > a", False),
        ("a != a", False),
    ],
)
def test_comparison_of_filled_operands(src, expected):
    assert eval_expr(src, env(a=5, b=3)) is expected


@pytest.mark.parametrize("op", ["==", "!=", "<", "<=", ">", ">="])
@pytest.mark.parametrize("values", [{"a": 5}, {"b": 5}, {}])
def test_comparison_with_empty_operand_is_unknown(op, values):
    r = eval_expr(f"a {op} b", env(**values))
    assert r is None
    assert is_truthy(r) is False  # shart bajarilmagan


def test_comparison_uses_tolerance_0_001():
    assert eval_expr("a == b", env(a=1.0005, b=1)) is True
    assert eval_expr("a == b", env(a=1.01, b=1)) is False
    assert eval_expr("a > b", env(a=1.0005, b=1)) is False
    assert eval_expr("a <= b", env(a=1.0005, b=1)) is True


# ───────────────────────── mantiqiy amallar ─────────────────────────


def test_or_treats_unknown_as_false():
    src = "posts > 0 || subs > 0"
    assert eval_expr(src, env(posts=5)) is True
    assert eval_expr(src, env(subs=10)) is True
    assert eval_expr(src, env(posts=0, subs=0)) is False
    assert is_truthy(eval_expr(src, env())) is False


def test_and_requires_both_known_and_true():
    src = "a > 0 && b > 0"
    assert eval_expr(src, env(a=1, b=1)) is True
    assert is_truthy(eval_expr(src, env(a=1))) is False
    assert eval_expr(src, env(a=1, b=0)) is False


def test_is_truthy():
    assert is_truthy(None) is False
    assert is_truthy(0) is False
    assert is_truthy(3) is True
    assert is_truthy(True) is True
    assert is_truthy(False) is False


# ───────────────────────── sintaksis ─────────────────────────


def test_precedence_parentheses_and_unary_minus():
    assert eval_expr("1 + 2 * 3", env()) == 7
    assert eval_expr("(1 + 2) * 3", env()) == 9
    assert eval_expr("10 - 4 - 3", env()) == 3
    assert eval_expr("-a + 5", env(a=2)) == 3
    assert eval_expr("-a", env()) is None
    assert eval_expr("plan * 3", env(plan=2600)) == 7800


def test_number_literals_accept_decimal_point_and_comma():
    assert eval_expr("1.5 + 1", env()) == 2.5
    assert eval_expr("1,5 + 1", env()) == 2.5


def test_identifier_may_contain_dots_and_digits():
    # "y2026.mablag.jami" — ustun yo'li; "kitob.nomda" — nuqtali identifikator
    assert eval_expr("y2026.mablag.jami > 0", {"y2026.mablag.jami": 3}.get) is True
    assert eval_expr("kitob.nomda + jurnal.nomda", {"kitob.nomda": 2, "jurnal.nomda": 5}.get) == 7
    assert expr_identifiers("kitob.nomda + jurnal.nomda") == ["kitob.nomda", "jurnal.nomda"]
    # raqamdan keyin harf kelsa — son emas, identifikator
    assert eval_expr("2a + 1", {"2a": 4}.get) == 5
    assert expr_identifiers("2a + 1") == ["2a"]


def test_expr_identifiers_are_unique_in_first_seen_order():
    assert expr_identifiers("b + a * b - 2") == ["b", "a"]
    assert expr_identifiers("1 + 9") == []


def test_numeric_strings_resolve_as_numbers_and_text_as_empty():
    assert eval_expr("a + 1", env(a="12")) == 13
    assert eval_expr("a + 1", env(a="matn")) == 1
    assert eval_expr("a * 2", env(a="matn")) is None


@pytest.mark.parametrize("src", ["a + (b", "b +", "a $ b", "", "a b", "(a + b))", "* a", "a +* b"])
def test_parse_errors_raise_expr_error(src):
    with pytest.raises(ExprError):
        eval_expr(src, env(a=1, b=2))


def test_expr_error_has_message():
    with pytest.raises(ExprError) as e:
        eval_expr("a + (b", env())
    assert str(e.value)


def test_check_expr_reports_syntax_and_unknown_identifiers():
    assert check_expr("a + b") == {"ok": True}
    assert check_expr("a + b", lambda name: name in ("a", "b")) == {"ok": True}
    bad = check_expr("a + (b")
    assert bad["ok"] is False
    assert bad["error"]
    unknown = check_expr("a + zz", lambda name: name == "a")
    assert unknown["ok"] is False
    assert "zz" in unknown["error"]
