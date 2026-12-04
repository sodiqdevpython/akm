"""TS dvigatel ↔ Python dvigatel: AYNAN moslik.

`fixtures/golden/engine-parity.json` ni frontenddagi TS dvigatel hosil qiladi
(`frontend/lib/validation/parity.test.ts`). Bu yerda har bir bo'lim Python dvigatel bilan qayta hisoblanadi va
natija qat'iy solishtiriladi: topilmalar tartibi, xabar matnlari, avto-tuzatishlar, qiymat muhrlari (stamp),
ball taqsimoti, hisoblangan jadval — hammasi.

Sonlar aniq (tolerantliksiz) solishtiriladi; faqat int/float farqi hisobga olinmaydi (JS'da bitta tur).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from engine import (
    KpiContext,
    TemplateInput,
    aggregate_grids,
    build_model,
    build_pyramid,
    campaign_score,
    cell_kind,
    cell_measure,
    cell_value_type,
    check_expr,
    column_label,
    combine_periods,
    compare_periods,
    compute_kpis,
    delta_of,
    delta_unit_of,
    eval_expr,
    expr_identifiers,
    fill_stats,
    finding_stamp,
    format_number,
    format_ref,
    format_value,
    is_empty,
    is_wildcard,
    justification_state,
    late_days,
    looks_composite,
    parse_input,
    parse_period,
    parse_ref,
    parse_row_formula,
    pct_change,
    period_end_index,
    period_label,
    period_short,
    period_title,
    periodicity_of,
    prepare,
    previous_stock_period,
    quality_index,
    quarter_key,
    rule_expression,
    rules_for,
    score_impacts,
    score_tone,
    split_cell_key,
    strip_template,
    sub_quarters,
    subscription_years,
    suggest_campaign_title,
    template_precheck,
    to_number_or_none,
    validate,
    value_to_input,
    values_equal,
    weighted_score,
)
from engine.expr import ExprError
from engine.seed import FIXTURES_DIR, seed_samples, seed_scoring_settings, seed_templates

pytestmark = pytest.mark.golden

GOLDEN_PATH = FIXTURES_DIR / "golden" / "engine-parity.json"
H1 = ["J1", "J2", "J3", "J4", "J5", "J6", "J9", "J10", "IR"]


@pytest.fixture(scope="module")
def golden() -> dict:
    with open(GOLDEN_PATH, encoding="utf-8") as f:
        return json.load(f)


TEMPLATES = seed_templates()
SETTINGS = seed_scoring_settings()
SAMPLES = seed_samples(TEMPLATES)


def tpl(code: str) -> dict:
    return next(t for t in TEMPLATES if t["code"] == code)


def sample(code: str, period: str) -> dict:
    return next(s for s in SAMPLES if s["code"] == code and s["period"] == period)


def resolve_template(spec: dict) -> dict:
    return tpl(spec["$seed"]) if "$seed" in spec else spec


def resolve_input(spec: dict) -> TemplateInput:
    """frontend/lib/validation/parity.test.ts → resolveInput bilan bir xil."""
    template = None
    values: dict = {}
    dynamic_rows = None
    period = None
    if spec.get("$sample"):
        code, per = spec["$sample"]
        s = sample(code, per)
        template, values, dynamic_rows, period = tpl(code), s["values"], s.get("dynamicRows"), per
    if spec.get("template"):
        template = resolve_template(spec["template"])
    return TemplateInput(
        template=template,  # type: ignore[arg-type]
        values=spec["values"] if spec.get("values") is not None else values,
        dynamic_rows=spec["dynamicRows"] if spec.get("dynamicRows") is not None else dynamic_rows,
        attachments=spec.get("attachments"),
        period=spec["period"] if spec.get("period") is not None else period,
    )


# ───────────── qat'iy solishtirish ─────────────


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def jsonable(v: Any) -> Any:
    """JS `JSON.parse(JSON.stringify(v))` ga mos: NaN/∞ → None, kortej → ro'yxat."""
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    return v


def diff(py: Any, js: Any, path: str = "$", out: list[str] | None = None, limit: int = 12) -> list[str]:
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if isinstance(js, dict) and isinstance(py, dict):
        for k in js.keys() | py.keys():
            if k not in py:
                out.append(f"{path}.{k}: Python'da yo'q (TS: {js[k]!r})")
            elif k not in js:
                out.append(f"{path}.{k}: TS'da yo'q (Python: {py[k]!r})")
            else:
                diff(py[k], js[k], f"{path}.{k}", out, limit)
            if len(out) >= limit:
                break
    elif isinstance(js, list) and isinstance(py, list):
        if len(js) != len(py):
            out.append(f"{path}: uzunlik Python {len(py)} ≠ TS {len(js)}")
        for i, (a, b) in enumerate(zip(py, js, strict=False)):
            diff(a, b, f"{path}[{i}]", out, limit)
            if len(out) >= limit:
                break
    elif _is_num(js) and _is_num(py):
        if float(py) != float(js):
            out.append(f"{path}: Python {py!r} ≠ TS {js!r}")
    elif type(js) is not type(py) or js != py:
        out.append(f"{path}: Python {py!r} ≠ TS {js!r}")
    return out


