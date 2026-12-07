"""Bo'limlar va ulardagi lavozimlar — «АКМ бўлимлари.docx» (viloyat, Qoraqalpog'iston Resp., Toshkent sh. AKM) va
«Туман АКМ бўлимлари.docx» (tuman / shahar AKM) asosida (loyiha egasi, 2026-12-07).

Idempotent: bor bo'lim (daraja + nom, katta-kichik harfsiz) va bor lavozim qayta qo'shilmaydi, bor bog'lanish takrorlanmaydi.
Keyin ro'yxat admin'da («Bo'limlar», «Bo'lim lavozimlari») boshqariladi; AKM «Boshqa» deb yozgan lavozim tanlangan
bo'limga qo'shiladi.
"""

from __future__ import annotations

from django.db import migrations

AKT = "Axborot-kutubxona texnologiyalari bo'yicha"
AKOM = "Axborot-kommunikatsiya texnologiyalari bo'yicha"
CHIEF = f"{AKT} bosh mutaxassis"
LEAD = f"{AKT} yetakchi mutaxassis"
SPEC = f"{AKT} mutaxassis"
HEAD = "Xizmat rahbari"
SECTOR = "Sektor mudiri"

MANAGEMENT = {
    "Direktor",
    "Axborot-kutubxona ishlari bo'yicha direktor o'rinbosari",
    "Axborot texnologiyalari va innovatsiyalarni joriy etish bo'yicha direktor o'rinbosari",
    "Bosh hisobchi",
    "Yuriskonsult",
    "Kadrlar bo'yicha inspektor",
}

TECHNICAL_DISTRICT = [
    "Xo'jalik mudiri",
    "Elektrik",
    "Bog'bon",
    "Chilangar (slesar-santexnik)",
    "Qorovul",
    "Xizmat xonalari farroshi",
    "Hovli supuruvchi",
    "Bino ta'miri va joriy xizmat ko'rsatish bo'yicha ishchi",
    "O't yoquvchi",
]

#: (bo'lim nomi, lavozimlar, sektorlar [(nomi, lavozimlar)])
DISTRICT = [
    ("Ma'muriy-boshqaruv xodimlari", ["Direktor", "Bosh hisobchi", "Kadrlar bo'yicha inspektor"], []),
    ("Axborot-bibliografiya xizmati", [HEAD, "Bibliograf"], []),
    ("Fondlarni to'ldirish, saqlash va ularga ishlov berish xizmati", [HEAD, SPEC], []),
    ("Abonementlar va foydalanuvchilarga xizmat ko'rsatish xizmati", [HEAD, SPEC], []),
    ("Axborot-kommunikatsiya texnologiyalari va raqamlashtirish xizmati", [HEAD, SPEC], []),
    ("Texnik va xizmat ko'rsatuvchi xodimlar", TECHNICAL_DISTRICT, []),
]

REGION = [
    (
        "Ma'muriy-boshqaruv xodimlari",
        [
            "Direktor",
            "Axborot-kutubxona ishlari bo'yicha direktor o'rinbosari",
            "Axborot texnologiyalari va innovatsiyalarni joriy etish bo'yicha direktor o'rinbosari",
            "Bosh hisobchi",
            "Yuriskonsult",
            "Kadrlar bo'yicha inspektor",
        ],
        [],
    ),
    ("Ilmiy-metodika xizmati", [HEAD, CHIEF, LEAD], []),
    ("Axborot-kutubxona fondlarini jamlash xizmati", [HEAD, CHIEF, SPEC], []),
    (
        "Kataloglashtirish va axborot-kutubxona fondlariga ishlov berish xizmati",
        [HEAD, CHIEF, LEAD, SPEC],
        [
            ("Yig'ma elektron katalog sektori", [SECTOR, LEAD]),
            ("Axborot-bibliografiya xizmati", [HEAD, "Bosh bibliograf"]),
            ("O'lkashunoslik axborotlari sektori", [SECTOR, SPEC]),
            ("Huquqiy axborotlar sektori", [SECTOR, LEAD]),
        ],
    ),
    (
        "Elektron resurslardan foydalanish va o'quv zallari xizmati",
        [HEAD, CHIEF],
        [
            ("Umumiy o'quv zallari sektori", [SECTOR, SPEC]),
            ("Elektron resurslar va ulardan foydalanish zallari sektori", [SECTOR, SPEC]),
            ("Madaniy-ma'rifiy va yoshlar bilan ishlash sektori", [SECTOR, SPEC]),
            ("Abonementlar sektori", [SECTOR, CHIEF, SPEC]),
        ],
    ),
    ("Axborot-kutubxona fondlarini saqlash xizmati", [HEAD, CHIEF, LEAD, SPEC], []),
    (
        "Axborot-kommunikatsiya texnologiyalari va raqamlashtirish xizmati",
        [HEAD, f"{AKOM} bosh mutaxassis", f"{AKOM} yetakchi mutaxassis", f"{AKOM} mutaxassis"],
        [],
    ),
    (
        "Texnik va xizmat ko'rsatuvchi xodimlar",
        [
            "Xo'jalik mudiri",
            "Ish yurituvchi kotiba",
            "Elektrik",
            "Bog'bon",
            "Chilangar (slesar-santexnik)",
            "Qorovul",
            "Garderobchi",
            "Xizmat xonalari farroshi",
            "Hovli supuruvchi",
            "Bino ta'miri va joriy xizmat ko'rsatish bo'yicha ishchi",
            "Haydovchi",
            "O't yoquvchi",
        ],
        [],
    ),
]


def seed(apps, schema_editor):
    Position = apps.get_model("staff", "Position")
    Department = apps.get_model("staff", "Department")
    DepartmentPosition = apps.get_model("staff", "DepartmentPosition")

    positions = {p.name.lower(): p for p in Position.objects.all()}

    def position(name: str):
        found = positions.get(name.lower())
        if found is None:
            management = name in MANAGEMENT
            found = Position.objects.create(name=name, is_management=management, position=10 if management else 200)
            positions[name.lower()] = found
        return found

    def department(level: str, name: str, order: int, parent=None):
        found = Department.objects.filter(level=level, name__iexact=name).first()
        if found is None:
            found = Department.objects.create(level=level, name=name, position=order, parent=parent)
        return found

    def link(dept, names: list[str]) -> None:
        for order, name in enumerate(names, start=1):
            DepartmentPosition.objects.get_or_create(department=dept, position=position(name), defaults={"order": order})

    for level, structure in (("district", DISTRICT), ("region", REGION)):
        for index, (name, names, sectors) in enumerate(structure, start=1):
            top = department(level, name, index * 10)
            link(top, names)
            for sub_index, (sub_name, sub_names) in enumerate(sectors, start=1):
                sub = department(level, sub_name, index * 10 + sub_index, parent=top)
                link(sub, sub_names)


class Migration(migrations.Migration):
    dependencies = [("staff", "0003_departments")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
