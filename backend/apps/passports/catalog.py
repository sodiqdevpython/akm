"""Pasport bloklari va maydonlari (docs/passport-spec.md 2-bo'lim; manba — «Блоклар.docx»)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

INT, DECIMAL, FLAG, FORMULA, SYSTEM = "int", "decimal", "flag", "formula", "system"

Number = int | float


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str = INT
    unit: str = ""
    #: formula: (qaysi maydonlardan, hisoblash, izoh)
    inputs: tuple[str, ...] = ()
    compute: Callable[..., float] | None = None
    formula: str = ""

    @property
    def editable(self) -> bool:
        return self.kind in (INT, DECIMAL, FLAG)


def ratio(key: str, label: str, unit: str, top: str, bottom: str, factor: int, formula: str) -> Field:
    return Field(key, label, FORMULA, unit, (top, bottom), lambda a, b: a / b * factor, formula)


_FIELDS = (
    Field("population", "Aholi soni", unit="kishi"),
    Field("orgCount", "AKMlar", SYSTEM, "ta"),
    Field("buildings", "Binolar", unit="ta"),
    Field("rooms", "Xonalar", unit="ta"),
    Field("fund", "Jami fond", unit="nusxa"),
    Field("users", "Foydalanuvchilar", unit="kishi"),
    ratio("coverage", "Aholi qamrovi", "%", "users", "population", 100, "Foydalanuvchilar ÷ Aholi soni × 100"),
    Field("mainBuildings", "Asosiy bino", unit="ta"),
    Field("extraBuildings", "Qo'shimcha bino", unit="ta"),
    Field("overhaul", "Kapital ta'mir talab qiladi", FLAG),
    Field("emergency", "Avariya holatida", FLAG),
    Field("adapted", "Moslashtirilgan obyektlar", FLAG),
    Field("accessible", "Nogironligi bo'lganlar uchun sharoit", FLAG),
    Field("area", "Umumiy maydon", DECIMAL, "m²"),
    Field("computers", "Kompyuterlar", unit="ta"),
    Field("oldComputers", "Eskirgan kompyuterlar", unit="ta"),
    Field("seats", "O'rinlar soni", unit="ta"),
    Field("internet", "Internet ulangan", FLAG),
    Field("newItems", "Yangi kelib tushgan", unit="nusxa"),
    ratio("fundPer1000", "1000 aholiga fond", "nusxa", "fund", "population", 1000, "Jami fond ÷ Aholi soni × 1000"),
    ratio("renewal", "Fondning yangilanishi", "%", "newItems", "fund", 100, "Yangi kelib tushgan ÷ Jami fond × 100"),
    Field("staffUnits", "Shtat birligi", DECIMAL, "ta"),
    Field("staffActual", "Amaldagi shtat", unit="kishi"),
    Field("libraryEducated", "Kutubxona ma'lumotiga ega", unit="kishi"),
    Field("vacancies", "Bo'sh ish o'rinlari", DECIMAL, "ta"),
    Field("trained", "Malaka oshirganlar", unit="kishi"),
    Field("visits", "Tashriflar", unit="ta"),
    Field("issued", "Berilgan resurslar", unit="ta"),
    ratio("visitsPerUser", "Bir foydalanuvchining tashrifi", "marta", "visits", "users", 1, "Tashriflar ÷ Foydalanuvchilar"),
    Field("eResources", "Elektron resurslar", unit="ta"),
    Field("catalogued", "Elektron katalogga kiritilgan", unit="nusxa"),
    ratio("catalogCoverage", "Elektron katalog qamrovi", "%", "catalogued", "fund", 100, "Elektron katalogga kiritilgan ÷ Jami fond × 100"),
    Field("digitized", "Raqamlashtirilgan resurslar", unit="ta"),
    Field("eServices", "Elektron xizmatlar", unit="ta"),
    Field("events", "Tadbirlar", unit="ta"),
    Field("participants", "Ishtirokchilar", unit="kishi"),
    Field("youthParticipants", "Yosh ishtirokchilar", unit="kishi"),
    Field("outreachEvents", "Sayyor tadbirlar", unit="ta"),
    Field("budget", "Ajratilgan mablag'", DECIMAL, "mln so'm"),
    Field("spent", "Sarflangan mablag'", DECIMAL, "mln so'm"),
    ratio("absorption", "O'zlashtirilgan mablag'", "%", "spent", "budget", 100, "Sarflangan ÷ Ajratilgan mablag' × 100"),
    Field("fundBudget", "Fond uchun mablag'", DECIMAL, "mln so'm"),
)
FIELDS: dict[str, Field] = {f.key: f for f in _FIELDS}

#: (kalit, sarlavha, maydonlar) — `fund` va `users` hujjatdagidek ikki blokda ham bor, qiymati bitta
BLOCKS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("main", "Asosiy ma'lumotlar", ("population", "orgCount", "buildings", "rooms", "fund", "users", "coverage")),
    ("building", "Bino", ("mainBuildings", "extraBuildings", "overhaul", "emergency", "adapted", "accessible", "area")),
    ("equipment", "Moddiy-texnik baza", ("computers", "oldComputers", "seats", "internet")),
    ("fund", "Fond", ("fund", "newItems", "fundPer1000", "renewal")),
    ("staff", "Kadrlar", ("staffUnits", "staffActual", "libraryEducated", "vacancies", "trained")),
    ("service", "Xizmat ko'rsatish", ("users", "visits", "issued", "visitsPerUser")),
    ("digital", "Raqamlashtirish", ("eResources", "catalogued", "catalogCoverage", "digitized", "eServices")),
    ("events", "Madaniy-ma'rifiy tadbirlar", ("events", "participants", "youthParticipants", "outreachEvents")),
    ("finance", "Moliya", ("budget", "spent", "absorption", "fundBudget")),
)
