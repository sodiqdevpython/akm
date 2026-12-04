"""Ball tizimi.

Shakl bali   = max(0, 100 − Σ_qoida min(qoida ayirmalari yig'indisi, perRuleCap)
                          − min(bo'sh majburiy kataklar × 1, 10))
E'lon bali   = Σ(shakl bali × vazn) / Σ vazn − kechikish − qaytarilganlik
Sifat indeksi = 0.3 × to'liqlik% + 0.5 × muvofiqlik (ball) + 0.2 × o'z vaqtida%
Bo'sh shakl (not_empty topilmasi) — 0 ball: ma'lumot yo'q joyda muvofiqlik ham yo'q.

Sozlamalar (`ScoringSettings`) — JSON dict, frontend bilan bir xil kalitlar. E'lon qilingan paytda
`scoring_snapshot` ga qotiriladi.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from .context import Finding, ScoringSettings
from .jscompat import canon
from .jscompat import round1 as _round1

Justification = dict
ScoreBreakdown = dict

DEFAULT_TEMPLATE_WEIGHT = 10
TASHKENT = timezone(timedelta(hours=5), "Asia/Tashkent")  # UTC+5, yozgi vaqt yo'q
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_SEVERITIES = ("block", "error", "warning", "info")


def round1(v: float) -> Any:
    return canon(_round1(v))


def justification_state(j: Justification | None, f: Finding) -> str | None:
    """Asoslash izohining topilmaga nisbatan holati:
      'stale' — izoh yozilgandan keyin topilmadagi qiymatlar o'zgargan (izoh endi bu qiymatni asoslamaydi),
      aks holda izohning o'z holati (pending / accepted / rejected).
    Muhrsiz eski yozuvlar (valueStamp yoki Finding.stamp yo'q) — amalda deb hisoblanadi."""
    if not j:
        return None
    status = j.get("status")
    if status != "rejected" and j.get("valueStamp") and f.get("stamp") and j["valueStamp"] != f["stamp"]:
        return "stale"
    return status


def _accepted_keys(findings: list[Finding], justifications: list[Justification] | None) -> set[str]:
    """Ball qaytariladigan (qabul qilingan va eskirmagan) izohli topilmalar kalitlari."""
    by_key = {j.get("findingKey"): j for j in (justifications or [])}
    return {f["key"] for f in findings if justification_state(by_key.get(f["key"]), f) == "accepted"}


def _restores(settings: ScoringSettings) -> bool:
    return bool((settings.get("justification") or {}).get("restoresPenaltyWhenAccepted"))


def template_score(
    findings: list[Finding],
    settings: ScoringSettings,
    justifications: list[Justification] | None = None,
) -> ScoreBreakdown:
    accepted = _accepted_keys(findings, justifications) if _restores(settings) else set()
    by_rule: dict[str, dict] = {}
    empty_count = 0
    blockers = 0
    empty_form: Finding | None = None

    for f in findings:
        severity = f.get("severity")
        penalty = f.get("penalty") or 0
        if severity == "block":
            blockers += 1
        if f.get("ruleType") == "not_empty":
            if severity != "info":
                empty_form = f
            continue
        if f.get("ruleType") == "required":
            # qoida "ma'lumot" darajasiga yoki 0 jarimaga o'zgartirilgan bo'lsa — to'liqlik savatiga tushmaydi
            if severity != "info" and penalty > 0:
                empty_count += 1
            continue
        if penalty <= 0:
            continue
        d = by_rule.get(f["ruleId"])
        if d is None:
            d = {
                "ruleId": f["ruleId"],
                "severity": severity,
                "findings": 0,
                "raw": 0,
                "restored": 0,
                "capped": 0,
                "message": f.get("message"),
            }
            by_rule[f["ruleId"]] = d
        d["findings"] += 1
        if severity == "warning" and f.get("key") in accepted:
            d["restored"] += penalty
        else:
            d["raw"] += penalty

    per_rule_cap = settings["perRuleCap"]
    base = settings["base"]
    empty_cell = settings["emptyRequiredCell"]
    deductions = [{**d, "capped": min(d["raw"], per_rule_cap)} for d in by_rule.values()]
    empty_penalty = min(empty_count * empty_cell["penalty"], empty_cell["cap"])
    if empty_form is not None:
        # bo'sh shakl: butun boshlang'ich ball ayiriladi (qoida cheklovi qo'llanmaydi)
        deductions.append(
            {
                "ruleId": empty_form["ruleId"],
                "severity": empty_form.get("severity"),
                "findings": 1,
                "raw": base,
                "restored": 0,
                "capped": base,
                "message": empty_form.get("message"),
            }
        )
    capped_sum = 0
    for d in deductions:
        capped_sum += d["capped"]
    total = max(0, base - capped_sum - empty_penalty)
    deductions.sort(key=lambda d: -d["capped"])
    return {
        "base": base,
        "deductions": [{**d, "raw": canon(d["raw"]), "restored": canon(d["restored"]), "capped": canon(d["capped"])} for d in deductions],
        "emptyRequired": {"count": empty_count, "penalty": canon(empty_penalty)},
        "blockers": blockers,
        "total": round1(total),
    }


def score_impacts(
    findings: list[Finding],
    settings: ScoringSettings,
    justifications: list[Justification] | None = None,
) -> dict:
    """Topilmalar panelida ko'rsatish uchun: har bir topilma va jiddiylik guruhi bo'yicha ayirmalar
    `template_score` bilan bir xil hisoblanadi (qoida bo'yicha maks −perRuleCap, bo'sh kataklar — maks cap).

    Natija: {"score": ScoreBreakdown, "byKey": {topilma kaliti: ta'sir}, "bySeverity": {jiddiylik: ayirma}}."""
    score = template_score(findings, settings, justifications)
    accepted = _accepted_keys(findings, justifications) if _restores(settings) else set()
    d_by_rule = {d["ruleId"]: d for d in score["deductions"]}
    by_severity: dict[str, Any] = dict.fromkeys(_SEVERITIES, 0)
    for d in score["deductions"]:
        by_severity[d["severity"]] = by_severity.get(d["severity"], 0) + d["capped"]
    by_key: dict[str, dict] = {}
    empty_cell = settings["emptyRequiredCell"]
    empty_req = score["emptyRequired"]
    required_severity: str | None = None
    for f in findings:
        severity = f.get("severity")
        penalty = f.get("penalty") or 0
        if f.get("ruleType") == "required":
            counts = severity != "info" and penalty > 0
            if counts and required_severity is None:
                required_severity = severity
            by_key[f["key"]] = {
                "penalty": empty_cell["penalty"] if counts else 0,
                "restored": False,
                "capped": empty_req["count"] * empty_cell["penalty"] > empty_req["penalty"],
                "ruleTotal": empty_req["penalty"],
                "cap": empty_cell["cap"],
            }
            continue
        d = d_by_rule.get(f["ruleId"])
        capped = d["capped"] if d else 0
        if f.get("ruleType") == "not_empty":
            by_key[f["key"]] = {"penalty": capped, "restored": False, "capped": False, "ruleTotal": capped, "cap": settings["base"]}
            continue
        by_key[f["key"]] = {
            "penalty": max(0, penalty),
            "restored": severity == "warning" and f["key"] in accepted,
            "capped": bool(d and d["raw"] > d["capped"]),
            "ruleTotal": capped,
            "cap": settings["perRuleCap"],
        }
    if required_severity:
        by_severity[required_severity] = by_severity.get(required_severity, 0) + empty_req["penalty"]
    return {"score": score, "byKey": by_key, "bySeverity": {k: canon(v) for k, v in by_severity.items()}}


def _weight(part: dict, settings: ScoringSettings) -> Any:
    w = part.get("weight")
    if w is None:
        w = (settings.get("templateWeights") or {}).get(part["code"])
    return DEFAULT_TEMPLATE_WEIGHT if w is None else w


def weighted_score(parts: list[dict], settings: ScoringSettings) -> Any:
    """Shakllar ballarining vaznli o'rtachasi. parts: [{"code", "score", "weight"?}]"""
    sw = 0
    s = 0
    for p in parts:
        w = _weight(p, settings)
        sw += w
        s += p["score"] * w
    return round1(s / sw) if sw else 0


def campaign_score(
    parts: list[dict],
    settings: ScoringSettings,
    *,
    late_days: float | None = None,
    return_count: float | None = None,
    late_policy: dict | None = None,
) -> dict:
    """E'lon (yakuniy) bali = vaznli o'rtacha − kechikish (kuniga perDay, ko'pi bilan cap) − qaytarilganlik."""
    policy = late_policy if late_policy is not None else settings["late"]
    weighted = weighted_score(parts, settings)
    days = max(0, (late_days or 0) - policy["graceDays"])
    late_penalty = min(days * policy["perDay"], policy["cap"])
    return_penalty = (return_count or 0) * settings["returnedForRevision"]["penalty"]
    return {
        "weighted": weighted,
        "latePenalty": canon(late_penalty),
        "returnPenalty": canon(return_penalty),
        "total": round1(max(0, weighted - late_penalty - return_penalty)),
        "parts": [{"code": p["code"], "score": p["score"], "weight": _weight(p, settings)} for p in parts],
    }


def _to_datetime(v: str | datetime) -> datetime:
    if isinstance(v, datetime):
        dt = v
    else:
        s = v.strip()
        if s.endswith(("Z", "z")):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=TASHKENT)


