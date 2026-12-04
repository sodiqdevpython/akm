"""Dvigatel chaqiruvlari: tekshirilgan kirish → JSON javob. View'lar faqat shu funksiyalarni chaqiradi.

6-bosqichda (`submissions`) saqlash va yuborish ham aynan shu funksiyalar orqali baholanadi —
server natijasi asosiy, frontend yuborgan ballga ishonilmaydi.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

import engine
from engine import (
    KPIS,
    RULE_TYPE_LABELS,
    KpiContext,
    TemplateInput,
    ValidateResult,
    build_pyramid,
    campaign_score,
    compute_kpis,
    fill_share,
    fill_stats,
    precheck_errors,
    score_impacts,
    template_precheck,
    validate,
    validate_set_full,
)
from engine.seed import seed_scoring_settings


@lru_cache(maxsize=1)
def _default_settings() -> dict:
    return seed_scoring_settings()


def default_settings() -> dict:
    """Standart ball sozlamalari (seed). 5-bosqichda e'lonning `scoring_snapshot` i ishlatiladi."""
    return _default_settings()


def clean(v: Any) -> Any:
    """Javobni JSON'ga tayyorlaydi: butun qiymatli float → int (JS'dagi kabi), NaN/∞ → null."""
    if isinstance(v, float):
        if not math.isfinite(v):
            return None
        return int(v) if v.is_integer() and abs(v) < 2**53 else v
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    return v


def to_input(d: dict) -> TemplateInput:
    return TemplateInput(
        template=d["template"],
        values=d["values"],
        dynamic_rows=d.get("dynamicRows"),
        attachments=d.get("attachments"),
        period=d.get("period"),
    )


def blocks_submit(severity: str, settings: dict) -> bool:
    """Shu jiddiylikdagi topilma yuborishni to'xtatadimi: sozlamalardagi `blocksSubmit` bayrog'i; bayroq berilmagan bo'lsa —
    faqat `block`. Hisobotni yuborish (`apps/submissions`) ham shu qoidadan foydalanadi."""
    conf = (settings.get("severity") or {}).get(severity) or {}
    flag = conf.get("blocksSubmit")
    return bool(flag) if flag is not None else severity == "block"


def result_payload(res: ValidateResult, settings: dict, justifications: list[dict], include: set[str]) -> dict:
    """Bitta shakl natijasi. `canSubmit` — invariant 5: bloklovchi xato bo'lsa yoki shakl bo'sh bo'lsa yuborib bo'lmaydi."""
    impacts = score_impacts(res.findings, settings, justifications)
    fill = fill_stats(res.data.model, res.data.raw)
    counts = dict.fromkeys(engine.SEVERITIES, 0)
    for f in res.findings:
        if f["severity"] in counts:
            counts[f["severity"]] += 1
    out: dict[str, Any] = {
        "templateCode": res.data.template["code"],
        "findings": res.findings,
        "score": impacts["score"],
        "impacts": {"byKey": impacts["byKey"], "bySeverity": impacts["bySeverity"]},
        "counts": counts,
        "ruleErrors": [e.to_dict() for e in res.rule_errors],
        "fill": {**fill.to_dict(), "share": fill_share(fill)},
        "canSubmit": not any(blocks_submit(f["severity"], settings) for f in res.findings),
    }
    if "resolved" in include:
        out["resolved"] = res.data.grid.values
    if "pyramid" in include:
        out["pyramid"] = build_pyramid(res.data)
    return out


def run_validate(data: dict) -> dict:
    settings = data["settings"]
    res = validate(
        to_input(data["current"]),
        settings,
        previous=to_input(data["previous"]) if data.get("previous") else None,
        sub_periods=[to_input(x) for x in data.get("subPeriods") or []],
        related=[to_input(x) for x in data.get("related") or []],
    )
    out = result_payload(res, settings, data.get("justifications") or [], set(data.get("include") or []))
    out["engine"] = {"version": engine.__version__}
    return clean(out)


def run_validate_set(data: dict) -> dict:
    settings = data["settings"]
    inputs = [to_input(x) for x in data["inputs"]]
    previous = {code: to_input(x) for code, x in (data.get("previous") or {}).items()}
    sub_periods = {code: [to_input(x) for x in xs] for code, xs in (data.get("subPeriods") or {}).items()}
    justifications = data.get("justifications") or {}
    include = set(data.get("include") or [])
    full = validate_set_full(inputs, settings, previous=previous, sub_periods=sub_periods)  # type: ignore[arg-type]
    results = {code: result_payload(res, settings, justifications.get(code) or [], include) for code, res in full.items()}

    campaign = data.get("campaign") or {}
    weights = settings.get("templateWeights") or {}
    parts = [
        {"code": code, "score": r["score"]["total"], **({"weight": weights[code]} if code in weights else {})}
        for code, r in results.items()
    ]
    total = campaign_score(
        parts,
        settings,
        late_days=campaign.get("lateDays"),
        return_count=campaign.get("returnCount"),
        late_policy=campaign.get("latePolicy"),
    )
    return clean(
        {
            "results": results,
            "campaignScore": total,
            "canSubmit": all(r["canSubmit"] for r in results.values()) if results else False,
            "engine": {"version": engine.__version__},
        }
    )


def run_precheck(data: dict) -> dict:
    issues = template_precheck(
        data["template"],
        templates=data.get("templates") or None,
        settings=data["settings"] if data.get("run", True) else None,
        values=data.get("values"),
        dynamic_rows=data.get("dynamicRows"),
    )
    errors = precheck_errors(issues)
    return clean({"issues": issues, "errors": len(errors), "warnings": len(issues) - len(errors), "ok": not errors})


def run_kpi(data: dict) -> dict:
    values = compute_kpis(
        KpiContext(
            data=data["data"],
            population=data.get("population"),
            submissions=data.get("submissions"),
            quality_index=data.get("qualityIndex"),
            period=data.get("period"),
        )
    )
    return clean({"kpis": values})


def engine_meta() -> dict:
    return clean(
        {
            "version": engine.__version__,
            "ruleTypes": [{"type": t, "label": RULE_TYPE_LABELS[t]} for t in engine.RULE_TYPES],
            "severities": list(engine.SEVERITIES),
            "kpis": [k.to_dict() for k in KPIS],
            "defaultSettings": default_settings(),
        }
    )
