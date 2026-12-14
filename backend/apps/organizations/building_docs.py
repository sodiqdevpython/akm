"""«ЕРП маданият» bino savolnomasi (`.docx`) → profil qiymatlari va suratlar (docs/org-import-spec.md 2–3-bo'limlar).

Django va bazaga bog'liq emas: faqat fayl o'qiladi. Tashkilotni moslash va bazaga yozish — `extract_buildings` /
`import_buildings` buyruqlarida.
"""

from __future__ import annotations

import re
import zipfile
from collections import Counter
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


def label_key(text: str) -> str:
    """Qator / bo'lim nomini solishtirish kaliti: yozuvdan (kirill / lotin), katta-kichik harf, tutuq belgisi va
    bo'shliqlardan qat'i nazar. «Кадастр маълумотлари» = «Kadastr ma’lumotlari»."""
    return re.sub(r"[\W_]+", "", latin(text).lower())


# ───────────── docx o'qish ─────────────


@dataclass
class Image:
    data: bytes
    row: str  # qaysi qatorda turgani (bo'lim / qator)

    @property
    def building(self) -> bool:
        return label_key(self.row).endswith(label_key(BUILDING_PHOTO_ROW))


@dataclass
class Questionnaire:
    path: Path
    title: list[str] = field(default_factory=list)
    sections: dict[str, dict[str, str]] = field(default_factory=dict)
    images: list[Image] = field(default_factory=list)
    broken_images: int = 0  # havolasi bor, lekin faylda yo'q rasmlar («NULL» va h.k.)

    def value(self, label: str, section: str | None = None) -> str:
        """Qator qiymati (nomlar `label_key` bilan — kirill yoki lotin savolnoma). Bo'sh bo'lsa — keyingi bo'limdagi
        shu nomli qator."""
        want, part = label_key(label), label_key(section or "")
        for name, rows in self.sections.items():
            if part and part not in label_key(name):
                continue
            for row_label, row_value in rows.items():
                if label_key(row_label) == want and (found := clean(row_value)):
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

        names = set(z.namelist())

        def pictures(rids: list[str], row: str) -> list[Image]:
            found = []
            for rid in rids:
                name = "word/" + str(rels.get(rid, "")).lstrip("/").removeprefix("word/")
                if name in names and name != "word/":
                    found.append(Image(z.read(name), row))
                else:
                    q.broken_images += 1
            return found

        for el in body if body is not None else []:
            if el.tag == W + "p":
                if text := _text(el):
                    q.title.append(clean(text))
                q.images.extend(pictures(_images(el), ""))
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
                    q.images.extend(pictures(rids, f"{section} / {label}"))
    return q


# ───────────── tashkilotni aniqlash ─────────────

# viloyat / respublika AKM: «… viloyati Axborot-…», «… Respublikasi Axborot-…» (Qoraqalpog'iston), «QR AKM».
# «… Respublikasi Axborot-kutubxona markaziga qarashli Ellikqal'a tumani …» — yuqori tashkilot, viloyat AKM emas.
_REGION = re.compile(r"\b(viloyat(i)?|respublika(si)?)\s+(axborot(?![\s\-–]*kutubxona\s+markaziga)|akm\b)|\bqr\s+akm\b", re.IGNORECASE)
_NAME = re.compile(r"(?P<pre>[^()\"«»“”\n]*?)\baxborot[\s\-–]*kutubxona\s+markaz(i|ining)\b", re.IGNORECASE)
_PLACE_BEFORE_KIND = re.compile(r"(?P<words>(?:[A-Za-z'][A-Za-z']*\s+){1,2})(?P<kind>tuman|shahar)\b", re.IGNORECASE)
_LOWER_WORDS = {"tuman", "tumani", "shahar", "shahri", "viloyat", "viloyati", "nomidagi"}
_NOT_PLACE = {"viloyati", "viloyat", "va", "bino", "inshoot", "inshootlar", "jadval", "akm", "takm", "savolnomaga"}


@dataclass
class Identity:
    """Savolnoma kimniki: viloyat AKM yoki joy (lotin) + turi. `kind` — `region` / `district` / `city` / None (noma'lum)."""

    kind: str | None
    place: str = ""
    known: bool = False  # joy hududdagi mavjud tashkilotlardan topildimi


