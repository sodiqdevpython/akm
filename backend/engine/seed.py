"""Seed: `fixtures/report-templates.json` — shakllar, ball sozlamalari va namunaviy qiymatlarning yagona manbai.

Shakllar qo'lda qayta yozilmaydi — shu fayldan import qilinadi (frontend `lib/seed` bilan bir xil natija).
Bu modul ham Django'siz: `templates` ilovasi (4-bosqich) shu funksiyalar natijasini bazaga yozadi.
"""

from __future__ import annotations

import copy
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .jscompat import js_number, js_trim
from .model import RowNode, Template

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"
SEED_PATH = FIXTURES_DIR / "report-templates.json"
EXPECTED_FINDINGS_PATH = FIXTURES_DIR / "expected-findings.json"

SEED_DATE = "2026-01-10T09:00:00+05:00"
SAMPLE_ORG_KEY = "nodirabegim"
TEMPLATE_ORDER = ["J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8", "J9", "J10", "IR"]
_ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]


@lru_cache(maxsize=4)
def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_seed(path: str | Path | None = None) -> dict:
    """Seed faylining o'zgarmas nusxasi (har chaqiruvda chuqur nusxa — chaqiruvchi o'zgartirsa ham kesh buzilmaydi)."""
    return copy.deepcopy(_load(str(path or SEED_PATH)))


def seed_scoring_settings(seed: dict | None = None) -> dict:
    s = seed if seed is not None else load_seed()
    return {**copy.deepcopy(s["scoring"]), "updatedAt": SEED_DATE}


def template_id(code: str, version: int = 1) -> str:
    return f"tpl-{code.lower()}-v{version}"


_SECTION_PREFIX = re.compile(r"^[IVX]+\.[ \t\n\r\f\v ]*")


def _plan_fact_rows(sections: list[str]) -> list[RowNode]:
    return [
        {
            "code": _ROMAN[i] if i < len(_ROMAN) else f"S{i + 1}",
            "label": _SECTION_PREFIX.sub("", title, count=1),
            "childrenRelation": "none",
            "allowDynamicRows": True,
        }
        for i, title in enumerate(sections)
    ]


def _put(d: dict, key: str, value: Any) -> None:
    """JS'da `undefined` maydon JSON'ga tushmaydi — bu yerda ham yo'q qiymat kalit sifatida yozilmaydi."""
    if value is not None:
        d[key] = value


def seed_templates(seed: dict | None = None) -> list[Template]:
    """Seed'dagi e'lon qilingan shakllar (J1–J7, J9, J10, IR) + namunada yo'q J8 (bo'sh qoralama), rasmiy tartibda."""
    s = seed if seed is not None else load_seed()
    weights = s["scoring"]["templateWeights"]
    out: list[Template] = []
    for t in s["templates"]:
        columns = copy.deepcopy(t["columns"])
        if t["kind"] == "plan_fact":
            pct = next((c for c in columns if c.get("key") == "pct"), None)
            if pct is not None:
                pct.update({"decimals": 1, "unit": "%"})
        code = t["code"]
        tpl: Template = {
            "id": template_id(code),
            "familyId": f"fam-{code}",
            "code": code,
            "title": t["title"],
            "kind": t["kind"],
            "periodicity": t["periodicity"],
            "version": 1,
            "status": "published",
        }
        _put(tpl, "unit", t.get("unit"))
        tpl["columns"] = columns
        tpl["rows"] = _plan_fact_rows(t.get("sections") or []) if t["kind"] == "plan_fact" else copy.deepcopy(t.get("rows") or [])
        tpl["rules"] = [{**r, "enabled": True} for r in copy.deepcopy(t["rules"])]
        tpl["disabledCells"] = list(t.get("disabledCells") or [])
        w = weights.get(code)
        tpl["scoring"] = {"maxScore": 100, "weight": 10 if w is None else w}
        tpl["appliesTo"] = ["region", "district"]
        _put(tpl, "sections", copy.deepcopy(t.get("sections")))
        _put(tpl, "note", t.get("note"))
        tpl["createdAt"] = SEED_DATE
        tpl["updatedAt"] = SEED_DATE
        tpl["publishedAt"] = SEED_DATE
        out.append(tpl)

    # meta.missingTemplates (hozir J8) — namunada yo'q, konstruktorda yig'iladigan bo'sh qoralama
    for code in s["meta"]["missingTemplates"]:
        out.append(
            {
                "id": template_id(code),
                "familyId": f"fam-{code}",
                "code": code,
                "title": f"Jadval-{code[1:]} (namunada yo'q)",
                "description": "Namunaviy Excel faylida bu jadval yo'q — konstruktorda yig'iladi",
                "kind": "matrix",
                "periodicity": "quarter",
                "version": 1,
                "status": "draft",
                "columns": [],
                "rows": [],
                "rules": [],
                "disabledCells": [],
                "scoring": {"maxScore": 100, "weight": 10},
                "appliesTo": ["region", "district"],
                "createdAt": SEED_DATE,
                "updatedAt": SEED_DATE,
            }
        )

    def order(t: Template) -> int:
        return TEMPLATE_ORDER.index(t["code"]) if t["code"] in TEMPLATE_ORDER else -1

    return sorted(out, key=order)


