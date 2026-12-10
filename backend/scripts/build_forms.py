"""«Модуллар.docx» (2026-11-30) asosidagi yillik forma-shakllarni yaratadi → fixtures/forms.json.

    .venv\\Scripts\\python.exe scripts\\build_forms.py          # faylni qayta yozadi
    .venv\\Scripts\\python.exe manage.py seed_forms             # bazaga kiritadi (idempotent)

Har bir forma — oddiy shakl (`kind: "form"`): qatorlar = savollar, ustunlar = javob maydonlari. Savolga tegishli bo'lmagan
ustunlar `disabledCells` bilan yopiladi — to'ldirish ekrani (frontend ReportForm) faqat ochiq maydonlarni ko'rsatadi.
Dvigatel (tekshiruv, ball, yig'ish, eksport) matrix shakl bilan bir xil ishlaydi.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

OUT = Path(__file__).resolve().parent.parent / "fixtures" / "forms.json"

HA_YOQ = ["Ha", "Yo'q"]


def col(key: str, label: str, vt: str = "int", **kw: Any) -> dict[str, Any]:
    node: dict[str, Any] = {"key": key, "label": label, "valueType": vt}
    node.update(kw)
    return node


def choice(key: str, label: str, options: list[str]) -> dict[str, Any]:
    return col(key, label, "enum", options=options)


def row(code: str, label: str, cols: list[str] | None = None, children: list[dict] | None = None, **kw: Any) -> dict[str, Any]:
    node: dict[str, Any] = {"code": code, "label": label, "_cols": cols or []}
    if children:
        node["children"] = children
        node.setdefault("childrenRelation", kw.pop("relation", "none"))
        if node["childrenRelation"] == "sum":
            node["aggregateMode"] = kw.pop("aggregate", "validate")
    node.update(kw)
    return node


def leaf_paths(columns: list[dict]) -> list[str]:
    out: list[str] = []
    for c in columns:
        if c.get("children"):
            out.extend(f"{c['key']}.{p}" for p in leaf_paths(c["children"]))
        else:
            out.append(c["key"])
    return out


def finish(rows: list[dict], columns: list[dict]) -> tuple[list[dict], list[str]]:
    """`_cols` → disabledCells; qolgan kalitlar tozalanadi."""
    paths = leaf_paths(columns)
    disabled: list[str] = []

    def walk(nodes: list[dict]) -> list[dict]:
        out = []
        for n in nodes:
            used = set(n.pop("_cols"))
            unknown = used - set(paths)
            assert not unknown, (n["code"], unknown)
            auto = n.get("aggregateMode") == "auto"
            if not auto:
                disabled.extend(f"{n['code']}/{p}" for p in paths if p not in used)
            if n.get("children"):
                n["children"] = walk(n["children"])
            out.append(n)
        return out

    return walk(rows), disabled


def form(code: str, title: str, columns: list[dict], rows: list[dict], rules: list[dict] | None = None, note: str = "") -> dict:
    rows, disabled = finish(rows, columns)
    return {
        "code": code,
        "title": title,
        "kind": "form",
        "periodicity": "year",
        "unit": "",
        "note": note,
        "columns": columns,
        "rows": rows,
        "rules": [{**r, "enabled": True} for r in (rules or [])],
        "disabledCells": disabled,
    }


# ───────────── 1. BINO ─────────────
HOLAT = {
    "isitish": (
        "Isitish",
        [
            "Markaziy yoki avtonom isitish tizimi bor, qishda barcha xonalarda harorat +18…+20°C",
            "Isitish tizimi bor, lekin ayrim xonalarda harorat yetarli emas yoki vaqti-vaqti bilan uzilishlar bo'ladi",
            "Isitish tizimi yo'q, faqat mahalliy isitgichlar (elektr pech va h.k.), harorat +17°C dan past",
            "Isitish umuman yo'q",
        ],
    ),
    "elektr": (
        "Elektr ta'minoti",
        [
            "Elektr doimiy, uzilishlarsiz; zaxira manbai (generator, uzluksiz ta'minot qurilmasi) bor",
            "Elektr doimiy, zaxira manbai yo'q",
            "Vaqti-vaqti bilan uzilishlar bo'ladi",
            "Tez-tez uzilishlar bo'ladi yoki ichki elektr tarmog'i eskirgan va nosoz",
            "Elektr ta'minoti yo'q",
        ],
    ),
    "suv": (
        "Suv, kanalizatsiya, sanitariya",
        [
            "Bino ichida vodoprovod va kanalizatsiya ishlaydi, xodimlar va kitobxonlar uchun sanitariya xonalari bor",
            "Suv va kanalizatsiya bor, lekin nosozliklar bor yoki sanitariya xonasi faqat xodimlar uchun",
            "Binoda suv yo'q yoki sanitariya xonasi bino tashqarisida",
            "Suv va sanitariya sharoiti umuman yo'q",
        ],
    ),
    "havo": (
        "Ventilyatsiya, namlik, yoritish",
        [
            "Xonalar shamollatiladi, fond xonalarida namlik va mog'or yo'q, tabiiy va sun'iy yoritish yetarli",
            "Ayrim xonalarda shamollatish yoki yoritish yetarli emas",
            "Fond xonalarida namlik, mog'or bor yoki yoritish yetarli emas",
            "Namlik yoki boshqa sharoit tufayli fondga zarar yetmoqda",
        ],
    ),
    "yongin": (
        "Yong'in xavfsizligi",
        [
            "Har 50 m² ga 1 ta va har xonada kamida 1 ta o't o'chirgich (muddati o'tmagan), ishlaydigan yong'in signalizatsiyasi, "
            "evakuatsiya rejasi va ko'rsatkichlari bor, chiqish yo'llari ochiq",
            "Bitta element yetishmaydi (masalan, evakuatsiya rejasi yoki ko'rsatkichlari yo'q)",
            "Yong'in signalizatsiyasi yo'q yoki o't o'chirgichlar yetarli emas / muddati o'tgan",
            "Yong'in xavfsizligi vositalari yo'q",
        ],
    ),
    "texnik": (
        "Texnik holati",
        [
            "Tom, devorlar, pol, eshik va derazalar butun, yoriq va namlik yo'q; ta'mir talab etilmaydi",
            "Joriy (kosmetik) ta'mir talab etiladi: bo'yoq, suvoq, ayrim eshik-derazalarni almashtirish",
            "Bir nechta elementlarda joriy ta'mir kerak",
            "Mukammal ta'mir talab etiladi: tomdan suv o'tadi, devorlarda yoriqlar, kommunikatsiyalarni almashtirish kerak",
            "Binoning bir qismidan foydalanib bo'lmaydi",
            "Bino avariya holatida, undan foydalanish odamlar uchun xavfli (tasdiqlovchi xulosa bor)",
        ],
    ),
    "nogiron": (
        "Nogironligi bo'lganlar uchun sharoit",
        [
            "Me'yoriy qiyalikdagi pandus, tutqichlar, keng kirish eshigi, zarur bo'lsa lift yoki ko'targich, maxsus o'qish o'rni bor",
            "Pandus bor, lekin boshqa moslamalar (tutqich, maxsus o'rin) yo'q",
            "Pandus bor, lekin me'yorga mos emas (qiyaligi katta, tutqichsiz)",
            "Hech qanday sharoit yo'q",
        ],
    ),
    "moslik": (
        "Kutubxona faoliyatiga moslashganligi",
        [
            "Bino kutubxona uchun qurilgan yoki to'liq moslashtirilgan: alohida o'quv zali, abonement, fond saqlash xonasi, "
            "bolalar bo'limi (2-qavatdan yuqori emas), vestibyul va garderob bor",
            "Asosiy xonalar bor, lekin ayrimlari (bolalar bo'limi, garderob va h.k.) yo'q yoki birlashtirilgan",
            "Kutubxona bir-ikki xonada joylashgan, vazifalar aralash",
            "Bino kutubxona faoliyatiga mos emas",
        ],
    ),
}
bino_cols = [
    col("son", "Qiymat"),
    col("maydon", "Maydoni, m²", "decimal", unit="m²", decimals=1, measure="stock"),
    col("rasm", "Rasmlar", "file"),
    choice("yangi", "Yangi bino rejalashtirilganmi", HA_YOQ),
    col("qaror", "Qaror (matn)", "longtext"),
    choice("moslashgan", "Faoliyatga moslashganligi", ["Moslashgan", "Moslashmagan"]),
    choice("balans", "Balansda saqlovchi", ["O'z balansida", "Vaqtinchalik binoda"]),
    *[choice(k, label, opts) for k, (label, opts) in HOLAT.items()],
]
XONALAR = [
    ("7.2", "O'quv zali"),
    ("7.3", "Fond saqlash"),
    ("7.4", "Abonement"),
    ("7.5", "Xodimlar ish xonalari"),
    ("7.6", "Tadbirlar xonasi"),
]
bino_rows = [
    row("1", "Aholi soni (xizmat ko'rsatiladigan hudud)", ["son"]),
    row("2", "Binolar soni", ["son"]),
    row(
        "3",
        "Bino qurilishi",
        children=[
            row("3.1", "Bino qurilgan yil", ["son"], note="To'rt xonali yil, masalan 1987"),
            row(
                "3.2",
                "Oxirgi ta'mirlangan yil",
                ["son"],
                note="Me'yoriy hujjat bo'yicha keyingi ta'mir muddati shu yildan hisoblanadi (admin / tahlil)",
            ),
        ],
    ),
    row(
        "4",
        "Yangi bino",
        children=[
            row("4.1", "Yangi bino rejalashtirilganmi", ["yangi"]),
            row("4.2", "Rejalashtirilgan bo'lsa — qaror (raqami, sanasi, mazmuni)", ["qaror"]),
        ],
    ),
    row("5", "Axborot-kutubxona faoliyatini ko'rsatishga moslashganligi", ["moslashgan"]),
    row("6", "Balansda saqlovchi", ["balans"]),
    row(
        "7",
        "Maydonlar",
        children=[
            row("7.1", "Binoning umumiy maydoni", ["maydon"]),
            *[row(code, f"{label} maydoni", ["maydon", "rasm"], note="2 ta rasm biriktiring") for code, label in XONALAR],
        ],
    ),
    row("8", "Bino suratlari (4 tomondan)", ["rasm"], note="Binoning 4 tomonidan 4 ta rasm biriktiring"),
    row("9", "O'quv zalidagi o'rinlar soni", ["son"]),
    row(
        "10",
        "Bino holati",
        children=[row(f"10.{i}", label, [key]) for i, (key, (label, _)) in enumerate(HOLAT.items(), start=1)],
    ),
]
bino_rules = [
    {
        "id": "BINO-R01",
        "type": "row_compare",
        "left": "7.1",
        "op": ">=",
        "right": "7.2",
        "columns": ["maydon"],
        "severity": "warning",
        "penalty": 1,
        "message": "O'quv zali maydoni binoning umumiy maydonidan katta bo'lishi mumkin emas",
    },
]

# ───────────── 2. MODDIY-TEXNIKA BAZA ─────────────
mtb_cols = [
    col("jami", "Jami", measure="stock"),
    col("soz", "Soz", measure="stock"),
    col("nosoz", "Nosoz", measure="stock"),
    choice(
        "internet",
        "Internet",
        [
            "Barcha kompyuterlar internetga ulangan, kitobxonlar uchun Wi-Fi bor, tezlik yetarli",
            "Internet bor, lekin barcha kompyuterlarda emas yoki kitobxonlar uchun Wi-Fi yo'q",
            "Internet sekin yoki tez-tez uziladi",
            "Internet yo'q",
        ],
    ),
    choice(
        "texnika",
        "Texnik vositalar holati",
        [
            "Barcha texnik vositalar bor va soz",
            "Ulardan 1–2 tasi yo'q yoki nosoz",
            "Faqat 1–2 ta vosita bor",
            "Texnik vositalar yo'q",
        ],
    ),
    choice(
        "mebel",
        "Mebel va uskunalar holati",
        [
            "Stollar va stullar yetarli va zamonaviy; texnika 5 yildan eski emas",
            "Mebel va uskunalar qisman eskirgan yoki biroz yetishmaydi",
            "Mebel va uskunalar asosan eskirgan yoki yetarli emas",
            "Mebel va uskunalar yaroqsiz",
        ],
    ),
]
JSN = ["jami", "soz", "nosoz"]
mtb_rows = [
    row("1", "Kompyuterlar", JSN),
    row("2", "Internet", ["internet"]),
    row(
        "3",
        "Texnik vositalar",
        children=[
            row("3.1", "Printer", JSN),
            row("3.2", "Skaner", JSN),
            row("3.3", "Nusxa ko'chirish qurilmasi", JSN),
            row("3.4", "Proyektor (ekran)", JSN),
            row("3.5", "Audio-video uskuna", JSN),
            row("3.6", "Telefon", JSN),
            row("3.7", "Texnik vositalar holati", ["texnika"]),
        ],
    ),
    row(
        "4",
        "Mebel va uskunalar",
        children=[
            row("4.1", "Javonlar (stellaj)", ["jami"]),
            row("4.2", "Stellaj (6 polkali, standart)", ["jami"], note="Koeffitsiyentga ta'sir qiladi"),
            row("4.3", "Stellaj (shiftgacha)", ["jami"], note="Koeffitsiyentga ta'sir qiladi"),
            row("4.4", "Mebel va uskunalar holati", ["mebel"]),
        ],
    ),
]
JSN_ROWS = ["1", "3.1", "3.2", "3.3", "3.4", "3.5", "3.6"]
mtb_rules = [
    {
        "id": "MTB-R01",
        "type": "col_sum",
        "target": "jami",
        "of": ["soz", "nosoz"],
        "rows": JSN_ROWS,
        "severity": "error",
        "penalty": 2,
        "message": "Soz va nosoz qurilmalar yig'indisi jamiga teng emas",
    },
]

# ───────────── 3. FOND ─────────────
fond_cols = [
    col("nomda", "Nomda", measure="stock"),
    col("nusxada", "Nusxada", measure="stock"),
    col("komplekt", "Komplekt", measure="stock"),
    col("soni", "Soni"),
    col("mablag", "Mablag', mln so'm", "decimal", decimals=2),
]
NN = ["nomda", "nusxada"]
fond_rows = [
    row(
        "1",
        "Umumiy fond",
        NN,
        children=[
            row("1.1", "Bolalar adabiyoti", NN),
            row("1.2", "Nodir nashrlar", ["nomda"]),
            row("1.3", "Brayl yozuvidagi resurslar", NN),
            row(
                "1.4",
                "Ilmiy fond",
                children=[
                    row("1.4.1", "Dissertatsiya", ["soni"]),
                    row("1.4.2", "Avtoreferat", ["soni"]),
                    row("1.4.3", "Ilmiy baza", ["soni"]),
                ],
            ),
            row("1.5", "Audio resurslar", ["soni"]),
            row("1.6", "Video resurslar", ["soni"]),
            row("1.7", "Jurnal", NN),
            row("1.8", "Gazeta", ["nomda", "komplekt"]),
            row("1.9", "CD/DVD", ["soni"]),
        ],
        relation="subset",
    ),
    row(
        "2",
        "Fondga kelib tushgan",
        children=[
            row("2.1", "Beg'araz kelib tushgan", ["soni"]),
            row(
                "2.2", "Sotib olingan", ["soni"], note="Mablag' bilan solishtirilib 1 mln so'mga o'rtacha nechta kitob olingani hisoblanadi"
            ),
            # loyiha egasi (2026-12-09): «Sotib olingan»dan keyin — majburiy nusxa (faqat soni, fayl emas)
            row("2.3", "Majburiy nusxa", ["soni"], note="Nashriyotlardan majburiy nusxa sifatida kelib tushgan nashrlar soni"),
        ],
    ),
    row(
        "3",
        "Ajratilgan mablag'",
        children=[row("3.1", "Kitob uchun", ["mablag"]), row("3.2", "Gazeta uchun", ["mablag"]), row("3.3", "Jurnal uchun", ["mablag"])],
    ),
    row("4", "Obuna", children=[row("4.1", "Jurnal", ["soni"]), row("4.2", "Gazeta", ["soni"])]),
    row("5", "Hisobdan chiqarilgan", NN),
    row(
        "6",
        "Tillar bo'yicha",
        children=[
            row("6.1", "O'zbek tili", children=[row("6.1.1", "Lotin alifbosida", NN), row("6.1.2", "Kirill alifbosida", NN)]),
            row(
                "6.2",
                "Xorijiy tillar",
                children=[
                    row("6.2.1", "Rus tili", NN),
                    row("6.2.2", "Ingliz tili", NN),
                    row("6.2.3", "Boshqa tillar", NN, allowDynamicRows=True, note="«+ qator» bilan tilni qo'shing va sonini kiriting"),
                ],
            ),
        ],
    ),
]

# ───────────── 4. KADR ─────────────
kadr_cols = [
    col("soni", "Soni", measure="stock"),
    col("dan", "Davr boshi", "date"),
    col("gacha", "Davr oxiri", "date"),
    col("staj", "Yil", "decimal", decimals=1),
    choice("bor", "Ha / Yo'q", HA_YOQ),
]
S = ["soni"]
kadr_rows = [
    row("1", "Tasdiqlangan shtat birligi", S),
    row("2", "Amaldagi xodimlar soni", S),
    row("3", "Vakant o'rinlar", S),
    row("4", "Jinsi", children=[row("4.1", "Erkak", S), row("4.2", "Ayol", S)], relation="sum", aggregate="auto", mustEqualRow="2"),
    row(
        "5",
        "Ma'lumoti",
        children=[
            row("5.1", "Oliy ma'lumotli (mutaxassis)", S),
            row("5.2", "Oliy ma'lumotli (nomutaxassis)", S),
            row("5.3", "O'rta maxsus (mutaxassis)", S),
            row("5.4", "O'rta maxsus (nomutaxassis)", S),
        ],
    ),
    row(
        "6",
        "Yoshi",
        children=[
            row("6.1", "18–30 yosh", S),
            row("6.2", "31–50 yosh", S),
            row("6.3", "51–59 yosh", S),
            row("6.4", "60 yosh va undan katta", S),
        ],
    ),
    row(
        "7",
        "Malaka oshirish",
        children=[
            row("7.1", "Malaka oshirish kursini tugatgan", S),
            row("7.2", "3 yildan ortiq vaqt davomida tugatmagan", S),
            row("7.3", "Seminarlarda qatnashgan", S),
            row("7.4", "Vebinarlarda qatnashgan", S),
            row("7.5", "Sertifikat olgan", S),
        ],
    ),
    row(
        "8",
        "Ish tajribasi",
        children=[
            row("8.1", "1 yilgacha", S),
            row("8.2", "1–5 yil", S),
            row("8.3", "5–10 yil", S),
            row("8.4", "10 yildan ortiq", S),
        ],
    ),
    row(
        "9",
        "Kadrlar harakati (qo'nimsizlik)",
        children=[
            row("9.1", "Ishga qabul qilingan xodimlar", ["soni", "dan", "gacha"]),
            row("9.2", "Ishdan bo'shatilgan xodimlar", ["soni", "dan", "gacha"]),
            row("9.3", "Lavozimdan ozod etilganlar", S),
            row("9.4", "O'rtacha ish staji", ["staj"]),
        ],
    ),
    row(
        "10",
        "Raqamli ko'nikmalar",
        children=[
            row("10.1", "Avtomatlashtirilgan kutubxona tizimlarida ishlash", ["bor"]),
            row("10.2", "Excel'da ishlash", ["bor"]),
            row("10.3", "Elektron resurslar bilan ishlash", ["bor"]),
            row("10.4", "Ijtimoiy media ko'nikmalari", ["bor"]),
        ],
    ),
    row(
        "11",
        "Boshqaruv xodimlari",
        children=[
            row("11.1", "Direktor", S),
            row("11.2", "Direktor o'rinbosari", S),
            row("11.3", "Bosh hisobchi", S),
            row("11.4", "Yuriskonsult", S),
            row("11.5", "Komplaens", S),
            row("11.6", "Kadrlar bo'yicha inspektor", S),
        ],
    ),
]

# ───────────── 5. FOYDALANUVCHI ─────────────
foyd_cols = [
    col("soni", "Soni", measure="flow"),
    col("yangi", "Yangi a'zo bo'lganlar", measure="flow"),
    col("jami", "Umumiy soni", measure="stock"),
    col("ayol", "Ayol"),
    col("erkak", "Erkak"),
]
AE = ["ayol", "erkak"]
foyd_rows = [
    row(
        "1",
        "Yosh toifasi bo'yicha",
        children=[
            row("1.1", "6–15 yosh", S),
            row("1.2", "16–30 yosh", S),
            row("1.3", "31–50 yosh", S),
            row("1.4", "51–59 yosh", S),
            row("1.5", "60 yosh va undan yuqori", S),
        ],
    ),
    row(
        "2",
        "Toifasi bo'yicha",
        children=[
            row("2.1", "Litsey, texnikum", S),
            row("2.2", "Bakalavr", S),
            row("2.3", "Magistr", S),
            row("2.4", "Tadqiqotchi", S),
            row("2.5", "Dotsent", S),
            row("2.6", "Professor", S),
            row("2.7", "Akademik", S),
            row("2.8", "Oliy ma'lumotli davlat xizmatchilari", S),
        ],
    ),
    row("3", "Jinsi bo'yicha", children=[row("3.1", "Erkak", S), row("3.2", "Ayol", S)]),
    row(
        "4",
        "A'zolik",
        children=[
            row("4.1", "An'anaviy usulda a'zo bo'lganlar", ["yangi", "jami"]),
            row("4.2", "Onlayn tarzda a'zo bo'lganlar", ["yangi", "jami"]),
        ],
    ),
    row(
        "5",
        "Ko'chma kutubxona: ro'yxatdan o'tgan foydalanuvchilar",
        children=[
            row("5.1", "Ayol", S),
            row("5.2", "Erkak", S),
            row("5.3", "Bolalar", S),
            row("5.4", "50 yoshdan kattalar", S),
        ],
    ),
    row(
        "6",
        "Yangi foydalanuvchilar",
        children=[
            row("6.1", "Bolalar", S),
            row("6.2", "Yoshlar", AE),
            row("6.3", "Kattalar", AE),
            row("6.4", "Nafaqaxo'rlar", AE),
        ],
    ),
    row(
        "7",
        "Qayta ro'yxatdan o'tganlar (kartasini yo'qotganlar ham)",
        children=[
            row("7.1", "An'anaviy usulda a'zo bo'lganlar", S),
            row("7.2", "Onlayn tarzda a'zo bo'lganlar", S),
            row("7.3", "Ko'chma kutubxona", S),
        ],
    ),
]

# ───────────── 6. XIZMAT KO'RSATISH ─────────────
xizmat_cols = [
    col("anana", "An'anaviy / statsionar", measure="flow"),
    col("kochma", "Ko'chma kutubxona orqali", measure="flow"),
    col("masofa", "Masofadan", measure="flow"),
]
ALL3 = ["anana", "kochma", "masofa"]
xizmat_rows = [
    row("1", "Foydalanuvchilar tashrifi", ALL3),
    row(
        "2",
        "Foydalanuvchilarga berilgan resurslar",
        children=[
            row("2.1", "Kitoblar", ALL3),
            row("2.2", "Jurnallar", ALL3),
            row("2.3", "Gazetalar", ALL3),
            row("2.4", "Boshqa resurslar", ALL3),
        ],
        relation="sum",
        aggregate="auto",
    ),
]

# ───────────── 7. KO'CHMA KUTUBXONA ─────────────
kochma_cols = [
    col("soni", "Soni"),
    col("mavjud", "Mavjud"),
    col("mavjud_emas", "Mavjud emas"),
    col("jami", "Jami", computed="mavjud + mavjud_emas"),
    col("oy", "Oyda"),
    col("chorak", "Chorakda"),
    col("yil", "Yilda"),
    col("ayol", "Ayol"),
    col("erkak", "Erkak"),
    col("bolalar", "Bolalar"),
    col("katta50", "50 yoshdan kattalar"),
    col("yoshlar", "Yoshlar"),
    col("kattalar", "Kattalar"),
    col("nafaqa", "Nafaqaxo'rlar"),
    col("nomda", "Nomda"),
    col("nusxada", "Nusxada"),
]
MMJ = ["mavjud", "mavjud_emas", "jami"]
OCY = ["oy", "chorak", "yil"]
DEMO = ["ayol", "erkak", "bolalar", "katta50"]
kochma_rows = [
    row("1", "Ko'chma kutubxonalar soni", S),
    row("2", "Kitob bibliobuslari", MMJ),
    row("3", "Ko'chma qabul qilish punktlari", MMJ),
    row("4", "Xizmat ko'rsatiladigan aholi punktlari soni", S),
    row(
        "5",
        "Yo'nalishlar",
        children=[
            row("5.1", "Marshrutlar (lokatsiya) soni", OCY, note="Marshrutlarni xaritada ko'rsatish — keyingi bosqichda"),
            row("5.2", "Yo'nalishlar (safarlar) soni", OCY),
            row("5.3", "Tashrif buyurilgan aholi punktlari soni", S),
            row("5.4", "Yangi aholi punktlari soni", S),
        ],
    ),
    row(
        "6",
        "Aholi qamrovi",
        children=[
            row("6.1", "Xizmat ko'rsatilgan aholi soni", DEMO),
            row("6.2", "Ro'yxatdan o'tgan foydalanuvchilar soni", DEMO),
            row("6.3", "Yangi foydalanuvchilar", ["bolalar", "yoshlar", "kattalar", "nafaqa"]),
        ],
    ),
    row(
        "7",
        "Mobil kutubxonalar orqali kitob berilishi",
        children=[row("7.1", "Umumiy kitob berilishi", S), row("7.2", "Turi bo'yicha", ["nomda", "nusxada"])],
    ),
]

FORMS = [
    form("BINO", "Bino", bino_cols, bino_rows, bino_rules, note="Yilda bir marta. «Модуллар.docx», 1-bo'lim"),
    form("MTB", "Moddiy-texnika baza", mtb_cols, mtb_rows, mtb_rules, note="Yilda bir marta. «Модуллар.docx», 2-bo'lim"),
    form("FOND", "Fond", fond_cols, fond_rows, note="Yilda bir marta. «Модуллар.docx», 3-bo'lim"),
    form("KADR", "Kadrlar", kadr_cols, kadr_rows, note="Yilda bir marta. «Модуллар.docx», 4-bo'lim"),
    form("FOYD", "Foydalanuvchilar", foyd_cols, foyd_rows, note="Yilda bir marta. «Модуллар.docx», 5-bo'lim"),
    form("XIZMAT", "Xizmat ko'rsatish", xizmat_cols, xizmat_rows, note="Yilda bir marta. «Модуллар.docx», 6-bo'lim"),
    form("KOCHMA", "Ko'chma kutubxona", kochma_cols, kochma_rows, note="Yilda bir marta. «Модуллар.docx», 7-bo'lim"),
]

if __name__ == "__main__":
    OUT.write_text(
        json.dumps({"source": "Модуллар.docx (2026-11-30)", "forms": FORMS}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"yozildi: {OUT} — {len(FORMS)} ta forma: {', '.join(f['code'] for f in FORMS)}")