def texts(q: Questionnaire) -> list[str]:
    """Tashkilot nomi uchrashi mumkin bo'lgan matnlar (lotinda), ishonchliligi bo'yicha tartibda."""
    raw = [
        *q.title,
        q.value("Тўлиқ номланиши", "Кадастр"),
        q.value("Тўлиқ номланиши", "Кампус"),
        q.value("Тўлиқ номланиши", "Бино"),
        q.value("Туман", "Кадастр"),
        q.value("Қисқа номланиши"),
        re.sub(r"[_]+", " ", q.path.stem),
    ]
    return [latin(t) for t in raw if t]


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def _kind_after(words: list[str], index: int) -> str | None:
    nxt = words[index] if index < len(words) else ""
    if nxt.startswith("shah"):
        return "city"
    if nxt.startswith("tuman"):
        return "district"
    return None


def _initial(text: str) -> str:
    """Birinchi harf (`q→k`, `x→h`) — skeleti bir xil, lekin boshqa so'zni ajratish uchun: «o'quv» ≠ «Quva»."""
    first = latin(text).lower().lstrip("'")[:1]
    return {"q": "k", "x": "h"}.get(first, first)


def _known_place(words: list[str], known: dict[str, str]) -> tuple[str, str | None] | None:
    """Matndagi birinchi reestr joyi (2 yoki 1 so'zli) va undan keyingi tur so'zi («tuman» / «shahar»)."""
    for i in range(len(words)):
        for n in (2, 1):
            window = words[i : i + n]
            if len(window) < n or any(w in _NOT_PLACE for w in window):
                continue
            joined = " ".join(window)
            name = known.get(skeleton(joined))
            if name is None or abs(len(joined.replace("'", "")) - len(name.replace("'", ""))) > 3:
                continue
            if _initial(joined) != _initial(name):
                continue
            if (words[i + n] if i + n < len(words) else "").startswith("viloyat"):
                continue  # «Jizzax viloyati …» — hudud nomi
            return name, _kind_after(words, i + n)
    return None


def identify(q: Questionnaire, known: dict[str, str]) -> Identity:
    """Viloyat AKMmi, yoki qaysi tuman / shahar. `known` — hududdagi joylar: `skeleton(nom)` → nom (lotin).

    Avval reestrdagi joy nomi qidiriladi (sarlavha, kadastrdagi nom va «Туман», qisqa nom, fayl nomi); «X viloyati» dagi
    X — joy emas. Topilmasa — «<Nom> tuman / shahar» ko'rinishidagi yangi joy; u ham bo'lmasa — noma'lum."""
    all_texts = texts(q)
    if any(_REGION.search(t) for t in all_texts):
        return Identity("region")
    # har matndagi birinchi reestr joyi — «ovoz»; ko'p uchragani olinadi (teng bo'lsa — oldin uchragani). Sarlavha
    # boshqa tashkilot faylidan ko'chirilgan bo'lsa ham, nom / tuman / qisqa nom / fayl nomi ustun keladi.
    found: list[tuple[str, str | None]] = []
    for text in all_texts:
        if hit := _known_place(_words(text), known):
            found.append(hit)
    if found:
        votes = Counter(name for name, _kind in found)
        best = max(votes, key=lambda name: (votes[name], -next(i for i, (n, _k) in enumerate(found) if n == name)))
        kind = next(k for n, k in found if n == best)
        return Identity(kind, best, known=True)
    for text in all_texts:
        for m in _PLACE_BEFORE_KIND.finditer(text):
            words = [w for w in m.group("words").split() if w.lower() not in _NOT_PLACE and not w.isdigit()]
            words = words[-2:] if len(words) == 2 and all(w[0].isupper() for w in words) else words[-1:]
            if words and len(words[0]) > 2:
                place = " ".join(w.capitalize() if w.isupper() else w for w in words)
                return Identity("city" if m.group("kind").lower() == "shahar" else "district", place)
    return Identity(None)