def _epoch_ms(dt: datetime) -> int:
    return (dt - _EPOCH) // timedelta(milliseconds=1)


def _tashkent_day(dt: datetime) -> int:
    """Asia/Tashkent (UTC+5) kalendar sanasi — server vaqt zonasidan qat'i nazar."""
    return math.floor((_epoch_ms(dt) + 5 * 60 * 60 * 1000) / 86_400_000)


def late_days(submitted_at: str | datetime | None, deadline: str | datetime) -> int:
    """Kechikish kunlari (Asia/Tashkent kalendar kunlari). Muddatdan keyin shu kunning o'zida yuborilsa ham — 1 kun."""
    if not submitted_at:
        return 0
    s = _to_datetime(submitted_at)
    d = _to_datetime(deadline)
    if s <= d:
        return 0
    return max(1, _tashkent_day(s) - _tashkent_day(d))


def quality_index(completeness: float, consistency: float, timeliness: float, settings: ScoringSettings) -> Any:
    """Sifat indeksi: to'liqlik% × w1 + muvofiqlik (ball) × w2 + o'z vaqtida% × w3."""
    w = settings["qualityIndex"]
    return round1(w["completeness"] * completeness + w["consistency"] * consistency + w["timeliness"] * timeliness)


def score_tone(score: float | None) -> str:
    """≥90 — 'good' (yashil), 70–89 — 'mid' (sariq), <70 — 'bad' (qizil)."""
    if score is None:
        return "mid"
    if score >= 90:
        return "good"
    if score >= 70:
        return "mid"
    return "bad"
