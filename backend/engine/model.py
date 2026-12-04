"""Shakl modeli: ustun va qator daraxtlaridan tekis indekslar (barg ustunlar, qatorlar), katak turi.

Shablon — JSON ko'rinishidagi dict (frontend `ReportTemplate` bilan bir xil kalitlar: columns, rows, rules,
disabledCells, scoring, autoRuleOverrides …). Bazada ham shu ko'rinishda (JSONB) saqlanadi.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .values import is_numeric_type

Template = dict
ColumnNode = dict
RowNode = dict


@dataclass
class LeafColumn:
    path: str  # "kitob.nomda"
    key: str
    node: ColumnNode
    ancestors: list[ColumnNode]  # ota ustunlar zanjiri (ildizdan)
    parent_path: str  # "kitob" yoki ""
    labels: list[Any]  # ["Kitob", "nomda"]
    value_type: str | None
    decimals: int | None
    unit: str | None
    measure: str | None
    computed: str | None
    historical: bool
    required: bool
    index: int


@dataclass
class FlatRow:
    code: str
    node: RowNode
    depth: int
    parent_code: str | None
    child_codes: list[str]
    is_leaf: bool
    measure: str | None
    value_type: str | None
    is_auto: bool  # tizim hisoblaydigan yig'indi qator (aggregateMode: auto + childrenRelation: sum)
    is_formula: bool  # qator formulasi (J6 "T")
    dynamic: bool
    index: int


@dataclass
class HeaderCell:
    label: Any
    path: str
    col_span: int
    row_span: int
    is_leaf: bool
    node: ColumnNode


@dataclass
class TemplateModel:
    template: Template
    code: str
    leaf_columns: list[LeafColumn]
    column_by_path: dict[str, LeafColumn]
    rows: list[FlatRow]
    row_by_code: dict[str, FlatRow]
    header_rows: list[list[HeaderCell]]
    disabled: set[str] = field(default_factory=set)


def _children(node: dict) -> list:
    c = node.get("children")
    return c if isinstance(c, list) else []


def _inherit(ancestors: list[ColumnNode], key: str) -> Any:
    for a in reversed(ancestors):
        if a.get(key) is not None:
            return a[key]
    return None


def _own_or_inherited(node: ColumnNode, ancestors: list[ColumnNode], key: str) -> Any:
    v = node.get(key)
    return v if v is not None else _inherit(ancestors, key)


def build_leaf_columns(columns: list[ColumnNode]) -> list[LeafColumn]:
    out: list[LeafColumn] = []

    def walk(nodes: list[ColumnNode], ancestors: list[ColumnNode], prefix: str) -> None:
        for node in nodes:
            path = f"{prefix}.{node['key']}" if prefix else node["key"]
            kids = _children(node)
            if kids:
                walk(kids, [*ancestors, node], path)
                continue
            chain = [*ancestors, node]
            out.append(
                LeafColumn(
                    path=path,
                    key=node["key"],
                    node=node,
                    ancestors=ancestors,
                    parent_path=prefix,
                    labels=[c.get("label") for c in chain],
                    value_type=_own_or_inherited(node, ancestors, "valueType"),
                    decimals=_own_or_inherited(node, ancestors, "decimals"),
                    unit=_own_or_inherited(node, ancestors, "unit"),
                    measure=_own_or_inherited(node, ancestors, "measure"),
                    computed=node.get("computed"),
                    historical=bool(node.get("historical") or any(a.get("historical") for a in ancestors)),
                    required=bool(node.get("required") or any(a.get("required") for a in ancestors)),
                    index=len(out),
                )
            )

    walk(columns, [], "")
    return out


def merge_dynamic_rows(rows: list[RowNode], dynamic_rows: dict[str, list[RowNode]] | None = None) -> list[RowNode]:
    """Shablon qatorlari + hisobotdagi dinamik (AKM qo'shgan) qatorlar."""
    if not dynamic_rows:
        return rows

    def walk(nodes: list[RowNode]) -> list[RowNode]:
        res = []
        for n in nodes:
            extra = dynamic_rows.get(n["code"]) or []
            kids = walk(n["children"]) if isinstance(n.get("children"), list) else []
            merged = [*kids, *({**e, "dynamic": True} for e in extra)]
            res.append({**n, "children": merged} if merged else {**n})
        return res

    top = walk(rows)
    root_extra = dynamic_rows.get("__root__") or []
    return [*top, *({**e, "dynamic": True} for e in root_extra)]


def flatten_rows(rows: list[RowNode]) -> list[FlatRow]:
    out: list[FlatRow] = []

    def walk(nodes: list[RowNode], depth: int, parent: FlatRow | None) -> None:
        for node in nodes:
            kids = _children(node)
            has_kids = bool(kids)
            measure = node.get("measure")
            if measure is None and parent is not None:
                measure = parent.measure
            relation = node.get("childrenRelation")
            flat = FlatRow(
                code=node["code"],
                node=node,
                depth=depth,
                parent_code=parent.code if parent else None,
                child_codes=[c["code"] for c in kids],
                is_leaf=not has_kids,
                measure=measure,
                value_type=node.get("valueType"),
                is_auto=has_kids and node.get("aggregateMode") == "auto" and (relation if relation is not None else "sum") == "sum",
                is_formula=bool(node.get("computed")),
                dynamic=bool(node.get("dynamic") or (parent.dynamic if parent else False)),
                index=len(out),
            )
            out.append(flat)
            if has_kids:
                walk(kids, depth + 1, flat)

    walk(rows, 0, None)
    return out


def build_header_rows(columns: list[ColumnNode]) -> list[list[HeaderCell]]:
    """Ko'p qavatli sarlavha (Excel eksport va jadval uchun): har bir daraja — kataklar ro'yxati."""

    def depth_of(n: ColumnNode) -> int:
        kids = _children(n)
        return 1 + max(depth_of(c) for c in kids) if kids else 1

    def leaf_count(n: ColumnNode) -> int:
        kids = _children(n)
        return sum(leaf_count(c) for c in kids) if kids else 1

    max_depth = max([1, *(depth_of(c) for c in columns)])
    rows: list[list[HeaderCell]] = [[] for _ in range(max_depth)]

    def walk(nodes: list[ColumnNode], level: int, prefix: str) -> None:
        for n in nodes:
            path = f"{prefix}.{n['key']}" if prefix else n["key"]
            kids = _children(n)
            is_leaf = not kids
            rows[level].append(
                HeaderCell(
                    label=n.get("label"),
                    path=path,
                    col_span=leaf_count(n),
                    row_span=max_depth - level if is_leaf else 1,
                    is_leaf=is_leaf,
                    node=n,
                )
            )
            if not is_leaf:
                walk(kids, level + 1, path)

    walk(columns, 0, "")
    return rows


def build_model(template: Template, dynamic_rows: dict[str, list[RowNode]] | None = None) -> TemplateModel:
    columns = template.get("columns") or []
    leaf_columns = build_leaf_columns(columns)
    rows = flatten_rows(merge_dynamic_rows(template.get("rows") or [], dynamic_rows))
    return TemplateModel(
        template=template,
        code=template["code"],
        leaf_columns=leaf_columns,
        column_by_path={c.path: c for c in leaf_columns},
        rows=rows,
        row_by_code={r.code: r for r in rows},
        header_rows=build_header_rows(columns),
        disabled=set(template.get("disabledCells") or []),
    )


def cell_value_type(model: TemplateModel, row: str, col: str) -> str | None:
    """Katakning qiymat turi: qator turi (masalan juftlik) ustun turidan ustun turadi."""
    r = model.row_by_code.get(row)
    c = model.column_by_path.get(col)
    col_type = c.value_type if c else None
    if r is not None and r.value_type and is_numeric_type(col_type):
        return r.value_type
    return col_type


def cell_measure(model: TemplateModel, row: str, col: str) -> str | None:
    c = model.column_by_path.get(col)
    if c is not None and c.measure is not None:
        return c.measure
    r = model.row_by_code.get(row)
    return r.measure if r is not None else None


def cell_kind(model: TemplateModel, row: str, col: str) -> str:
    """'input' | 'computed' | 'disabled' | 'historical'"""
    r = model.row_by_code.get(row)
    c = model.column_by_path.get(col)
    if r is None or c is None:
        return "disabled"
    if f"{row}/{col}" in model.disabled:
        return "disabled"
    numeric = is_numeric_type(cell_value_type(model, row, col))
    if (r.is_auto or r.is_formula) and not numeric:
        return "disabled"
    if c.computed:
        return "computed"
    if r.is_auto or r.is_formula:
        return "computed"
    if c.historical:
        return "historical"
    return "input"


def expand_column_pattern(model: TemplateModel, p: str) -> list[LeafColumn]:
    if p == "*":
        return model.leaf_columns
    if p.endswith(".*"):
        prefix = p[:-2] + "."
        return [c for c in model.leaf_columns if c.path.startswith(prefix)]
    exact = model.column_by_path.get(p)
    if exact is not None:
        return [exact]
    return [c for c in model.leaf_columns if c.path.startswith(p + ".")]


def match_columns(model: TemplateModel, pattern: str | list[str] | None) -> list[LeafColumn]:
    """Ustun naqshini barg ustunlarga yoyadi: "*", "toifa.*", "jins" (guruh), "jins.jami"."""
    if pattern is None:
        return model.leaf_columns
    patterns = pattern if isinstance(pattern, list) else [pattern]
    seen: dict[str, LeafColumn] = {}
    for p in patterns:
        for c in expand_column_pattern(model, p):
            seen.setdefault(c.path, c)
    return sorted(seen.values(), key=lambda c: c.index)


def match_rows(model: TemplateModel, pattern: str | list[str] | None, leaf_only: bool = False) -> list[FlatRow]:
    """Qator naqshi. "*" — barcha qatorlar, tizim avtomatik yig'adigan (auto) qatorlardan tashqari:
    ular faqat bolalar hosilasi, tekshirish takroriy topilmalar beradi."""
    if pattern is None or pattern == "*":
        base = [r for r in model.rows if r.is_leaf] if leaf_only else model.rows
        return [r for r in base if not r.is_auto]
    patterns = pattern if isinstance(pattern, list) else [pattern]
    out = []
    for p in patterns:
        r = model.row_by_code.get(p) if isinstance(p, str) else None
        if r is not None:
            out.append(r)
    return out


def descendants(model: TemplateModel, code: str) -> list[FlatRow]:
    """Ota qatorning barcha avlodlari."""
    r = model.row_by_code.get(code)
    if r is None:
        return []
    out: list[FlatRow] = []
    for c in r.child_codes:
        child = model.row_by_code.get(c)
        if child is not None:
            out.append(child)
            out.extend(descendants(model, c))
    return out


def row_label(model: TemplateModel, code: str) -> str:
    r = model.row_by_code.get(code)
    return r.node.get("label", code) if r is not None else code


def column_label(model: TemplateModel, path: str) -> str:
    c = model.column_by_path.get(path)
    # JS Array.join: yo'q (undefined/null) element bo'sh satr bo'ladi
    return " › ".join("" if x is None else str(x) for x in c.labels) if c is not None else path
