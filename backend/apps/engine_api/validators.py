"""Dvigatelga kiradigan JSON tuzilmalarini tekshirish (API chegarasida).

Dvigatelning o'zi (`engine/`) noto'g'ri tuzilgan kirishda ham yiqilmaslikka harakat qiladi, lekin tashqi so'rov
avval shu yerda tekshiriladi: xato aniq, o'zbek tilida va qaysi maydonda ekani ko'rsatilib qaytadi (400),
kutilmagan 500 emas. Hajm cheklovlari — ortiqcha yuklamadan himoya.
"""

from __future__ import annotations

import math
import re
from typing import Any

from rest_framework.serializers import ValidationError

from engine import SEVERITIES

MAX_DEPTH = 12
MAX_NODES = 5_000  # bitta shakldagi qator yoki ustun tugunlari
MAX_RULES = 1_000
MAX_CELLS = 250_000
MAX_TEXT = 20_000
MAX_INPUTS = 40

VALUE_TYPES = {"int", "decimal", "pair", "text", "longtext", "url", "date", "enum", "file"}
RELATIONS = {"sum", "subset", "none"}
AGGREGATE_MODES = {"validate", "auto"}
MEASURES = {"stock", "flow"}
JUSTIFICATION_STATUSES = {"pending", "accepted", "rejected"}
_PERIOD_RE = re.compile(r"^[0-9]{4}-(?:Q[1-4]|H[12]|Y)\Z")


def fail(path: str, message: str) -> None:
    raise ValidationError(f"{path}: {message}")