def assert_same(py: Any, js: Any, label: str = "") -> None:
    problems = diff(jsonable(py), js)
    assert not problems, f"{label}\n  " + "\n  ".join(problems)


def catching(fn: Any) -> dict:
    try:
        return {"out": fn()}
    except (ExprError, ValueError) as e:
        return {"error": str(e)}


# ───────────── seed ─────────────


def test_seed_templates_identical(golden: dict) -> None:
    assert_same(TEMPLATES, golden["seed"]["templates"], "seedTemplates()")


def test_seed_samples_identical(golden: dict) -> None:
    assert_same(SAMPLES, golden["seed"]["samples"], "seedSamples()")


def test_seed_settings_identical(golden: dict) -> None:
    assert_same(SETTINGS, golden["seed"]["settings"], "seedScoringSettings()")


# ───────────── tekshiruv holatlari ─────────────


def run_case(spec: dict) -> dict:
    settings = spec.get("settings") or SETTINGS
    res = validate(
        resolve_input(spec["current"]),
        settings,
        previous=resolve_input(spec["previous"]) if spec.get("previous") else None,
        sub_periods=[resolve_input(s) for s in spec.get("subPeriods") or []],
        related=[resolve_input(s) for s in spec.get("related") or []],
    )
    just = spec.get("justifications") or []
    impacts = score_impacts(res.findings, settings, just)
    by_key = {j["findingKey"]: j for j in just}
    light = bool(spec.get("light"))
    return {
        "findings": res.findings,
        "ruleErrors": [e.to_dict() for e in res.rule_errors],
        "score": impacts["score"],
        "byKey": impacts["byKey"],
        "bySeverity": impacts["bySeverity"],
        "justificationStates": {f["key"]: justification_state(by_key[f["key"]], f) for f in res.findings if f["key"] in by_key},
        "mismatches": [{"row": m.row, "col": m.col, "stored": m.stored, "computed": m.computed} for m in res.data.grid.mismatches],
        "fill": fill_stats(res.data.model, res.data.raw).to_dict(),
        "rules": [[r["id"], r["type"], r["severity"], r.get("penalty")] for r in rules_for(res.data)],
        "resolved": None if light else res.data.grid.values,
        "pyramid": None if light else build_pyramid(res.data),
    }


def _case_ids() -> list[str]:
    with open(GOLDEN_PATH, encoding="utf-8") as f:
        return [c["spec"]["name"] for c in json.load(f)["cases"]]


CASE_NAMES = _case_ids()


@pytest.mark.parametrize("index", range(len(CASE_NAMES)), ids=CASE_NAMES)
def test_validate_case(golden: dict, index: int) -> None:
    case = golden["cases"][index]
    assert_same(run_case(case["spec"]), case["out"], case["spec"]["name"])


def test_cases_cover_every_rule_type(golden: dict) -> None:
    from engine import RULE_TYPES

    hit = {f["ruleType"] for c in golden["cases"] for f in c["out"]["findings"]}
    assert sorted(set(RULE_TYPES) - hit) == []


# ───────────── model ─────────────


def model_dump(m: Any) -> dict:
    return {
        "leafColumns": [
            {
                "path": c.path,
                "key": c.key,
                "parentPath": c.parent_path,
                "labels": c.labels,
                "valueType": c.value_type,
                "decimals": c.decimals,
                "unit": c.unit,
                "measure": c.measure,
                "computed": c.computed,
                "historical": c.historical,
                "required": c.required,
                "index": c.index,
                "label": column_label(m, c.path),
            }
            for c in m.leaf_columns
        ],
        "rows": [
            {
                "code": r.code,
                "depth": r.depth,
                "parentCode": r.parent_code,
                "childCodes": r.child_codes,
                "isLeaf": r.is_leaf,
                "measure": r.measure,
                "valueType": r.value_type,
                "isAuto": r.is_auto,
                "isFormula": r.is_formula,
                "dynamic": r.dynamic,
                "index": r.index,
            }
            for r in m.rows
        ],
        "headerRows": [
            [{"label": h.label, "path": h.path, "colSpan": h.col_span, "rowSpan": h.row_span, "isLeaf": h.is_leaf} for h in row]
            for row in m.header_rows
        ],
        "cells": [
            [[cell_kind(m, r.code, c.path), cell_value_type(m, r.code, c.path), cell_measure(m, r.code, c.path)] for c in m.leaf_columns]
            for r in m.rows
        ],
    }


