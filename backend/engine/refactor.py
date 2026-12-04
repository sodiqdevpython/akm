"""Shablon ustidagi tuzilmaviy o'zgartirishlar (frontend `lib/templates/refactor.ts`).

Hozircha bitta amal: `rename_template_code` — shablon kodi o'zgarganda (nusxa olishda) o'z havolalarini yangi kodga
ko'chirish. Qator kodi / ustun yo'lini qayta nomlash (`remapReferences`) konstruktorda, brauzerda bajariladi —
server tayyor shablonni oladi.
"""

from __future__ import annotations

import re
from typing import Any

from .jscompat import js_items
from .model import Template

_REF_FIELDS = ("left", "right", "cell", "if", "then")


def rename_template_code(t: Template, code: str) -> Template:
    """Shablon kodi o'zgarsa — o'z havolalari ("J1:…"), "J1-…" bilan boshlanadigan qoida identifikatorlari va
    avto-qoida sozlamalari kalitlari ham yangilanadi. Boshqa shablonga havolalar ("J9:…") tegilmaydi.

    Yangi dict qaytaradi (kirish o'zgartirilmaydi)."""
    old = t.get("code")
    if not old or old == code:
        return {**t, "code": code}

    ref = re.compile(rf"(^|[^A-Za-z0-9_]){re.escape(old)}:")
    prefix = f"{old}-"

    def fix(v: Any) -> Any:
        return ref.sub(lambda m: f"{m.group(1)}{code}:", v) if isinstance(v, str) and v else v

    def fix_id(rule_id: Any) -> Any:
        return code + rule_id[len(old) :] if isinstance(rule_id, str) and rule_id.startswith(prefix) else rule_id

    rules = []
    for r in t.get("rules") or []:
        nxt = {**r, "id": fix_id(r.get("id"))}
        if r.get("type") == "cross_table" or r.get("cell") or r.get("if") or r.get("then"):
            for key in _REF_FIELDS:
                if nxt.get(key) is not None:
                    nxt[key] = fix(nxt[key])
        rules.append(nxt)

    out: Template = {**t, "code": code, "rules": rules}
    overrides = t.get("autoRuleOverrides")
    if overrides is None:
        out.pop("autoRuleOverrides", None)
    else:
        out["autoRuleOverrides"] = {fix_id(k): v for k, v in js_items(overrides)}
    return out