def is_number(v: Any) -> bool:
    """Chekli son (bool emas). Juda katta butun son (float'ga sig'maydigan) ham rad etiladi — JS'da u Infinity."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    if isinstance(v, int):
        return -_MAX_NUMBER <= v <= _MAX_NUMBER
    return math.isfinite(v)


_MAX_NUMBER = 10**300
_SURROGATE = re.compile(r"[\ud800-\udfff]")


def reject_broken_text(v: Any, path: str = "so'rov", depth: int = 0) -> None:
    """Juftlanmagan surrogate belgili matn (masalan "\\ud800") UTF-8 da ifodalanmaydi — javobni yozib bo'lmaydi.
    Shuningdek haddan tashqari chuqur tuzilma rad etiladi."""
    if depth > 64:
        fail(path, "tuzilma juda chuqur")
    if isinstance(v, str):
        if _SURROGATE.search(v):
            fail(path, "matnda noto'g'ri (juftlanmagan surrogate) belgi bor")
    elif isinstance(v, dict):
        for k, x in v.items():
            if isinstance(k, str) and _SURROGATE.search(k):
                fail(path, "kalitda noto'g'ri (juftlanmagan surrogate) belgi bor")
            reject_broken_text(x, f"{path}.{k}", depth + 1)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            reject_broken_text(x, f"{path}[{i}]", depth + 1)


def _str(v: Any, path: str, *, required: bool = False, allow_empty: bool = True) -> None:
    if v is None:
        if required:
            fail(path, "majburiy maydon")
        return
    if not isinstance(v, str):
        fail(path, "matn bo'lishi kerak")
    if not allow_empty and not v.strip():
        fail(path, "bo'sh bo'lishi mumkin emas")
    if len(v) > MAX_TEXT:
        fail(path, f"juda uzun (ko'pi bilan {MAX_TEXT} belgi)")


def _choice(v: Any, path: str, choices: set[str] | tuple[str, ...]) -> None:
    if v is not None and v not in choices:
        fail(path, f"noto'g'ri qiymat «{v}» (ruxsat etilgan: {', '.join(sorted(choices))})")


def _num(v: Any, path: str, *, required: bool = False, minimum: float | None = None) -> None:
    if v is None:
        if required:
            fail(path, "majburiy maydon")
        return
    if not is_number(v):
        fail(path, "son bo'lishi kerak")
    if minimum is not None and v < minimum:
        fail(path, f"{minimum} dan kichik bo'lishi mumkin emas")


def _bool(v: Any, path: str) -> None:
    if v is not None and not isinstance(v, bool):
        fail(path, "true yoki false bo'lishi kerak")


def _str_or_list(v: Any, path: str) -> None:
    if v is None or isinstance(v, str):
        return
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        fail(path, "matn yoki matnlar ro'yxati bo'lishi kerak")


def check_columns(nodes: Any, path: str) -> None:
    count = 0

    def walk(items: Any, p: str, depth: int) -> None:
        nonlocal count
        if not isinstance(items, list):
            fail(p, "ro'yxat bo'lishi kerak")
        if depth > MAX_DEPTH:
            fail(p, f"ustunlar daraxti juda chuqur (ko'pi bilan {MAX_DEPTH} daraja)")
        for i, n in enumerate(items):
            q = f"{p}[{i}]"
            if not isinstance(n, dict):
                fail(q, "obyekt bo'lishi kerak")
            count += 1
            if count > MAX_NODES:
                fail(path, f"ustunlar juda ko'p (ko'pi bilan {MAX_NODES})")
            _str(n.get("key"), f"{q}.key", required=True, allow_empty=False)
            _str(n.get("label"), f"{q}.label")
            _choice(n.get("valueType"), f"{q}.valueType", VALUE_TYPES)
            _choice(n.get("measure"), f"{q}.measure", MEASURES)
            _str(n.get("computed"), f"{q}.computed")
            _str(n.get("unit"), f"{q}.unit")
            _num(n.get("decimals"), f"{q}.decimals", minimum=0)
            _bool(n.get("required"), f"{q}.required")
            _bool(n.get("historical"), f"{q}.historical")
            if n.get("children") is not None:
                walk(n["children"], f"{q}.children", depth + 1)

    walk(nodes, path, 1)


def check_rows(nodes: Any, path: str) -> None:
    count = 0

    def walk(items: Any, p: str, depth: int) -> None:
        nonlocal count
        if not isinstance(items, list):
            fail(p, "ro'yxat bo'lishi kerak")
        if depth > MAX_DEPTH:
            fail(p, f"qatorlar daraxti juda chuqur (ko'pi bilan {MAX_DEPTH} daraja)")
        for i, n in enumerate(items):
            q = f"{p}[{i}]"
            if not isinstance(n, dict):
                fail(q, "obyekt bo'lishi kerak")
            count += 1
            if count > MAX_NODES:
                fail(path, f"qatorlar juda ko'p (ko'pi bilan {MAX_NODES})")
            _str(n.get("code"), f"{q}.code", required=True, allow_empty=False)
            _str(n.get("label"), f"{q}.label")
            _choice(n.get("childrenRelation"), f"{q}.childrenRelation", RELATIONS)
            _choice(n.get("aggregateMode"), f"{q}.aggregateMode", AGGREGATE_MODES)
            _choice(n.get("valueType"), f"{q}.valueType", VALUE_TYPES)
            _choice(n.get("measure"), f"{q}.measure", MEASURES)
            _str(n.get("computed"), f"{q}.computed")
            _str(n.get("mustEqualRow"), f"{q}.mustEqualRow")
            _bool(n.get("dynamic"), f"{q}.dynamic")
            if n.get("children") is not None:
                walk(n["children"], f"{q}.children", depth + 1)

    walk(nodes, path, 1)


def check_rules(rules: Any, path: str) -> None:
    if not isinstance(rules, list):
        fail(path, "ro'yxat bo'lishi kerak")
    if len(rules) > MAX_RULES:
        fail(path, f"qoidalar juda ko'p (ko'pi bilan {MAX_RULES})")
    for i, r in enumerate(rules):
        q = f"{path}[{i}]"
        if not isinstance(r, dict):
            fail(q, "obyekt bo'lishi kerak")
        _str(r.get("id"), f"{q}.id", required=True, allow_empty=False)
        _str(r.get("type"), f"{q}.type", required=True, allow_empty=False)
        if r.get("severity") is None:
            fail(f"{q}.severity", "majburiy maydon")
        _choice(r.get("severity"), f"{q}.severity", SEVERITIES)
        for key in ("message", "left", "right", "target", "cell", "if", "then", "op", "format", "description"):
            _str(r.get(key), f"{q}.{key}")
        _str_or_list(r.get("columns"), f"{q}.columns")
        _str_or_list(r.get("rows"), f"{q}.rows")
        of = r.get("of")
        if of is not None and (not isinstance(of, list) or not all(isinstance(x, str) for x in of)):
            fail(f"{q}.of", "matnlar ro'yxati bo'lishi kerak")
        _num(r.get("penalty"), f"{q}.penalty", minimum=0)
        _num(r.get("maxChange"), f"{q}.maxChange", minimum=0)
        for key in ("enabled", "auto", "integer"):
            _bool(r.get(key), f"{q}.{key}")


def check_template(t: Any, path: str = "template") -> dict:
    """Shablon tuzilmasini tekshiradi va yo'q ixtiyoriy ro'yxatlarni bo'sh qiymat bilan to'ldirilgan nusxasini qaytaradi."""
    if not isinstance(t, dict):
        fail(path, "shablon obyekt bo'lishi kerak")
    _str(t.get("code"), f"{path}.code", required=True, allow_empty=False)
    _str(t.get("title"), f"{path}.title")
    if t.get("columns") is None or t.get("rows") is None:
        fail(path, "shablonda `columns` va `rows` bo'lishi shart")
    check_columns(t["columns"], f"{path}.columns")
    check_rows(t["rows"], f"{path}.rows")
    rules = t.get("rules") if t.get("rules") is not None else []
    check_rules(rules, f"{path}.rules")

    disabled = check_disabled_cells(t.get("disabledCells"), f"{path}.disabledCells")
    scoring = check_scoring(t.get("scoring"), f"{path}.scoring")
    overrides = check_overrides(t.get("autoRuleOverrides"), f"{path}.autoRuleOverrides")
    return {**t, "rules": rules, "disabledCells": disabled, "scoring": scoring, "autoRuleOverrides": overrides}


def check_disabled_cells(v: Any, path: str = "disabledCells") -> list[str]:
    """Yopiq kataklar: "qatorKodi/ustun.yo'li" matnlari ro'yxati."""
    disabled = v if v is not None else []
    if not isinstance(disabled, list) or not all(isinstance(x, str) for x in disabled):
        fail(path, "matnlar ro'yxati bo'lishi kerak")
    if len(disabled) > MAX_CELLS:
        fail(path, f"juda ko'p (ko'pi bilan {MAX_CELLS})")
    return disabled


