"""KPI formulalari — bitta joyda: kod, nom, birlik, formula, tavsif.

Nisbiy KPI'lar yig'ilgan son va maxrajdan qayta hisoblanadi (o'rtachaning o'rtachasi emas).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .jscompat import is_finite_number, js_items
from .periods import parse_period
from .values import ValueGrid


@dataclass
class KpiContext:
    #: shablon kodi → samarali (hisoblangan) qiymatlar jadvali
    data: dict[str, ValueGrid]
    population: float | None = None
    #: hisobot intizomi uchun: {"expected": n, "onTime": n}
    submissions: dict | None = None
    #: son yoki dangasa hisoblanadigan funksiya
    quality_index: float | Callable[[], float | None] | None = None
    #: hisobot davri — yilga bog'liq KPI'lar uchun (masalan, obuna dinamikasi)
    period: str | None = None


@dataclass(frozen=True)
class KpiDef:
    code: str
    name: str
    unit: str
    formula: str
    description: str
    decimals: int
    higher_is_better: bool  # yuqori qiymat yaxshimi (trend rangi uchun)
    compute: Callable[[KpiContext], float | None]

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "unit": self.unit,
            "formula": self.formula,
            "description": self.description,
            "decimals": self.decimals,
            "higherIsBetter": self.higher_is_better,
        }


def _n(v: Any) -> float | None:
    return float(v) if is_finite_number(v) else None


def _cell(c: KpiContext, t: str, r: str, col: str) -> float | None:
    return _n(((c.data.get(t) or {}).get(r) or {}).get(col))


def _sum_cols(c: KpiContext, t: str, r: str, prefix: str = "") -> float | None:
    row = (c.data.get(t) or {}).get(r)
    if not row:
        return None
    s = 0.0
    found = False
    for k, v in js_items(row):
        if prefix and not k.startswith(prefix):
            continue
        x = _n(v)
        if x is not None:
            s += x
            found = True
    return s if found else None


def _div(a: float | None, b: float | None, k: float = 1) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return (a / b) * k


def _sum_cells(c: KpiContext, t: str, cells: list[tuple[str, str]]) -> float | None:
    acc: float | None = None
    for row, col in cells:
        v = _cell(c, t, row, col)
        if v is not None:
            acc = (acc or 0.0) + v
    return acc


_SUBS_TYPES = ("mahalliy.gazeta", "mahalliy.jurnal", "mdh.gazeta", "mdh.jurnal", "xorijiy.gazeta", "xorijiy.jurnal")
_J5_LEAVES = ("1", "2.1", "2.2", "2.3", "3.1.1", "3.1.2", "3.2", "4", "5")


def subscription_years(period: str | None) -> dict | None:
    """Obuna dinamikasi uchun solishtiriladigan yillar. J10 da joriy yil ustuni "davr holatiga" (yil boshidan),
    o'tgan yil — to'liq yil; shuning uchun faqat yil oxirida tugaydigan davr (Q4/H2/Y) teng oraliqni beradi."""
    if not period:
        return None
    try:
        p = parse_period(period)
    except ValueError:
        return None
    end_q = p.n if p.kind == "Q" else p.n * 2 if p.kind == "H" else 4
    if end_q != 4:
        return None
    return {"cur": f"y{p.year}", "prev": f"y{p.year - 1}"}


def _online_share(c: KpiContext) -> float | None:
    total = _cell(c, "J2", "1", "jami")
    online = _cell(c, "J2", "1.3", "jami")
    if online is None:
        online = 0.0 if total is not None else None
    return _div(online, total, 100)


def _subscriptions(c: KpiContext) -> float | None:
    years = subscription_years(c.period)
    if not years:
        return None
    cur = _sum_cells(c, "J10", [("org", f"{years['cur']}.{k}") for k in _SUBS_TYPES])
    prev = _sum_cells(c, "J10", [("org", f"{years['prev']}.{k}") for k in _SUBS_TYPES])
    if cur is None or not prev:
        return None
    return (cur / prev - 1) * 100


def _discipline(c: KpiContext) -> float | None:
    if not c.submissions:
        return None
    return _div(_n(c.submissions.get("onTime")), _n(c.submissions.get("expected")), 100)


def _quality(c: KpiContext) -> float | None:
    q = c.quality_index
    return q() if callable(q) else q


KPIS: list[KpiDef] = [
    KpiDef(
        "fund",
        "Umumiy fond",
        "nusxa",
        "J1:1/jami.nusxada",
        "Axborot-kutubxona fondi, davr oxiriga holatiga",
        0,
        True,
        lambda c: _cell(c, "J1", "1", "jami.nusxada"),
    ),
    KpiDef(
        "users",
        "Foydalanuvchilar",
        "kishi",
        "J2:1/jami",
        "Umumiy ro'yxatdagi foydalanuvchilar",
        0,
        True,
        lambda c: _cell(c, "J2", "1", "jami"),
    ),
    KpiDef("visits", "Tashriflar", "marta", "J3:1/jami", "Davr ichidagi tashriflar", 0, True, lambda c: _cell(c, "J3", "1", "jami")),
    KpiDef(
        "loans",
        "Berilgan resurslar",
        "nusxa",
        "J3:2/jami",
        "Foydalanuvchilarga berilgan resurslar",
        0,
        True,
        lambda c: _cell(c, "J3", "2", "jami"),
    ),
    KpiDef(
        "pages",
        "Raqamlashtirilgan sahifalar",
        "sahifa",
        "Σ J4:1.2/*",
        "Davr ichida raqamlashtirilgan sahifalar",
        0,
        True,
        lambda c: _sum_cols(c, "J4", "1.2"),
    ),
    KpiDef(
        "digitized",
        "Raqamlashtirilgan nashrlar",
        "nashr",
        "Σ J4:1.1/*",
        "Elektron versiyaga aylantirilgan nashrlar",
        0,
        True,
        lambda c: _sum_cols(c, "J4", "1.1"),
    ),
    KpiDef(
        "events",
        "Tadbirlar",
        "tadbir",
        "J3:6/jami",
        "Ma'naviy-ma'rifiy va ommaviy tadbirlar",
        0,
        True,
        lambda c: _cell(c, "J3", "6", "jami"),
    ),
    KpiDef(
        "staff",
        "Xodimlar",
        "kishi",
        "J6:T/amaldagi.kishi",
        "Amaldagi xodimlar soni",
        0,
        True,
        lambda c: _cell(c, "J6", "T", "amaldagi.kishi"),
    ),
    KpiDef(
        "visits_per_user",
        "Bir foydalanuvchiga tashriflar",
        "marta",
        "J3:1/jami ÷ J2:1/jami",
        "Tashriflar / foydalanuvchilar",
        2,
        True,
        lambda c: _div(_cell(c, "J3", "1", "jami"), _cell(c, "J2", "1", "jami")),
    ),
    KpiDef(
        "turnover",
        "Fond aylanishi",
        "koeff.",
        "J3:2/jami ÷ J1:1/jami.nusxada",
        "Berilgan resurslar / umumiy fond",
        2,
        True,
        lambda c: _div(_cell(c, "J3", "2", "jami"), _cell(c, "J1", "1", "jami.nusxada")),
    ),
    KpiDef(
        "renewal",
        "Fond yangilanishi",
        "%",
        "J1:4/jami.nusxada ÷ J1:1/jami.nusxada × 100",
        "Yangi olingan nashrlar ulushi",
        2,
        True,
        lambda c: _div(_cell(c, "J1", "4", "jami.nusxada"), _cell(c, "J1", "1", "jami.nusxada"), 100),
    ),
    KpiDef(
        "remote_share",
        "Masofaviy xizmatlar ulushi",
        "%",
        "J3:2/masofa ÷ J3:2/jami × 100",
        "Masofadan berilgan resurslar ulushi",
        1,
        True,
        lambda c: _div(_cell(c, "J3", "2", "masofa"), _cell(c, "J3", "2", "jami"), 100),
    ),
    KpiDef(
        "online_share",
        "Onlayn a'zolik ulushi",
        "%",
        "J2:1.3/jami ÷ J2:1/jami × 100",
        "Onlayn ro'yxatdan o'tganlar ulushi",
        1,
        True,
        _online_share,
    ),
    KpiDef(
        "vacancy",
        "Vakansiya darajasi",
        "%",
        "J6:T/vakant ÷ J6:T/shtat × 100",
        "Bo'sh shtat birliklari ulushi",
        1,
        False,
        lambda c: _div(_cell(c, "J6", "T", "vakant"), _cell(c, "J6", "T", "shtat"), 100),
    ),
    KpiDef(
        "specialists",
        "Sohaviy kadrlar ulushi",
        "%",
        "J6:T/(malumot.ak.*) ÷ J6:T/malumot.jami × 100",
        "Axborot-kutubxona ma'lumotli xodimlar ulushi",
        1,
        True,
        lambda c: _div(_sum_cols(c, "J6", "T", "malumot.ak."), _cell(c, "J6", "T", "malumot.jami"), 100),
    ),
    KpiDef(
        "coverage",
        "Aholi qamrovi",
        "%",
        "J2:1/jami ÷ hudud aholisi × 100",
        "Foydalanuvchilar / aholi (tashkilot ma'lumotnomasidan)",
        2,
        True,
        lambda c: _div(_cell(c, "J2", "1", "jami"), _n(c.population), 100),
    ),
    KpiDef(
        "subscriptions",
        "Obuna dinamikasi",
        "%",
        "J10 davr yili obunalari ÷ o'tgan yil − 1",
        "Davriy nashrlarga obuna soni o'zgarishi (faqat to'liq yil bo'yicha: yil oxirida tugaydigan davrlar)",
        1,
        True,
        _subscriptions,
    ),
    KpiDef(
        "social",
        "Ijtimoiy tarmoq auditoriyasi",
        "obunachi",
        "Σ J5:*/subs",
        "Barcha rasmiy sahifalar obunachilari",
        0,
        True,
        lambda c: _sum_cells(c, "J5", [(r, "subs") for r in _J5_LEAVES]),
    ),
    KpiDef(
        "discipline",
        "Hisobot intizomi",
        "%",
        "o'z vaqtida yuborilgan ÷ jami kutilgan × 100",
        "Muddatida yuborilgan hisobotlar ulushi",
        1,
        True,
        _discipline,
    ),
    KpiDef(
        "quality",
        "O'rtacha sifat indeksi",
        "ball",
        "0.3 × to'liqlik% + 0.5 × muvofiqlik + 0.2 × o'z vaqtida%",
        "7-bo'lim",
        1,
        True,
        _quality,
    ),
]

KPI_BY_CODE: dict[str, KpiDef] = {k.code: k for k in KPIS}


def compute_kpis(ctx: KpiContext) -> dict[str, float | None]:
    """Barcha KPI qiymatlari: kod → son yoki None (ma'lumot yetarli emas)."""
    return {k.code: k.compute(ctx) for k in KPIS}


def delta_unit_of(code: str) -> str:
    """KPI o'zgarishi qaysi birlikda ko'rsatiladi: foizli KPI — foiz punkti, ball — ball, qolganlari — nisbiy %."""
    k = KPI_BY_CODE.get(code)
    if k is None:
        return "%"
    if k.unit == "%":
        return "p.p."
    if k.unit == "ball":
        return "ball"
    return "%"


def delta_of(a: float | None, b: float | None, unit: str = "%") -> float | None:
    """Ikki qiymat orasidagi o'zgarish: 'p.p.'/'ball' — ayirma (a − b), '%' — nisbiy (a − b) / |b| × 100.
    b = 0 yoki qiymat yo'q bo'lsa — None."""
    if not is_finite_number(a) or not is_finite_number(b):
        return None
    if unit != "%":
        return a - b  # type: ignore[operator]
    if b == 0:
        return None
    return ((a - b) / abs(b)) * 100  # type: ignore[operator,arg-type]


def kpi_delta(code: str, a: float | None, b: float | None) -> dict:
    """KPI kodi bo'yicha o'zgarish va uning birligi."""
    unit = delta_unit_of(code)
    return {"value": delta_of(a, b, unit), "unit": unit}
