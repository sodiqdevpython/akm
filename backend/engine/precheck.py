"""E'lon qilishdan oldingi tekshiruv (konstruktor diagnostikasi).

Shablon tuzilmasi va qo'lda yozilgan qoidalardagi buzuq joylarni topadi: yo'q qator/ustunga havola,
tahlil qilinmaydigan formula, bo'sh "kimlar to'ldiradi", takroriy kodlar, bo'sh nomlar va h.k.
Xato (error) bo'lsa shablonni saqlab/e'lon qilib bo'lmaydi; ogohlantirish (warning) faqat ko'rsatiladi.

Muammo (issue) — dict: {"key", "level": "error"|"warning", "message", "target": {...}, "ruleId"?}.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .expr import ExprError, expr_identifiers, resolve_column_ident
from .jscompat import js_trim
from .model import ColumnNode, RowNode, Template, TemplateModel, build_model, expand_column_pattern
from .refs import parse_ref
from .resolve import parse_row_formula
from .validate import TemplateInput, validate

Issue = dict
Rule = dict

_ROW_RULES = frozenset({"row_equals", "row_compare", "row_sum"})
_STATUS_RANK = {"published": 0, "draft": 1, "archived": 2}


def _text(v: Any) -> str:
    return v if isinstance(v, str) else ""


def _list_of(v: Any) -> list[str]:
    if v is None or v == "*":
        return []
    return v if isinstance(v, list) else [v]


def _template_by_code(templates: list[Template], code: str) -> Template | None:
    """Boshqa shablonni kod bo'yicha topadi: e'lon qilingan → qoralama → arxiv (eng yuqori versiya)."""
    found = [t for t in templates if t.get("code") == code]
    if not found:
        return None
    found.sort(key=lambda t: (_STATUS_RANK.get(t.get("status"), 3), -(t.get("version") or 0)))  # type: ignore[arg-type]
    return found[0]


def _walk_cols(nodes: list[ColumnNode], fn: Callable[[ColumnNode, str, str, list[ColumnNode]], None], parent: str = "") -> None:
    for n in nodes:
        path = f"{parent}.{n.get('key')}" if parent else _text(n.get("key"))
        fn(n, path, parent, nodes)
        kids = n.get("children")
        if kids:
            _walk_cols(kids, fn, path)


def _walk_rows(nodes: list[RowNode], fn: Callable[[RowNode], None]) -> None:
    for n in nodes:
        fn(n)
        kids = n.get("children")
        if kids:
            _walk_rows(kids, fn)


def template_precheck(
    t: Template,
    *,
    templates: list[Template] | None = None,
    settings: dict | None = None,
    values: dict | None = None,
    dynamic_rows: dict | None = None,
) -> list[Issue]:
    """templates — boshqa shablonlar (cross_table havolalarini tekshirish uchun);
    settings berilsa — qoidalar sinov qiymatlarida ishga tushiriladi va bajarilmagan qoidalar xato sifatida qaytadi."""
    out: list[Issue] = []
    seen: set[str] = set()

    def push(issue: Issue) -> None:
        if issue["key"] in seen:
            return
        seen.add(issue["key"])
        out.append(issue)

    rows = t.get("rows") or []
    columns = t.get("columns") or []
    rules = t.get("rules") or []
    # tuzilma tekshiruvi buzuq (kodsiz/kalitsiz) tugunlarda ham ishlashi kerak — model uchun bo'sh satr qo'yiladi
    model = build_model(_with_safe_keys(t))
    own = t.get("code")

    # ───── umumiy ─────
    if not t.get("appliesTo"):
        push(
            {
                "key": "appliesTo",
                "level": "error",
                "message": "«Kimlar to'ldiradi» tanlanmagan — shakl hech bir tashkilotga yuborilmaydi",
                "target": {"tab": "scoring"},
            }
        )
    if not js_trim(_text(t.get("title"))):
        push({"key": "title", "level": "error", "message": "Shakl nomi bo'sh", "target": {"tab": "scoring"}})
    if not rows:
        push({"key": "rows-empty", "level": "error", "message": "Shaklda qatorlar yo'q", "target": {"tab": "structure", "kind": "row"}})
    if not columns:
        push({"key": "cols-empty", "level": "error", "message": "Shaklda ustunlar yo'q", "target": {"tab": "structure", "kind": "col"}})

    # ───── qatorlar ─────
    row_count: dict[str, int] = {}
    _walk_rows(rows, lambda n: row_count.__setitem__(_text(n.get("code")), row_count.get(_text(n.get("code")), 0) + 1))

    def check_row(n: RowNode) -> None:
        code = _text(n.get("code"))
        label = _text(n.get("label"))
        target = {"tab": "structure", "kind": "row", "id": code}
        if not js_trim(code):
            push(
                {
                    "key": f"row-code-empty:{label}",
                    "level": "error",
                    "message": f"Qator kodi bo'sh («{label or 'nomsiz'}»)",
                    "target": target,
                }
            )
        elif row_count.get(code, 0) > 1:
            push({"key": f"row-dup:{code}", "level": "error", "message": f"Qator kodi takrorlangan: «{code}»", "target": target})
        if not js_trim(label):
            push({"key": f"row-label:{code}", "level": "error", "message": f"Qator {code} nomi bo'sh", "target": target})
        must = n.get("mustEqualRow")
        if must and must not in model.row_by_code:
            push(
                {
                    "key": f"row-eq:{code}",
                    "level": "error",
                    "message": f"Qator {code}: «teng bo'lishi kerak» — {must}-qator mavjud emas",
                    "target": target,
                }
            )
        formula = n.get("computed")
        if formula:
            terms = parse_row_formula(formula)
            missing = [c for _, c in terms if c not in model.row_by_code]
            if not terms:
                push(
                    {"key": f"row-f:{code}", "level": "error", "message": f"Qator {code} formulasi bo'sh yoki noto'g'ri", "target": target}
                )
            elif missing:
                push(
                    {
                        "key": f"row-f:{code}",
                        "level": "error",
                        "message": f"Qator {code} formulasida mavjud bo'lmagan qator: {', '.join(missing)}",
                        "target": target,
                    }
                )

    _walk_rows(rows, check_row)

    # ───── ustunlar ─────
    def exists(p: str) -> bool:
        return p in model.column_by_path

    def check_col(n: ColumnNode, path: str, parent: str, siblings: list[ColumnNode]) -> None:
        key = _text(n.get("key"))
        label = _text(n.get("label"))
        target = {"tab": "structure", "kind": "col", "id": path}
        if not js_trim(key):
            push(
                {
                    "key": f"col-key-empty:{parent}:{label}",
                    "level": "error",
                    "message": f"Ustun kaliti bo'sh («{label or 'nomsiz'}»)",
                    "target": target,
                }
            )
        elif sum(1 for s in siblings if s.get("key") == key) > 1:
            push({"key": f"col-dup:{path}", "level": "error", "message": f"Ustun kaliti takrorlangan: «{path}»", "target": target})
        if not js_trim(label):
            push({"key": f"col-label:{path}", "level": "error", "message": f"Ustun {path} nomi bo'sh", "target": target})
        formula = n.get("computed")
        if formula and not n.get("children"):
            try:
                unknown = [i for i in expr_identifiers(formula) if resolve_column_ident(i, parent, exists) is None]
                if unknown:
                    push(
                        {
                            "key": f"col-f:{path}",
                            "level": "error",
                            "message": f"Ustun {path} formulasida mavjud bo'lmagan ustun: {', '.join(unknown)}",
                            "target": target,
                        }
                    )
            except ExprError as e:
                push({"key": f"col-f:{path}", "level": "error", "message": f"Ustun {path} formulasi xato: {e}", "target": target})

    _walk_cols(columns, check_col)

    # ───── yopiq kataklar ─────
    for c in t.get("disabledCells") or []:
        i = c.find("/")
        row, col = (c[:i], c[i + 1 :]) if i >= 0 else (c[:-1], c)
        if row not in model.row_by_code or col not in model.column_by_path:
            push(
                {
                    "key": f"disabled:{c}",
                    "level": "warning",
                    "message": f"Yopiq katak {c} endi mavjud emas (qator yoki ustun o'chirilgan)",
                    "target": {"tab": "structure"},
                }
            )

    # ───── qo'lda yozilgan qoidalar ─────
    id_count: dict[Any, int] = {}
    for r in rules:
        id_count[r.get("id")] = id_count.get(r.get("id"), 0) + 1
    for r in rules:
        rid = r.get("id")
        # o'chirilgan (yoqilmagan) qoida ishlamaydi — muammo faqat ogohlantirish
        level = "warning" if r.get("enabled") is False else "error"

        def add(suffix: str, message: str, lvl: str = level, _rid: Any = rid) -> None:
            push(
                {
                    "key": f"rule:{_rid}:{suffix}",
                    "level": lvl,
                    "message": f"{_rid}: {message}",
                    "target": {"tab": "rules", "ruleId": _rid},
                    "ruleId": _rid,
                }
            )

        if id_count.get(rid, 0) > 1:
            add("dup", "qoida identifikatori takrorlangan", "error")
        if not js_trim(_text(r.get("message"))):
            add("msg", "AKM ko'radigan xabar bo'sh", "warning")
        for p in _rule_problems(r, model, own, templates or []):
            add(p, p)

    # ───── qoidalarni sinov qiymatlarida ishga tushirish (dvigatel xatolari) ─────
    if settings and rows and columns:
        try:
            related = [
                TemplateInput(template=x, values={}) for x in (templates or []) if x.get("code") != own and x.get("status") != "archived"
            ]
            res = validate(TemplateInput(template=t, values=values or {}, dynamic_rows=dynamic_rows), settings, related=related)
            for e in res.rule_errors:
                manual = next((r for r in rules if r.get("id") == e.rule_id), None)
                push(
                    {
                        "key": f"rule:{e.rule_id}:run",
                        "level": "warning" if (manual is not None and manual.get("enabled") is False) else "error",
                        "message": f"{e.rule_id}: qoida bajarilmadi — {e.message}",
                        "target": {"tab": "rules", "ruleId": e.rule_id} if manual is not None else {"tab": "structure"},
                        "ruleId": e.rule_id,
                    }
                )
        except Exception as e:
            push(
                {
                    "key": "engine",
                    "level": "error",
                    "message": f"Tekshiruv dvigateli shablonni o'qiy olmadi: {e}",
                    "target": {"tab": "structure"},
                }
            )

    return out


def _with_safe_keys(t: Template) -> Template:
    """Kodsiz qator / kalitsiz ustun bo'lsa ham model qurilsin (muammoning o'zi alohida xato sifatida chiqadi)."""

    def fix_rows(nodes: list[RowNode]) -> list[RowNode]:
        return [
            {**n, "code": _text(n.get("code")), **({"children": fix_rows(n["children"])} if isinstance(n.get("children"), list) else {})}
            for n in nodes
        ]

    def fix_cols(nodes: list[ColumnNode]) -> list[ColumnNode]:
        return [
            {**n, "key": _text(n.get("key")), **({"children": fix_cols(n["children"])} if isinstance(n.get("children"), list) else {})}
            for n in nodes
        ]

    return {**t, "code": _text(t.get("code")), "rows": fix_rows(t.get("rows") or []), "columns": fix_cols(t.get("columns") or [])}


def _rule_problems(r: Rule, model: TemplateModel, own: Any, templates: list[Template]) -> list[str]:
    """Bitta qo'lda yozilgan qoidaning havola muammolari (o'qiladigan matnlar)."""
    out: list[str] = []

    def has_row(c: Any) -> bool:
        return c in model.row_by_code

    def has_col(p: Any) -> bool:
        return p in model.column_by_path

    def need(v: Any, label: str) -> bool:
        if v is None or v == "" or (isinstance(v, list) and not v):
            out.append(f"{label} ko'rsatilmagan")
            return False
        return True

    def row_ref(c: Any, label: str) -> None:
        if need(c, label) and not has_row(c):
            out.append(f"{label}: {c}-qator mavjud emas")

    def col_pattern(p: str, label: str) -> None:
        if p != "*" and not expand_column_pattern(model, p):
            out.append(f"{label}: «{p}» ustuni mavjud emas")

    def rows_list(v: Any, label: str = "Qatorlar") -> None:
        missing = [c for c in _list_of(v) if not has_row(c)]
        if missing:
            out.append(f"{label}: {', '.join(missing)} mavjud emas")

    def cols_list(v: Any, label: str = "Ustunlar") -> None:
        for p in _list_of(v):
            col_pattern(p, label)

    def col_operand(expr: Any, label: str) -> None:
        """ustun operandi: ustun yo'li yoki ifoda"""
        if not need(expr, label):
            return
        if has_col(expr):
            return
        try:
            unknown = [i for i in expr_identifiers(expr) if resolve_column_ident(i, "", has_col) is None]
            if unknown:
                out.append(f"{label}: mavjud bo'lmagan ustun {', '.join(unknown)}")
        except ExprError as e:
            out.append(f"{label}: formula xato — {e}")

    def cell_ref(ref: Any, label: str) -> None:
        """ "J1:3/kitob" katak manzili (boshqa shablon ham)"""
        if not need(ref, label):
            return
        p = parse_ref(ref, own)
        m = model
        if p.template and p.template != own:
            other = _template_by_code(templates, p.template)
            if other is None:
                out.append(f"{label}: «{p.template}» shabloni topilmadi")
                return
            m = build_model(other)
        if not p.col:
            out.append(f"{label}: ustun ko'rsatilmagan ({ref})")
            return
        tpl_code = p.template if p.template is not None else own
        if p.row not in m.row_by_code:
            out.append(f"{label}: {tpl_code}:{p.row}-qator mavjud emas")
        if p.col not in m.column_by_path:
            out.append(f"{label}: {tpl_code} «{p.col}» ustuni mavjud emas")

    kind = r.get("type")
    if kind in ("row_equals", "row_compare"):
        row_ref(r.get("left"), "Chap qator")
        row_ref(r.get("right"), "O'ng qator")
        cols_list(r.get("columns"))
    elif kind == "row_sum":
        row_ref(r.get("target"), "Jami qator")
        if need(r.get("of"), "Qo'shiluvchi qatorlar"):
            rows_list(r.get("of"), "Qo'shiluvchi qatorlar")
        cols_list(r.get("columns"))
    elif kind in ("col_equals", "col_compare"):
        col_operand(r.get("left"), "Chap ustun")
        col_operand(r.get("right"), "O'ng ustun")
        rows_list(r.get("rows"))
    elif kind == "col_sum":
        if need(r.get("target"), "Jami ustun") and not has_col(r.get("target")):
            out.append(f"Jami ustun: «{r.get('target')}» mavjud emas")
        if need(r.get("of"), "Qo'shiluvchi ustunlar"):
            for p in r["of"]:
                col_pattern(p, "Qo'shiluvchi ustunlar")
        rows_list(r.get("rows"))
    elif kind == "cross_table":
        cell_ref(r.get("left"), "Chap katak")
        cell_ref(r.get("right"), "O'ng katak")
    elif kind in ("period_change", "period_unchanged"):
        if need(r.get("cell"), "Katak"):
            p = parse_ref(r["cell"], own)
            if p.template and p.template != own:
                out.append(f"Katak: davr qoidasi faqat o'z shakliga ({own}) tegishli bo'lishi mumkin")
            else:
                if p.row != "*" and not has_row(p.row):
                    out.append(f"Katak: {p.row}-qator mavjud emas")
                if p.col:
                    col_pattern(p.col, "Katak")
    elif kind == "conditional_required":
        col_operand(r.get("if"), "Shart")
        if need(r.get("then"), "Majburiy ustun"):
            missing = [c for c in (js_trim(s) for s in r["then"].split("|")) if not has_col(c)]
            if missing:
                out.append(f"Majburiy ustun: {', '.join(missing)} mavjud emas")
        rows_list(r.get("rows"))
    elif kind in ("pair_compare", "value_type", "format", "period_cumulative"):
        rows_list(r.get("rows"))
        cols_list(r.get("columns"))
    elif kind in _ROW_RULES:
        cols_list(r.get("columns"))
    return out


def precheck_errors(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i["level"] == "error"]


def issues_by_rule(issues: list[Issue]) -> dict[str, list[Issue]]:
    """Qoida → muammolar (konstruktordagi «Buzuq» belgisi uchun)."""
    out: dict[str, list[Issue]] = {}
    for i in issues:
        rid = i.get("ruleId")
        if not rid:
            continue
        out.setdefault(rid, []).append(i)
    return out


def new_issues(before: list[Issue], after: list[Issue]) -> list[Issue]:
    """Tuzilma o'zgarishi (masalan qator o'chirish) natijasida yangi paydo bo'ladigan muammolar."""
    keys = {i["key"] for i in before}
    return [i for i in after if i["key"] not in keys]