def check_scoring(v: Any, path: str = "scoring") -> dict:
    """Shablon ball sozlamasi: {maxScore?, weight?, severityPenalty?: {jiddiylik: ayirma}}."""
    scoring = v if v is not None else {}
    if not isinstance(scoring, dict):
        fail(path, "obyekt bo'lishi kerak")
    _num(scoring.get("maxScore"), f"{path}.maxScore", minimum=0)
    _num(scoring.get("weight"), f"{path}.weight", minimum=0)
    sev_penalty = scoring.get("severityPenalty")
    if sev_penalty is not None:
        if not isinstance(sev_penalty, dict):
            fail(f"{path}.severityPenalty", "obyekt bo'lishi kerak")
        for k, x in sev_penalty.items():
            _choice(k, f"{path}.severityPenalty", SEVERITIES)
            _num(x, f"{path}.severityPenalty.{k}", minimum=0)
    return scoring


def check_overrides(v: Any, path: str = "autoRuleOverrides") -> dict:
    """Avtomatik qoidalar sozlamasi: {qoidaId: {penalty?, severity?}}."""
    overrides = v if v is not None else {}
    if not isinstance(overrides, dict):
        fail(path, "obyekt bo'lishi kerak")
    if len(overrides) > MAX_RULES:
        fail(path, f"juda ko'p (ko'pi bilan {MAX_RULES})")
    for rid, o in overrides.items():
        q = f"{path}.{rid}"
        if not isinstance(o, dict):
            fail(q, "obyekt bo'lishi kerak")
        _num(o.get("penalty"), f"{q}.penalty", minimum=0)
        _choice(o.get("severity"), f"{q}.severity", SEVERITIES)
    return overrides


