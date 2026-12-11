"""«ЕРП маданият» bino savolnomasi (`.docx`) → profil qiymatlari va suratlar (docs/org-import-spec.md 2–3-bo'limlar).

Django va bazaga bog'liq emas: faqat fayl o'qiladi. Tashkilotni moslash va bazaga yozish — `extract_buildings` /
`import_buildings` buyruqlarida.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
VML = "{urn:schemas-microsoft-com:vml}"

#: bino fotosi turadigan qator (qolgan rasmlar — xona rasmlari)
BUILDING_PHOTO_ROW = "Бино ҳолатидан фотолавҳалар"

# ───────────── kirill → lotin (o'zbek) ─────────────

_VOWELS = set("аеёиоуэюяўАЕЁИОУЭЮЯЎ")
_LETTERS = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ў": "o'",
    "қ": "q", "ғ": "g'", "ҳ": "h",
}  # fmt: skip
_PUNCT = {"“": '"', "”": '"', "„": '"', "«": '"', "»": '"', "’": "'", "ʼ": "'", "‘": "'", "`": "'", "–": "-", "—": "-"}


def latin(text: str) -> str:
    """Kirill yozuvidagi o'zbekcha matnni lotin yozuviga o'giradi (lotin harflar va raqamlar o'zgarmaydi)."""
    out: list[str] = []
    for i, ch in enumerate(text):
        low = ch.lower()
        prev = text[i - 1] if i else ""
        if low == "е":
            value = "ye" if (not prev or not prev.isalpha() or prev in _VOWELS or prev.lower() in "ъь") else "e"
        elif low == "ц":
            value = "ts" if prev in _VOWELS else "s"
        elif low in _LETTERS:
            value = _LETTERS[low]
        else:
            out.append(_PUNCT.get(ch, ch))
            continue
        if ch != low and value:
            nxt = text[i + 1] if i + 1 < len(text) else ""
            whole_upper = (nxt.isalpha() and nxt.isupper()) or (prev.isalpha() and prev.isupper() and not nxt.isalpha())
            value = value.upper() if whole_upper else value[0].upper() + value[1:]
        out.append(value)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def skeleton(name: str) -> str:
    """Nomni moslash kaliti: lotin undoshlari (`q→k`, `x→h`), takrorsiz. «Қўрғонтепа» = «Qo'rg'ontepa» = «Кургон тепа»."""
    text = latin(name).lower().replace("'", "")
    text = text.replace("q", "k").replace("x", "h")
    letters = [c for c in text if c.isalpha() and c not in "aeiouy"]
    return "".join(c for i, c in enumerate(letters) if i == 0 or c != letters[i - 1])


# ───────────── docx o'qish ─────────────


@dataclass
class Image:
    data: bytes
    row: str  # qaysi qatorda turgani (bo'lim / qator)

    @property
    def building(self) -> bool:
        return self.row.endswith(BUILDING_PHOTO_ROW)


@dataclass
class Questionnaire:
    path: Path
    title: list[str] = field(default_factory=list)
    sections: dict[str, dict[str, str]] = field(default_factory=dict)
    images: list[Image] = field(default_factory=list)

    def value(self, label: str, section: str | None = None) -> str:
        """Qator qiymati (bo'lim nomi bo'shliqlarsiz solishtiriladi). Bo'sh bo'lsa — keyingi bo'limdagi shu nomli qator."""
        for name, rows in self.sections.items():
            if section and section not in name.replace(" ", ""):
                continue
            found = clean(rows.get(label, ""))
            if found:
                return found
        return ""


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _text(el: ET.Element) -> str:
    return " ".join("".join(t.text or "" for t in p.iter(W + "t")) for p in el.iter(W + "p")).strip()


def _images(el: ET.Element) -> list[str]:
    found = [e.get(REL + "embed") for e in el.iter(DRAWING + "blip")] + [e.get(REL + "id") for e in el.iter(VML + "imagedata")]
    return [x for x in found if x]


def read(path: Path) -> Questionnaire:
    """Savolnomani o'qiydi: sarlavha qatorlari, bo'limlar (bitta to'ldirilgan katakli qator — bo'lim nomi), rasmlar."""
    q = Questionnaire(path=path)
    with zipfile.ZipFile(path) as z:
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("word/_rels/document.xml.rels"))}
        body = ET.fromstring(z.read("word/document.xml")).find(W + "body")
        section = ""

        def media(rid: str) -> bytes:
            return z.read("word/" + str(rels[rid]).lstrip("/").removeprefix("word/"))

        for el in body if body is not None else []:
            if el.tag == W + "p":
                if text := _text(el):
                    q.title.append(clean(text))
                q.images.extend(Image(media(rid), "") for rid in _images(el))
            elif el.tag == W + "tbl":
                for row in el.iter(W + "tr"):
                    cells = row.findall(W + "tc")
                    values = [_text(c) for c in cells]
                    filled = [v for v in values if v]
                    rids = _images(row)
                    if len(cells) <= 2 and len(filled) == 1 and not rids:
                        section = clean(filled[0])
                        continue
                    label = clean(values[1] if len(values) > 1 else values[0])
                    if label:
                        q.sections.setdefault(section, {}).setdefault(label, values[3] if len(values) > 3 else "")
                    q.images.extend(Image(media(rid), f"{section} / {label}") for rid in rids)
    return q