def full_name(q: Questionnaire, who: Identity) -> str:
    """To'liq nom (lotin): «… axborot-kutubxona markazi» — faqat ichida shu joy (viloyat AKM — «viloyat» / «respublika») nomi bo'lsa."""
    for text in texts(q)[: len(q.title) + 3]:  # sarlavha va kadastr / kampus / bino dagi to'liq nom
        for m in _NAME.finditer(text):
            pre = clean(m.group("pre").rsplit(":", 1)[-1]).strip(" ,.-–")  # «Изоҳ: Сирдарё туман …» → «Сирдарё туман …»
            # «Alisher Navoiy nomidagi Milliy kutubxona tasarrufidagi …», «… markaziga qarashli …» — yuqori tashkilot
            pre = re.sub(r"^.*\b(tasarrufidagi|qarashli|tizimidagi)\s+", "", pre, flags=re.IGNORECASE)
            if who.kind == "region":
                if not re.search(r"viloyat|respublika", pre, re.IGNORECASE):
                    continue
            else:
                if not who.place or skeleton(who.place) not in skeleton(pre):
                    continue
                if not re.search(r"\b(tuman|tumani|shahar|shahri)\b", pre, re.IGNORECASE):
                    continue  # «Gallaorol axborot-kutubxona markazi» — turi yo'q, reestrdagi nom qoladi
                pre = re.sub(r"^.*?\b(viloyati?|respublikasi)\s+(?=.*\b(tuman|shahar))", "", pre, flags=re.IGNORECASE)
            if pre.isupper():
                pre = pre.title().replace("'S", "'s")
            pre = " ".join(w.lower() if w.lower() in _LOWER_WORDS else w for w in pre.split())
            pre = re.sub(r"\b(tuman|shahar)i$", r"\1", pre)  # «Qorovulbozor tumani axborot…» → «… tuman axborot…»
            return f"{pre} axborot-kutubxona markazi"
    return ""


# ───────────── qiymatlar ─────────────


def _number(text: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", text.replace(" ", ""))
    return float(m.group().replace(",", ".")) if m else None


_AREA = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:м2|м²|кв\.?\s*м|квм|m2|m²|кв\.?\s*метр)", re.IGNORECASE)
_FRACTION = re.compile(r"\d\s*/\s*\d")
# «1.252 m²» — ming ajratgichli 1252 mi, kasr 1,252 mi — noaniq
_THOUSANDS = re.compile(r"(?<![\d.,])\d{1,3}[.,]\d{3}(?![\d.,])")
_HOUSE = re.compile(r"\d+\s*[a-zа-я]?\s*-?\s*(?:уй|uy)\b", re.IGNORECASE)


def area_number(text: str) -> float | None:
    """Maydon: «м2» bilan yozilgan son(lar) — bir nechta bino bo'lsa yig'indisi («12-уй 493 м2 14-уй 590 м2» → 1083);
    birligi yozilmagan bo'lsa — uy raqamidan («18a-уй») boshqa birinchi son. Kasr ko'rinishi («157/1 m²») va nuqta /
    verguldan keyin roppa-rosa 3 raqam («1.252 m²» — 1252 mi, 1,252 mi) — noaniq, olinmaydi (`None`)."""
    if _FRACTION.search(text) or _THOUSANDS.search(text):
        return None
    found = [float(x.replace(",", ".")) for x in _AREA.findall(text.replace(" ", " "))]
    if found:
        return sum(found)
    return _number(_HOUSE.sub(" ", text))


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


def building_area(q: Questionnaire) -> float | None:
    """Binoning umumiy maydoni (m²): «Бино» bo'limidan, bo'lmasa «Кадастр»dan; gektar m² ga aylantiriladi.
    «Бино»dagi qiymat noaniq yoki 1 m² dan kichik bo'lsa («0.1086 m²» — birlik xatosi) — «Кадастр»dagisi olinadi."""
    area: float | None = None
    for section in ("Бино", "Кадастр"):
        area_text = q.value("Умумий майдон", section)
        if not area_text:
            continue
        area = area_number(area_text)
        if area and re.search(r"(?<![а-яё])га(?![а-яё])|гектар", area_text, re.IGNORECASE):
            area *= 10_000  # hujjatdagi gektar — m² ga
        if area is None or 0 < area < 1:
            area = None
            continue
        return area
    return area


def no_answer(text: str) -> bool:
    """Javob yo'qligini bildiruvchi matn («Мавжуд эмас», «Йўқ», «-») — qiymat emas."""
    return label_key(text) in {"", "mavjudemas", "mavjudzmas", "yoq", "yuq"}


