"""Katak manzili sintaksisi (qoidalarda va UI'da bir xil):

<SHABLON>:<qatorKodi>/<ustun.yo'li>     masalan  J1:3.1.2/kitob.nusxada
'*' — barcha qator yoki barcha barg ustunlar; 'toifa.*' — guruh ichidagi barglar.
"""

from __future__ import annotations

from dataclasses import dataclass

from .jscompat import js_trim


@dataclass(frozen=True)
class CellRef:
    template: str | None
    row: str
    col: str | None


def parse_ref(ref: str, default_template: str | None = None) -> CellRef:
    trimmed = js_trim(ref)
    template = default_template
    rest = trimmed
    colon = trimmed.find(":")
    if colon > 0:
        template = trimmed[:colon]
        rest = trimmed[colon + 1 :]
    slash = rest.find("/")
    if slash < 0:
        return CellRef(template, rest, None)
    return CellRef(template, rest[:slash], rest[slash + 1 :])


def format_ref(template: str | None, row: str, col: str | None = None) -> str:
    base = f"{row}/{col}" if col else row
    return f"{template}:{base}" if template else base


def cell_key(row: str, col: str) -> str:
    """ "rowCode/col.path" — hisobot ichidagi katak kaliti."""
    return f"{row}/{col}"


def split_cell_key(key: str) -> tuple[str, str]:
    i = key.find("/")
    if i < 0:
        return key[:-1], key
    return key[:i], key[i + 1 :]


def strip_template(ref: str) -> str:
    """ "J2:2/yosh.y6_15" → "2/yosh.y6_15" """
    i = ref.find(":")
    return ref[i + 1 :] if i > 0 else ref


def is_wildcard(pattern: str) -> bool:
    return pattern == "*" or pattern.endswith(".*")