# ───────────── qiymatlar ─────────────

_ORG_NAME = re.compile(r"\(\s*(?P<name>[^()]*?ахборот[\s\-–]*кутубхона\s+маркази)", re.IGNORECASE)
_PLACE = re.compile(r"^(?P<place>.+?)\s+(?P<kind>туман|шаҳар|вилояти|вилоят)\b", re.IGNORECASE)


def _library_name(text: str) -> str:
    return clean(re.sub(r"ахборот[\s\-–]*кутубхона", "ахборот-кутубхона", text, flags=re.IGNORECASE))


def organization_name(q: Questionnaire) -> str:
    """Tashkilotning to'liq nomi (kirill): sarlavhadagi «(… маркази …)», bo'lmasa kadastrdagi «Тўлиқ номланиши»."""
    for line in q.title:
        if m := _ORG_NAME.search(line):
            return _library_name(m.group("name"))
    cadastre = q.value("Тўлиқ номланиши", "Кадастр")
    return _library_name(cadastre) if "кутубхона" in cadastre.lower() else ""


def place(q: Questionnaire) -> tuple[str, str]:
    """(joy nomi, turi): turi — `region` / `district` / `city`. Nomdan, bo'lmasa fayl nomidan."""
    name = re.sub(r"^.*?номидаги\s+", "", organization_name(q), flags=re.IGNORECASE)
    if m := _PLACE.match(name):
        kind = m.group("kind").lower()
        return clean(m.group("place")), "city" if kind == "шаҳар" else "region" if kind.startswith("вилоят") else "district"
    stem = re.split(r"[_\s(]", q.path.stem, maxsplit=1)[0]
    return stem, "region" if "вилоят" in q.path.stem.lower() else "district"


def _number(text: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", text.replace(" ", ""))
    return float(m.group().replace(",", ".")) if m else None


def _count(text: str) -> int | None:
    m = re.fullmatch(r"(\d+)\s*(та)?", clean(text))
    return int(m.group(1)) if m else None


def founded_year(text: str, today: date | None = None) -> int | None:
    last = (today or date.today()).year
    return next((int(y) for y in re.findall(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", text) if 1900 <= int(y) <= last), None)


def wifi(text: str) -> bool | None:
    low = text.lower()
    if "wifi" in low or "wi-fi" in low:
        return True
    if "мавжуд эмас" in low:
        return False
    return None


def profile_values(q: Questionnaire) -> dict[str, Any]:
    """Profil yo'li → qiymat (faqat aniqlanganlari). Hudud va tuman nomi bazadagi tashkilotdan qo'yiladi (buyruqda)."""
    values: dict[str, Any] = {}
    if name := organization_name(q):
        values["profile.fullName"] = latin(name)
    if street := q.value("Манзил", "Кадастр"):
        values["profile.address.street"] = re.sub(r"(\d)-\s+(?=\w)", r"\1-", latin(street)).rstrip(" .,")
    if (year := founded_year(q.value("Ташкил этилган йили"))) is not None:
        values["profile.foundedYear"] = year
    area = _number(q.value("Умумий майдон", "Бино") or q.value("Умумий майдон", "Кадастр"))
    if area:
        values["profile.building.areaM2"] = round(area)
    seats = _count(q.value("Хона қуввати (ўрин сони)"))
    if seats is None:
        seats = _count(q.value("Бино қуввати (ўрин сони)"))
    if seats:
        values["profile.building.seats"] = seats
    if (has_wifi := wifi(q.value("Интернет тури"))) is not None:
        values["profile.building.wifi"] = has_wifi
    return values


def district_label(place_name: str, kind: str) -> str:
    """Profildagi «tuman» qatori: «X tumani» / «X shahri»."""
    return f"{latin(place_name)} {'shahri' if kind == 'city' else 'tumani'}"


def image_extension(data: bytes) -> str | None:
    """Rasm turi faqat mazmun sarlavhasidan: JPEG yoki PNG; boshqasi — None."""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    return None