def profile_values(q: Questionnaire, who: Identity) -> dict[str, Any]:
    """Profil yo'li → qiymat (faqat aniqlanganlari). Hudud va tuman nomi bazadagi tashkilotdan qo'yiladi (buyruqda)."""
    values: dict[str, Any] = {}
    if name := full_name(q, who):
        values["profile.fullName"] = name
    if (street := q.value("Манзил", "Кадастр")) and not no_answer(street):
        values["profile.address.street"] = re.sub(r"(\d)-\s+(?=\w)", r"\1-", latin(street)).rstrip(" .,")
    if (year := founded_year(q.value("Ташкил этилган йили"))) is not None:
        values["profile.foundedYear"] = year
    area = building_area(q)
    if area and round(area) > 0:
        values["profile.building.areaM2"] = round(area)
    seats = _count(q.value("Хона қуввати (ўрин сони)"))
    if seats is None:
        seats = _count(q.value("Бино қуввати (ўрин сони)"))
    if seats:
        values["profile.building.seats"] = seats
    if (has_wifi := wifi(q.value("Интернет тури"))) is not None:
        values["profile.building.wifi"] = has_wifi
    return values


_SECONDARY = re.compile(r"(?<![\d])[2-9]\s*[-_ ]?\s*(бино|bino)|иккинчи|учинчи|ikkinchi|uchinchi|filial|филиал", re.IGNORECASE)


def secondary_building(path: Path) -> bool:
    """Fayl tashkilotning qo'shimcha binosi haqidami («… 2 бино …», «иккинчи биноси», «Filial»)."""
    return bool(_SECONDARY.search(path.stem.replace("_", " ")))


def district_label(place_name: str, kind: str) -> str:
    """Profildagi «tuman» qatori: «X tumani» / «X shahri»."""
    return f"{place_name} {'shahri' if kind == 'city' else 'tumani'}"


def image_extension(data: bytes) -> str | None:
    """Rasm turi faqat mazmun sarlavhasidan: JPEG yoki PNG; boshqasi — None."""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    return None


# ───────────── «Bino» shakli va savolnoma jadvali (docs/org-building-spec.md 1.2, 3) ─────────────

#: savolnomadagi namuna / bo'sh matnlar — jadvalga olinmaydi
_PLACEHOLDERS = {"", "matn", "m", "m2", "m²", "ta", "malumot"}
_YEAR = re.compile(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)")


def single_year(text: str, today: date | None = None) -> int | None:
    """Matnda bitta yil bo'lsa — o'sha; yil yo'q yoki bir nechta («1961-1966», «2014-2015 йилларда») — `None`."""
    last = (today or date.today()).year
    years = {int(y) for y in _YEAR.findall(text) if 1800 <= int(y) <= last}
    return years.pop() if len(years) == 1 else None


def suitability(text: str) -> str | None:
    """«Бино ташкилот фаолиятига мос келиши» → «Bino» shaklining 5-qatori. «Мос келади», «ҳа» — Moslashgan;
    «мос келмайди», «йўқ» — Moslashmagan (bo'shliq va imlo xatosi — «Moskelmaydi», «mos kelamaydi» — farq qilmaydi);
    «қисман» — aniq javob emas."""
    key = label_key(text)
    if "qisman" in key or "kisman" in key:
        return None
    if "moskelmaydi" in key or "moskelamaydi" in key or key in {"yoq", "yuq"}:
        return "Moslashmagan"
    if key.endswith("moskeladi") or key in {"ha", "xa"}:
        return "Moslashgan"
    return None


def bino_values(q: Questionnaire, today: date | None = None) -> dict[str, dict[str, Any]]:
    """Savolnomadan «Bino» shakli qiymatlari — faqat hujjatda aniq yozilgani."""
    values: dict[str, dict[str, Any]] = {}
    if (built := single_year(q.value("Қурилган йили"), today)) is not None:
        values["3.1"] = {"son": built}
    if (repaired := single_year(q.value("Охирги таъмирланган йил"), today)) is not None:
        values["3.2"] = {"son": repaired}
    if fit := suitability(q.value("Бино ташкилот фаолиятига мос келиши")):
        values["5"] = {"moslashgan": fit}
    area = building_area(q)
    if area and round(area, 1) > 0:
        rounded = round(area, 1)
        values["7.1"] = {"maydon": int(rounded) if rounded == int(rounded) else rounded}
    return values


def questionnaire_sections(q: Questionnaire) -> list[dict[str, Any]]:
    """Savolnoma jadvali: bo'limlar va to'ldirilgan qatorlar hujjatdagi tartibda, lotinda."""
    out: list[dict[str, Any]] = []
    for title, rows in q.sections.items():
        kept = []
        for label, value in rows.items():
            text = clean(value)
            if label_key(text) in _PLACEHOLDERS:
                continue
            kept.append([latin(clean(label)), latin(text)])
        if kept:
            out.append({"title": latin(clean(title)), "rows": kept})
    return out