def test_models(golden: dict) -> None:
    for x in golden["models"]:
        m = build_model(resolve_template(x["template"]), x.get("dynamicRows"))
        assert_same(model_dump(m), x["out"], f"model {x['name']}")


# ───────────── ifoda tili ─────────────


def test_expressions(golden: dict) -> None:
    env = golden["expr"]["env"]
    for c in golden["expr"]["cases"]:
        src = c["src"]
        got = {
            "src": src,
            "eval": catching(lambda src=src: eval_expr(src, env.get)),
            "ids": catching(lambda src=src: expr_identifiers(src)),
            "check": check_expr(src),
            "checkKnown": check_expr(src, lambda i: i in env),
        }
        assert_same(got, c, f"ifoda {src!r}")


# ───────────── sonlar, muhrlar, qiymatlar ─────────────


def test_number_formatting(golden: dict) -> None:
    for c in golden["numbers"]:
        n = c["n"]
        got = {
            "n": n,
            "plain": format_number(n),
            "d0": format_number(n, 0),
            "d1": format_number(n, 1),
            "d2": format_number(n, 2),
            "value": format_value(n),
            "input": value_to_input(n),
            "stamp": finding_stamp(n, None, [n]),
        }
        assert_same(got, c, f"son {n!r}")


def test_stamps(golden: dict) -> None:
    for c in golden["stamps"]:
        assert finding_stamp(c["actual"], c["expected"], c["cells"]) == c["out"], c


def test_values(golden: dict) -> None:
    v = golden["values"]
    for c in v["parseInput"]:
        assert_same(parse_input(c["raw"], c["type"]), c["out"], f"parseInput({c['raw']!r}, {c['type']!r})")
    for c in v["strings"]:
        got = {"raw": c["raw"], "number": to_number_or_none(c["raw"]), "composite": looks_composite(c["raw"]), "empty": is_empty(c["raw"])}
        assert_same(got, c, f"satr {c['raw']!r}")
    for c in v["cells"]:
        x = c.get("v")
        got = {"empty": is_empty(x), "text": format_value(x), "text2": format_value(x, 2), "input": value_to_input(x)}
        assert_same(got, {k: c[k] for k in got}, f"katak {x!r}")
    for c in v["equal"]:
        assert values_equal(c.get("a"), c.get("b")) is c["out"], c
    for c in v["pct"]:
        assert_same(pct_change(c["a"], c["b"]), c["out"], f"pctChange {c}")


def test_refs(golden: dict) -> None:
    for c in golden["refs"]:
        ref = c["ref"]
        own, bare = parse_ref(ref, "J9"), parse_ref(ref)
        row, col = split_cell_key(ref)
        got = {
            "ref": ref,
            "own": {"template": own.template, "row": own.row, "col": own.col},
            "bare": {"template": bare.template, "row": bare.row, "col": bare.col},
            "strip": strip_template(ref),
            "wildcard": is_wildcard(ref),
            "split": {"row": row, "col": col},
            "fmt": [format_ref("J1", ref, "a.b"), format_ref(None, ref, None), format_ref("J1", ref)],
        }
        assert_same(got, c, f"manzil {ref!r}")


def test_row_formulas(golden: dict) -> None:
    for c in golden["rowFormulas"]:
        got = [{"sign": s, "code": code} for s, code in parse_row_formula(c["src"])]
        assert_same(got, c["out"], f"qator formulasi {c['src']!r}")


# ───────────── davrlar ─────────────


def _period_dict(p: str) -> dict:
    parsed = parse_period(p)
    return {"year": parsed.year, "kind": parsed.kind, "n": parsed.n}


def test_periods(golden: dict) -> None:
    p = golden["periods"]
    for c in p["good"]:
        x = c["p"]
        got = {
            "p": x,
            "parsed": _period_dict(x),
            "title": period_title(x),
            "short": period_short(x),
            "periodicity": periodicity_of(x),
            "endIndex": period_end_index(x),
            "prevStock": previous_stock_period(x),
            "subQuarters": sub_quarters(x),
            "suggest": suggest_campaign_title(x),
            "label": period_label(x),
            "subsYears": subscription_years(x),
        }
        assert_same(got, c, f"davr {x}")
    for c in p["bad"]:
        x = c["p"]
        got = {"p": x, "parsed": catching(lambda x=x: _period_dict(x)), "label": period_label(x), "subsYears": subscription_years(x)}
        assert_same(got, c, f"noto'g'ri davr {x!r}")
    for c in p["compare"]:
        r = compare_periods(c["a"], c["b"])
        assert (r > 0) - (r < 0) == c["out"], c
    for c in p["quarterKeys"]:
        assert quarter_key(c["i"]) == c["out"]