def _normalize_code(no: str) -> str:
    return re.sub(r"\.+\Z", "", js_trim(no))


_FIRST_NUMBER = re.compile(r"[0-9]+(?:[.,][0-9]+)?")


def _parse_legacy_number(v: Any) -> tuple[Any, str | None]:
    """(qiymat, asl matn). Matn bo'lsa — birinchi son olinadi, asl matn katak izohida saqlanadi."""
    if v is None:
        return None, None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v, None
    m = _FIRST_NUMBER.search(v)
    if not m:
        return None, v
    n = js_number(m.group().replace(",", ".", 1))
    return (int(n) if n.is_integer() else n), v


def import_plan_fact(template: Template, sections: list[dict]) -> dict:
    """Ish reja ijrosi (plan_fact) eski Excel ko'rinishidan import:

      • bo'limlar (I–VIII) qat'iy; tadbirlar — AKM qatorlari (dinamik);
      • "4.1" kabi raqamlar "4" ning bolasi sifatida joylashadi;
      • Excel'dagi takroriy qatorlar (bir xil raqam) birlashtiriladi;
      • bir katakda bir nechta son bo'lsa ("9000\\n1000\\n8000") — birinchisi olinadi,
        asl matn katak izohida saqlanadi.

    Natija: {"values", "dynamicRows", "comments", "importNotes"}."""
    values: dict[str, dict] = {}
    dynamic_rows: dict[str, list[RowNode]] = {}
    comments: list[dict] = []
    notes: list[str] = []
    by_code: dict[str, RowNode] = {}
    rows = template.get("rows") or []

    for si, sec in enumerate(sections):
        if si >= len(rows):
            continue
        section_row = rows[si]
        top: list[RowNode] = []
        for item in sec["items"]:
            code = _normalize_code(item["no"])
            plan, plan_original = _parse_legacy_number(item.get("plan"))
            fact, fact_original = _parse_legacy_number(item.get("fact"))
            mechanism = item.get("mechanism")
            if code in by_code:
                existing = values[code]
                if not existing.get("mechanism") and mechanism:
                    existing["mechanism"] = mechanism
                notes.append(f'"{code}" raqamli qator Excel\'da takrorlangan — birlashtirildi')
                continue
            name = js_trim(item["name"])
            node: RowNode = {"code": code, "label": name, "dynamic": True}
            by_code[code] = node
            # ota: eng uzun mos prefiks ("14.1" → "14")
            parts = code.split(".")
            parent: RowNode | None = None
            k = len(parts) - 1
            while k > 0 and parent is None:
                parent = by_code.get(".".join(parts[:k]))
                k -= 1
            if parent is not None and parent is not node:
                parent.setdefault("children", []).append(node)
                if parent.get("childrenRelation") is None:
                    parent["childrenRelation"] = "none"
            else:
                top.append(node)

            mech = js_trim(mechanism) if isinstance(mechanism, str) else ""
            values[code] = {
                "name": name,
                "unit": item.get("unit") or None,
                "plan": plan,
                "fact": fact,
                "deadline": item.get("deadline") or None,
                "mechanism": mech if mech else None,
            }
            for col, original in (("plan", plan_original), ("fact", fact_original)):
                if original is None:
                    continue
                shown = re.sub(r"\n+", " / ", original)
                comments.append(
                    {
                        "id": f"imp-{code}-{col}",
                        "cell": f"{code}/{col}",
                        "author": "Excel import",
                        "authorRole": "akm",
                        "kind": "import",
                        "at": SEED_DATE,
                        "text": (
                            f"Excel'da bir katakda bir nechta qiymat: \"{shown}\". Birinchisi olindi — kerak bo'lsa qatorni bo'lib chiqing."
                        ),
                    }
                )
        dynamic_rows[section_row["code"]] = top
    return {"values": values, "dynamicRows": dynamic_rows, "comments": comments, "importNotes": notes}


def seed_samples(templates: list[Template] | None = None, seed: dict | None = None) -> list[dict]:
    """Namunaviy qiymatlar (Nodirabegim AKM, 2026-H1 va J3 uchun 2026-Q2).
    Element: {"code", "period", "values", "dynamicRows"?, "comments"?, "importNotes"?}."""
    s = seed if seed is not None else load_seed()
    tpls = templates if templates is not None else seed_templates(s)
    out: list[dict] = []
    for t in s["templates"]:
        sample = t["sample"]
        period = sample["period"]
        if t["kind"] == "plan_fact" and sample.get("sections"):
            tpl = next(x for x in tpls if x["code"] == t["code"])
            out.append({"code": t["code"], "period": period, **import_plan_fact(tpl, sample["sections"])})
        elif sample.get("values"):
            out.append({"code": t["code"], "period": period, "values": copy.deepcopy(sample["values"])})
        quarter = t.get("sampleQuarter")
        if quarter and quarter.get("values"):
            out.append({"code": t["code"], "period": quarter["period"], "values": copy.deepcopy(quarter["values"])})
    return out


def load_expected_findings(path: str | Path | None = None) -> dict:
    with open(path or EXPECTED_FINDINGS_PATH, encoding="utf-8") as f:
        return json.load(f)
