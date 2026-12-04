"""Lavozimlar ma'lumotnomasining boshlang'ich ro'yxati («Модуллар.docx», KADR: «Бошқарув ходимлари» + kutubxona lavozimlari).

Idempotent: bor nom (katta-kichik harfdan qat'i nazar) qayta qo'shilmaydi. Keyin ro'yxat admin'da yoki «Lavozimlar»
sahifasida boshqariladi; AKM «Boshqa» deb yozgan nom ham shu ro'yxatga qo'shiladi.
"""

from __future__ import annotations

from django.db import migrations

MANAGEMENT = [
    "Direktor",
    "Direktor o'rinbosari",
    "Bosh hisobchi",
    "Yuriskonsult",
    "Komplaens nazorati bo'yicha mas'ul",
    "Kadrlar bo'yicha inspektor",
]
OTHERS = [
    "Bo'lim boshlig'i",
    "Sektor mudiri",
    "Bosh kutubxonachi",
    "Yetakchi kutubxonachi",
    "Kutubxonachi",
    "Bibliograf",
    "Metodist",
    "Axborot-resurs mutaxassisi",
    "Dasturchi",
    "Hisobchi",
    "Xo'jalik mudiri",
    "Haydovchi",
    "Qorovul",
    "Farrosh",
]


def seed(apps, schema_editor):
    Position = apps.get_model("staff", "Position")
    taken = {name.lower() for name in Position.objects.values_list("name", flat=True)}
    for order, name in enumerate(MANAGEMENT, start=1):
        if name.lower() not in taken:
            Position.objects.create(name=name, is_management=True, position=order)
    for order, name in enumerate(OTHERS, start=1):
        if name.lower() not in taken:
            Position.objects.create(name=name, is_management=False, position=100 + order)


class Migration(migrations.Migration):
    dependencies = [("staff", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
