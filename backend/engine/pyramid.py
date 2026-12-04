"""Ko'rsatkichlar piramidasi: qator daraxti, har bir ota tugun uchun holat (✓ yoki ⚠) va farq."""

from __future__ import annotations

from .context import TemplateData, val
from .jscompat import canon, round6
from .model import FlatRow, column_label
from .values import approx_equal, is_numeric_type, num


def build_pyramid(data: TemplateData) -> list[dict]:
    """Tugun: {"code", "label", "depth", "relation", "auto", "status", "issues", "children"}.
    status: 'ok' | 'warn' | 'info' | 'empty'; relation: 'sum' | 'subset' | 'none' | 'leaf'."""
    model = data.model
    cols = [c for c in model.leaf_columns if not c.computed and is_numeric_type(c.value_type) and c.value_type != "pair"]

    def build(r: FlatRow) -> dict:
        children = [build(model.row_by_code[c]) for c in r.child_codes]
        relation = (r.node.get("childrenRelation") or "none") if r.child_codes else "leaf"
        issues: list[dict] = []
        any_value = False
        for c in cols:
            p = num(val(data, r.code, c.path))
            if p is not None:
                any_value = True
            if relation == "sum" and p is not None:
                s = 0.0
                found = False
                for cc in r.child_codes:
                    v = num(val(data, cc, c.path))
                    if v is not None:
                        s += v
                        found = True
                s = round6(s)
                if found and not approx_equal(p, s):
                    issues.append(
                        {
                            "col": c.path,
                            "colLabel": column_label(model, c.path),
                            "entered": canon(p),
                            "expected": canon(s),
                            "diff": canon(round6(p - s)),
                            "kind": "sum",
                        }
                    )
            if relation == "subset" and p is not None:
                for cc in r.child_codes:
                    v = num(val(data, cc, c.path))
                    if v is not None and v > p + 0.001:
                        issues.append(
                            {
                                "col": c.path,
                                "colLabel": column_label(model, c.path),
                                "entered": canon(v),
                                "expected": canon(p),
                                "diff": canon(v - p),
                                "kind": "subset",
                                "child": cc,
                            }
                        )
        child_warn = any(ch["status"] == "warn" for ch in children)
        if issues:
            status = "warn"
        elif not any_value and not children:
            status = "empty"
        elif relation in ("none", "leaf"):
            status = "warn" if child_warn else "info"
        else:
            status = "ok"
        return {
            "code": r.code,
            "label": r.node.get("label"),
            "depth": r.depth,
            "relation": relation,
            "auto": r.is_auto,
            "status": status,
            "issues": issues,
            "children": children,
        }

    return [build(r) for r in model.rows if r.parent_code is None]