# ───────────── ball ─────────────


def test_scoring(golden: dict) -> None:
    s = golden["scoring"]
    for c in s["late"]:
        assert late_days(c["submittedAt"], c["deadline"]) == c["out"], c
    for c in s["campaign"]:
        opts = c.get("opts") or {}
        assert_same(weighted_score(c["parts"], SETTINGS), c["weighted"], f"weightedScore {c['parts']}")
        got = campaign_score(
            c["parts"], SETTINGS, late_days=opts.get("lateDays"), return_count=opts.get("returnCount"), late_policy=c.get("latePolicy")
        )
        assert_same(got, c["out"], f"campaignScore {c['parts']} {opts}")
    for c in s["quality"]:
        assert_same(quality_index(c["completeness"], c["consistency"], c["timeliness"], SETTINGS), c["out"], f"qualityIndex {c}")
    for c in s["tone"]:
        assert score_tone(c["score"]) == c["out"], c


# ───────────── KPI ─────────────


def test_kpis(golden: dict) -> None:
    h1 = {c: prepare(resolve_input({"$sample": [c, "2026-H1"]})).grid.values for c in H1}
    for c in golden["kpi"]["contexts"]:
        ctx = c["ctx"]
        got = compute_kpis(
            KpiContext(
                data=h1 if ctx["data"] == "$h1" else ctx["data"],
                population=ctx.get("population"),
                submissions=ctx.get("submissions"),
                quality_index=ctx.get("qualityIndex"),
                period=ctx.get("period"),
            )
        )
        assert_same(got, c["out"], f"KPI {ctx.get('period')}")
    for c in golden["kpi"]["deltas"]:
        assert delta_unit_of(c["code"]) == c["unit"]
        assert_same(delta_of(c["a"], c["b"], c["unit"]), c["out"], f"deltaOf {c}")


# ───────────── yig'ish ─────────────


def test_aggregation(golden: dict) -> None:
    a = golden["aggregation"]
    for c in a["aggregate"]:
        got = aggregate_grids(build_model(resolve_template(c["template"])), c["grids"])
        assert_same(got, c["out"], f"aggregateGrids {c['name']}")
    for c in a["combine"]:
        got = combine_periods(build_model(resolve_template(c["template"])), c["grids"])
        assert_same(got, c["out"], f"combinePeriods {c['name']}")


# ───────────── e'lon oldi tekshiruvi, qoida ifodalari ─────────────


def test_precheck(golden: dict) -> None:
    for c in golden["precheck"]:
        got = template_precheck(
            resolve_template(c["template"]),
            templates=TEMPLATES if c.get("withTemplates") else None,
            settings=SETTINGS if c.get("withSettings") else None,
            values=c.get("values"),
        )
        assert_same(got, c["out"], f"precheck {c['name']}")


def test_rule_expressions(golden: dict) -> None:
    for c in golden["describe"]:
        assert rule_expression(c["rule"], c["code"]) == c["out"], c["rule"]["id"]


def test_rename_template_code(golden: dict) -> None:
    from engine import rename_template_code

    for c in golden["renameCode"]:
        source = resolve_template(c["template"])
        before = json.dumps(source, sort_keys=True)
        out = rename_template_code(source, c["code"])
        got = {"code": out["code"], "rules": out["rules"], "autoRuleOverrides": out.get("autoRuleOverrides")}
        assert_same(got, c["out"], f"renameTemplateCode {c['name']}")
        assert json.dumps(source, sort_keys=True) == before, "kirish shabloni o'zgartirilmasligi kerak"


def test_golden_file_matches_frontend() -> None:
    """Backend nusxasi frontenddagi asl fayl bilan bir xil (frontend papkasi yonida bo'lsa)."""
    import hashlib

    front = Path(__file__).resolve().parents[4] / "frontend" / "seed"
    if not front.exists():
        pytest.skip("frontend papkasi yo'q (alohida deploy) — solishtirish o'tkazib yuborildi")

    def digest(p: Path) -> str:
        return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

    for src, dst in {
        "report-templates.json": "report-templates.json",
        "expected-findings.json": "expected-findings.json",
        "golden/engine-parity.json": "golden/engine-parity.json",
    }.items():
        assert digest(front / src) == digest(FIXTURES_DIR / dst), f"{dst} eskirgan — `python scripts/sync_fixtures.py`"