def check_cell(v: Any, path: str) -> None:
    if v is None or is_number(v):
        return
    if isinstance(v, bool):
        fail(path, "katak qiymati son, matn, juftlik {a, b} yoki null bo'lishi kerak")
    if isinstance(v, str):
        if len(v) > MAX_TEXT:
            fail(path, f"matn juda uzun (ko'pi bilan {MAX_TEXT} belgi)")
        return
    if isinstance(v, dict) and set(v) == {"a", "b"}:
        for k in ("a", "b"):
            if v[k] is not None and not is_number(v[k]):
                fail(f"{path}.{k}", "juftlik qismi son yoki null bo'lishi kerak")
        return
    fail(path, "katak qiymati son, matn, juftlik {a, b} yoki null bo'lishi kerak")


def check_values(grid: Any, path: str = "values") -> dict:
    """Qiymatlar jadvali: {qator kodi: {ustun yo'li: qiymat}}."""
    if grid is None:
        return {}
    if not isinstance(grid, dict):
        fail(path, "obyekt bo'lishi kerak: {qator kodi: {ustun yo'li: qiymat}}")
    cells = 0
    for row, cols in grid.items():
        if not isinstance(cols, dict):
            fail(f"{path}.{row}", "obyekt bo'lishi kerak: {ustun yo'li: qiymat}")
        cells += len(cols)
        if cells > MAX_CELLS:
            fail(path, f"kataklar juda ko'p (ko'pi bilan {MAX_CELLS})")
        for col, v in cols.items():
            check_cell(v, f"{path}.{row}/{col}")
    return grid


def check_dynamic_rows(v: Any, path: str = "dynamicRows") -> dict | None:
    if v is None:
        return None
    if not isinstance(v, dict):
        fail(path, "obyekt bo'lishi kerak: {ota qator kodi: [qatorlar]}")
    for parent, rows in v.items():
        check_rows(rows, f"{path}.{parent}")
    return v


def check_attachments(v: Any, path: str = "attachments") -> list[dict] | None:
    """Biriktirmalardan dvigatelga faqat `rowCode` kerak — fayl mazmuni (dataUrl) serverga yuborilmasligi kerak."""
    if v is None:
        return None
    if not isinstance(v, list):
        fail(path, "ro'yxat bo'lishi kerak")
    out = []
    for i, a in enumerate(v):
        if not isinstance(a, dict):
            fail(f"{path}[{i}]", "obyekt bo'lishi kerak")
        _str(a.get("rowCode"), f"{path}[{i}].rowCode")
        out.append({"rowCode": a["rowCode"]} if a.get("rowCode") is not None else {})
    return out


def check_period(v: Any, path: str = "period") -> str | None:
    if v is None:
        return None
    if not isinstance(v, str) or not _PERIOD_RE.match(v):
        fail(path, "davr «2026-Q3», «2026-H1» yoki «2026-Y» ko'rinishida bo'lishi kerak")
    return v


def check_input(v: Any, path: str) -> dict:
    """Bitta shakl kirishi: {template, values, dynamicRows?, attachments?, period?}."""
    if not isinstance(v, dict):
        fail(path, "obyekt bo'lishi kerak: {template, values, …}")
    if v.get("template") is None:
        fail(f"{path}.template", "majburiy maydon")
    return {
        "template": check_template(v["template"], f"{path}.template"),
        "values": check_values(v.get("values"), f"{path}.values"),
        "dynamicRows": check_dynamic_rows(v.get("dynamicRows"), f"{path}.dynamicRows"),
        "attachments": check_attachments(v.get("attachments"), f"{path}.attachments"),
        "period": check_period(v.get("period"), f"{path}.period"),
    }


