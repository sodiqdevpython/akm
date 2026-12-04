"""J7 — moddiy-texnik baza (Buxoro viloyati AKMlar 2025 yil 9-oylik hisoboti, 7-ilova). TS tomoni: frontend
`lib/validation/engine.test.ts` («J7 — moddiy-texnik baza»)."""

from __future__ import annotations

from engine import TemplateInput, build_model, cell_kind, template_precheck, validate
from engine.precheck import precheck_errors

from ._helpers import default_settings, seed_tpl

SETTINGS = default_settings()

# Buxoro viloyat AKM bloki (1- va 4-qator — tizim hisoblaydi)
BUXORO = {
    "1.1": {
        "texnika.kompyuter": 57,
        "texnika.printer": 15,
        "texnika.skaner": 6,
        "texnika.boshqa": 32,
        "mebel.stol": 177,
        "mebel.stul": 449,
        "mebel.shkaf": 34,
        "mebel.stelaj": 206,
        "mebel.boshqa": 43,
        "internet.mavjud": "+",
    },
    "2": {
        "texnika.kompyuter": 37,
        "texnika.printer": 10,
        "texnika.skaner": 4,
        "texnika.boshqa": 16,
        "mebel.stol": 49,
        "mebel.stul": 50,
        "mebel.boshqa": 18,
    },
    "3": {
        "texnika.kompyuter": 20,
        "texnika.printer": 5,
        "texnika.skaner": 2,
        "texnika.boshqa": 16,
        "mebel.stol": 128,
        "mebel.stul": 399,
        "mebel.stelaj": 206,
        "mebel.boshqa": 25,
    },
    "4.1": {
        "texnika.kompyuter": 57,
        "texnika.printer": 13,
        "texnika.skaner": 3,
        "texnika.boshqa": 32,
        "mebel.stol": 177,
        "mebel.stul": 449,
        "mebel.shkaf": 34,
        "mebel.stelaj": 206,
        "mebel.boshqa": 43,
    },
    "4.2": {"texnika.printer": 2, "texnika.skaner": 3},
}


def run(values):
    return validate(TemplateInput(template=seed_tpl("J7"), values=values), SETTINGS).findings


def test_structure_matches_appendix_7():
    t = seed_tpl("J7")
    model = build_model(t)
    assert [r.code for r in model.rows] == ["1", "1.1", "1.2", "2", "3", "4", "4.1", "4.2"]
    assert len(model.leaf_columns) == 12
    assert cell_kind(model, "1", "texnika.kompyuter") == "computed"
    assert cell_kind(model, "1.1", "internet.mavjud") == "input"
    assert cell_kind(model, "2", "internet.mavjud") == "disabled"
    assert precheck_errors(template_precheck(t)) == []


def test_real_buxoro_values_have_no_findings():
    assert [f for f in run(BUXORO) if f["severity"] != "info"] == []


def test_condition_total_must_equal_balance():
    f = run({**BUXORO, "4.2": {"texnika.printer": 5, "texnika.skaner": 3}})
    assert any(x["ruleId"] == "J7-AUTO-EQ-4" and x["severity"] == "error" for x in f)


def test_staff_plus_users_must_equal_balance_warning():
    f = run({**BUXORO, "3": {**BUXORO["3"], "texnika.kompyuter": 25}})
    assert any(x["ruleId"] == "J7-R01" and x["severity"] == "warning" for x in f)


def test_fraction_is_error():
    f = run({**BUXORO, "1.1": {**BUXORO["1.1"], "texnika.kompyuter": 57.5}})
    assert any(x["ruleId"] == "J7-R02" for x in f)
