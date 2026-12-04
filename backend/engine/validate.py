"""Tekshiruv dvigateli — Django'dan mustaqil sof Python.

Kirish: shablon(lar), joriy qiymatlar, oldingi davr, yig'ma davr choraklari, sozlamalar.
Chiqish: topilmalar ro'yxati (ball — `engine.scoring`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .autorules import effective_rules
from .context import Finding, Rule, RuleContext, ScoringSettings, TemplateData
from .model import RowNode, Template, TemplateModel, build_model
from .resolve import resolve_grid
from .rules import evaluator_for
from .values import ValueGrid


@dataclass
class TemplateInput:
    template: Template
    values: ValueGrid
    dynamic_rows: dict[str, list[RowNode]] | None = None
    attachments: list[dict] | None = None
    period: str | None = None


@dataclass
class RuleError:
    """Bajarilmagan (istisno otgan) qoida — diagnostika uchun (konstruktordagi «Buzuq» belgisi, e'lon oldi tekshiruvi)."""

    rule_id: str
    message: str

    def to_dict(self) -> dict:
        return {"ruleId": self.rule_id, "message": self.message}


@dataclass
class ValidateResult:
    findings: list[Finding]
    data: TemplateData
    rule_errors: list[RuleError] = field(default_factory=list)


def get_model(template: Template, dynamic_rows: dict[str, list[RowNode]] | None = None) -> TemplateModel:
    return build_model(template, dynamic_rows)


def prepare(t: TemplateInput) -> TemplateData:
    model = get_model(t.template, t.dynamic_rows)
    return TemplateData(
        template=t.template,
        model=model,
        raw=t.values,
        grid=resolve_grid(model, t.values),
        period=t.period,
        attachments=t.attachments,
    )


_Prepared = dict[int, TemplateData]


def _prepare_shared(t: TemplateInput, cache: _Prepared | None) -> TemplateData:
    """Kontekst (qo'shni shakllar, oldingi davr, choraklar) faqat o'qiladi — bitta chaqiruv ichida qayta
    tayyorlanmaydi (validate_set 9 ta shaklni tekshirganda har biri qolgan 8 tasiga kontekst bo'ladi)."""
    if cache is None:
        return prepare(t)
    hit = cache.get(id(t))
    if hit is None:
        hit = prepare(t)
        cache[id(t)] = hit
    return hit


def _build_context(
    current: TemplateInput,
    settings: ScoringSettings,
    previous: TemplateInput | None,
    sub_periods: list[TemplateInput] | None,
    related: list[TemplateInput] | None,
    cache: _Prepared | None = None,
) -> RuleContext:
    cur = _prepare_shared(current, cache)
    rel: dict[str, TemplateData] = {}
    for r in related or []:
        rel[r.template["code"]] = _prepare_shared(r, cache)
    rel[cur.template["code"]] = cur
    return RuleContext(
        cur=cur,
        settings=settings,
        prev=_prepare_shared(previous, cache) if previous else None,
        sub_periods=[_prepare_shared(s, cache) for s in (sub_periods or [])],
        related=rel,
    )


def rules_for(data: TemplateData) -> list[Rule]:
    # dinamik qatorlar ham daraxt qoidalariga kirsin
    merged = [r.node for r in data.model.rows if r.parent_code is None]
    return effective_rules(data.template, merged if merged else (data.template.get("rows") or []))


def _run_rules(rules: list[Rule], ctx: RuleContext, errors: dict[str, RuleError]) -> dict[str, list[Finding]]:
    out: dict[str, list[Finding]] = {}
    for rule in rules:
        ev = evaluator_for(rule)
        if ev is None:
            continue
        rule_id = rule.get("id")
        try:
            out[rule_id] = ev(rule, ctx)  # type: ignore[index]
            errors.pop(rule_id, None)  # type: ignore[arg-type]
        except Exception as e:
            # noto'g'ri yozilgan qoida butun tekshiruvni to'xtatmasin — lekin xato yashirilmaydi:
            # chaqiruvchiga qaytariladi
            errors[rule_id] = RuleError(rule_id, str(e))  # type: ignore[index,arg-type]
            out[rule_id] = []  # type: ignore[index]
    return out


def _collect(by_rule: dict[str, list[Finding]], rules: list[Rule]) -> list[Finding]:
    found: list[Finding] = []
    for r in rules:
        found.extend(by_rule.get(r.get("id")) or [])  # type: ignore[arg-type]
    # qo'lda yozilgan "no_composite" qoidasi bor joyda global sonli-format topilmasi takrorlanmasin
    manual_blocks = {f["where"] for f in found if f["ruleType"] == "format" and not f.get("auto")}
    return [f for f in found if not (f.get("auto") and f["ruleType"] == "format" and f["where"] in manual_blocks)]


def _validate(
    current: TemplateInput,
    settings: ScoringSettings,
    previous: TemplateInput | None,
    sub_periods: list[TemplateInput] | None,
    related: list[TemplateInput] | None,
    cache: _Prepared | None,
) -> ValidateResult:
    ctx = _build_context(current, settings, previous, sub_periods, related, cache)
    rules = rules_for(ctx.cur)
    errors: dict[str, RuleError] = {}
    findings = _collect(_run_rules(rules, ctx, errors), rules)
    return ValidateResult(findings=findings, data=ctx.cur, rule_errors=list(errors.values()))


def validate(
    current: TemplateInput,
    settings: ScoringSettings,
    *,
    previous: TemplateInput | None = None,
    sub_periods: list[TemplateInput] | None = None,
    related: list[TemplateInput] | None = None,
) -> ValidateResult:
    """Bitta shaklni tekshiradi.

    previous    — oldingi davr (period_change, period_unchanged, min_fill uchun)
    sub_periods — yig'ma davr ichidagi choraklar (period_cumulative; masalan H1 uchun Q1, Q2)
    related     — shu tashkilot/davrning boshqa shakllari (cross_table uchun)
    """
    return _validate(current, settings, previous, sub_periods, related, None)


def validate_set(
    inputs: list[TemplateInput],
    settings: ScoringSettings,
    *,
    previous: dict[str, TemplateInput | None] | None = None,
    sub_periods: dict[str, list[TemplateInput] | None] | None = None,
) -> dict[str, list[Finding]]:
    """Bir tashkilotning bir davrdagi barcha shakllarini birga tekshiradi (cross_table ishlashi uchun).
    Natija: shakl kodi → topilmalar."""
    return {code: res.findings for code, res in validate_set_full(inputs, settings, previous=previous, sub_periods=sub_periods).items()}


def validate_set_full(
    inputs: list[TemplateInput],
    settings: ScoringSettings,
    *,
    previous: dict[str, TemplateInput | None] | None = None,
    sub_periods: dict[str, list[TemplateInput] | None] | None = None,
) -> dict[str, ValidateResult]:
    """`validate_set` — lekin har bir shakl uchun to'liq natija (topilmalar, tayyorlangan ma'lumot, qoida xatolari)."""
    cache: _Prepared = {}
    out: dict[str, ValidateResult] = {}
    for cur in inputs:
        code = cur.template["code"]
        out[code] = _validate(
            cur,
            settings,
            (previous or {}).get(code),
            (sub_periods or {}).get(code) or [],
            [i for i in inputs if i is not cur],
            cache,
        )
    return out