def check_inputs(v: Any, path: str, *, required: bool = False) -> list[dict]:
    if v is None:
        if required:
            fail(path, "majburiy maydon")
        return []
    if not isinstance(v, list):
        fail(path, "ro'yxat bo'lishi kerak")
    if len(v) > MAX_INPUTS:
        fail(path, f"shakllar juda ko'p (ko'pi bilan {MAX_INPUTS})")
    return [check_input(x, f"{path}[{i}]") for i, x in enumerate(v)]


def check_settings(s: Any, path: str = "settings") -> dict:
    """Ball sozlamalari (frontend `ScoringSettings`)."""
    if not isinstance(s, dict):
        fail(path, "obyekt bo'lishi kerak")
    _num(s.get("base"), f"{path}.base", required=True, minimum=0)
    _num(s.get("perRuleCap"), f"{path}.perRuleCap", required=True, minimum=0)

    severity = s.get("severity")
    if not isinstance(severity, dict):
        fail(f"{path}.severity", "majburiy obyekt: {block, error, warning, info}")
    for sev in SEVERITIES:
        item = severity.get(sev)
        if not isinstance(item, dict):
            fail(f"{path}.severity.{sev}", "majburiy obyekt")
        _num(item.get("penalty"), f"{path}.severity.{sev}.penalty", required=True, minimum=0)

    def section(name: str, keys: tuple[str, ...]) -> None:
        item = s.get(name)
        if not isinstance(item, dict):
            fail(f"{path}.{name}", "majburiy obyekt")
        for k in keys:
            _num(item.get(k), f"{path}.{name}.{k}", required=True, minimum=0)

    section("emptyRequiredCell", ("penalty", "cap"))
    section("late", ("perDay", "cap", "graceDays"))
    section("returnedForRevision", ("penalty",))
    section("qualityIndex", ("completeness", "consistency", "timeliness"))

    justification = s.get("justification")
    if not isinstance(justification, dict):
        fail(f"{path}.justification", "majburiy obyekt")
    _bool(justification.get("restoresPenaltyWhenAccepted"), f"{path}.justification.restoresPenaltyWhenAccepted")

    weights = s.get("templateWeights") if s.get("templateWeights") is not None else {}
    if not isinstance(weights, dict):
        fail(f"{path}.templateWeights", "obyekt bo'lishi kerak: {shakl kodi: vazn}")
    for code, w in weights.items():
        _num(w, f"{path}.templateWeights.{code}", required=True, minimum=0)
    return {**s, "templateWeights": weights}


def check_late_policy(v: Any, path: str) -> dict | None:
    if v is None:
        return None
    if not isinstance(v, dict):
        fail(path, "obyekt bo'lishi kerak")
    for k in ("perDay", "cap", "graceDays"):
        _num(v.get(k), f"{path}.{k}", required=True, minimum=0)
    return v


def check_justifications(v: Any, path: str = "justifications") -> list[dict]:
    if v is None:
        return []
    if not isinstance(v, list):
        fail(path, "ro'yxat bo'lishi kerak")
    for i, j in enumerate(v):
        q = f"{path}[{i}]"
        if not isinstance(j, dict):
            fail(q, "obyekt bo'lishi kerak")
        _str(j.get("findingKey"), f"{q}.findingKey", required=True, allow_empty=False)
        if j.get("status") is None:
            fail(f"{q}.status", "majburiy maydon")
        _choice(j.get("status"), f"{q}.status", JUSTIFICATION_STATUSES)
        _str(j.get("valueStamp"), f"{q}.valueStamp")
    return v
