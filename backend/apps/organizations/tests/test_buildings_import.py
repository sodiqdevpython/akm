"""Tashkilot suratlari (serverda) va bino savolnomalaridan import — docs/org-import-spec.md.

Savolnoma test ichida yasaladi (haqiqiy shablon tuzilmasi: sarlavha, 4 ustunli jadval, bo'lim qatorlari, ichki rasm).
"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.organizations import building_docs as docs
from apps.organizations.models import Organization, OrganizationPhoto

from .utils import ORG_TYPE, Tree, card, client_as, patch_org

pytestmark = pytest.mark.django_db

JPEG = b"\xff\xd8\xff\xe0" + b"\x00\x10JFIF" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture(autouse=True)
def media_root(settings: Any, tmp_path: Path) -> Path:
    settings.MEDIA_ROOT = str(tmp_path / "media")
    return tmp_path / "media"


@pytest.fixture
def coded(tree: Tree) -> Tree:
    """Seed fayldagi kabi kodlar: viloyat `r-nm`, tumanlar `d-nm-01`, `d-nm-02`."""
    for org, code in ((tree.namangan, "r-nm"), (tree.kosonsoy, "d-nm-01"), (tree.chust, "d-nm-02")):
        Organization.objects.filter(pk=org.pk).update(code=code)
        org.refresh_from_db()
    return tree


# ───────────── savolnoma yasash ─────────────

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
R_NS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
A_NS = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'


def _p(text: str) -> str:
    return f"<w:p><w:r><w:t xml:space='preserve'>{text}</w:t></w:r></w:p>"


def _cell(text: str = "", image: str | None = None) -> str:
    drawing = (
        f'<w:p><w:r><w:drawing><a:graphic><a:graphicData><a:blip r:embed="{image}"/></a:graphicData></a:graphic></w:drawing></w:r></w:p>'
        if image
        else ""
    )
    return f"<w:tc>{_p(text)}{drawing}</w:tc>"


def make_docx(path: Path, title: str, sections: dict[str, list[tuple[str, str]]], images: dict[str, list[bytes]] | None = None) -> Path:
    """sections: bo'lim → [(qator, qiymat)]; images: qator → rasmlar (shu qatorning qiymat katagida)."""
    images = images or {}
    rels, media, rows = (
        [],
        {},
        ["<w:tr>" + "".join(_cell(x) for x in ("Т/р", "Кўрсаткичлар/(Савол)", "Ўлчов бирлиги", "Маълумот")) + "</w:tr>"],
    )
    for section, items in sections.items():
        rows.append(f"<w:tr>{_cell(section)}</w:tr>")
        for label, value in items:
            cells = [_cell(), _cell(label), _cell("Матн")]
            pictures = images.get(label, [])
            ids = []
            for data in pictures:
                rid = f"rId{len(rels) + 10}"
                ext = "png" if data.startswith(PNG[:8]) else "jpeg"
                name = f"image{len(rels) + 1}.{ext}"
                rels.append(f'<Relationship Id="{rid}" Target="media/{name}" Type="image"/>')
                media[f"word/media/{name}"] = data
                ids.append(rid)
            value_cell = f"<w:tc>{_p(value)}" + "".join(_cell(image=rid)[6:-7] for rid in ids) + "</w:tc>"
            rows.append("<w:tr>" + "".join(cells) + value_cell + "</w:tr>")
    body = _p("Бино ва иншоотлар ҳолатини ўрганиш бўйича ЖАДВАЛ") + _p(title) + "<w:tbl>" + "".join(rows) + "</w:tbl>"
    document = f"<w:document {W_NS} {R_NS} {A_NS}><w:body>{body}</w:body></w:document>"
    rels_xml = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", document)
        z.writestr("word/_rels/document.xml.rels", rels_xml)
        for name, data in media.items():
            z.writestr(name, data)
    return path


def kosonsoy_docx(folder: Path, name: str = "Косонсой_ТАКМ_саволнома.docx") -> Path:
    return make_docx(
        folder / name,
        "(Косонсой туман ахборот-кутубхона маркази ўз биносига эга эмас)",
        {
            "Кадастр маълумотлари": [
                ("Тўлиқ номланиши", "Вилоят ўлкашунослик музейи"),  # бошқа ташкилот биноси — сарлавҳадаги ном олинади
                ("Манзил", "“Ёшлик” МФЙ,  Мустақиллик кўчаси, 1- уй."),
                ("Умумий майдон", "300"),
            ],
            "Бино паспорти": [("Ташкил этилган йили", "11.10.2019-й")],
            "Бино маълумотлари": [
                ("Умумий майдон", "443,6 м²"),
                ("Бино қуввати (ўрин сони)", "1800"),
                ("Интернет тури", "кабель(оптик) (wifi/4г)"),
                ("Масъул шахс", "Каримов Жўрабек"),
                (docs.BUILDING_PHOTO_ROW, ""),
            ],
            "Хона маълумотлари": [("Хона қуввати (ўрин сони)", "40"), ("Хона расми", "")],
        },
        images={docs.BUILDING_PHOTO_ROW: [JPEG + b"bino"], "Хона расми": [PNG + b"xona", b"GIF89a-not-allowed"]},
    )


def extract(folder: Path, out: Path, region: str = "nm") -> str:
    stdout = io.StringIO()
    call_command("extract_buildings", str(folder), "--region", region, "--out", str(out), stdout=stdout)
    return stdout.getvalue()


def run_import(out: Path, *args: str) -> str:
    stdout = io.StringIO()
    call_command("import_buildings", str(out), *args, stdout=stdout)
    return stdout.getvalue()


def manifest(out: Path) -> dict[str, Any]:
    return json.loads((out / "manifest.json").read_text(encoding="utf-8"))


# ───────────── kirill → lotin, moslash ─────────────


@pytest.mark.parametrize(
    ("cyrillic", "expected"),
    [
        ("Бобур номидаги Андижон вилояти ахборот-кутубхона маркази", "Bobur nomidagi Andijon viloyati axborot-kutubxona markazi"),
        ("“Ёрбоши” МФЙ, Ўзбекистон кўчаси, 49-уй", "\"Yorboshi\" MFY, O'zbekiston ko'chasi, 49-uy"),
        ("Шаҳрихон тумани", "Shahrixon tumani"),
        ("Ғалаба, маъмурий, Цех, ШАҲАР", "G'alaba, ma'muriy, Sex, SHAHAR"),
        ("Already Latin 2019", "Already Latin 2019"),
    ],
)
def test_lotinga_ogirish(cyrillic: str, expected: str) -> None:
    assert docs.latin(cyrillic) == expected


def test_nom_kaliti_imlo_farqlariga_chidamli() -> None:
    assert docs.skeleton("Qo'rg'ontepa") == docs.skeleton("Кургон тепа") == docs.skeleton("Қўрғонтепа")
    assert docs.skeleton("Xo'jaobod") == docs.skeleton("Хужаобод")
    assert docs.skeleton("Jalaquduq") == docs.skeleton("Жалакудук")
    assert docs.skeleton("Asaka") != docs.skeleton("Andijon")


def test_yil_va_wifi_qoidalari() -> None:
    today = date(2026, 12, 11)
    assert docs.founded_year("Андижон шаҳар ижроқўмининг 1966-й.30 ноябрдаги № 523/25 қарори", today) == 1966
    assert docs.founded_year("11.10.2019-й", today) == 2019
    assert docs.founded_year("йил", today) is None
    assert docs.founded_year("2031", today) is None
    assert docs.wifi("кабель(оптик) (wifi/4г)") is True
    assert docs.wifi("Мавжуд эмас") is False
    assert docs.wifi("Кабель (оптик/мис)") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("443,6 м²", 443.6),
        ("18a-уй 1210 м2 (2 та бино)", 1210),  # uy raqami maydon emas
        ("12-уй 493 м2 14-уй 590 м2", 1083),  # ikki bino — yig'indi
        ("945,20 квм", 945.2),
        ("5757", 5757),
        ("", None),
    ],
)
def test_maydon_qoidasi(text: str, expected: float | None) -> None:
    assert docs.area_number(text) == pytest.approx(expected) if expected is not None else docs.area_number(text) is None


def test_izoh_qoshimchasi_nomga_kirmaydi(coded: Tree, tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "Чуст.docx",
        "Изоҳ: Чуст туман ахборот-кутубхона маркази мактабнинг 3 та хонасида туради",
        {"Кадастр маълумотлари": [("Манзил", "1-уй")]},
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["profile"]["profile.fullName"] == "Chust tuman axborot-kutubxona markazi"


# ───────────── extract_buildings ─────────────


def test_extract_bazaga_yozmaydi_va_manifest_tuzadi(coded: Tree, tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    kosonsoy_docx(src)
    before = (Organization.objects.count(), OrganizationPhoto.objects.count(), AuditLog.objects.count())
    extract(src, tmp_path / "out")
    assert (Organization.objects.count(), OrganizationPhoto.objects.count(), AuditLog.objects.count()) == before

    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "d-nm-01" and entry["create"] is None
    assert entry["profile"] == {
        "profile.fullName": "Kosonsoy tuman axborot-kutubxona markazi",  # sarlavhadan (kadastrda muzey nomi)
        "profile.address.street": '"Yoshlik" MFY, Mustaqillik ko\'chasi, 1-uy',
        "profile.foundedYear": 2019,
        "profile.building.areaM2": 444,  # bino bo'limidagi maydon, yaxlitlangan
        "profile.building.seats": 40,  # xona sig'imi (bino sig'imi emas)
        "profile.building.wifi": True,
        "profile.address.region": "Namangan viloyati",
        "profile.address.district": "Kosonsoy tumani",
    }
    assert [(p["kind"], Path(p["file"]).suffix) for p in entry["photos"]] == [("exterior", ".jpg"), ("interior", ".png")]
    assert any("JPEG/PNG emas" in note for note in entry["notes"])


def test_extract_topilmagan_shahar_akm_ni_yaratishni_rejalashtiradi(coded: Tree, tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "Косонсой_шаҳар.docx", "(Косонсой шаҳар ахборот-кутубхона маркази)", {"Кадастр маълумотлари": [("Манзил", "Обод кўча, 1-уй")]}
    )
    make_docx(src / "Тўрақўрғон.docx", "(Тўрақўрғон туман ахборот-кутубхона маркази)", {"Кадастр маълумотлари": [("Манзил", "1-уй")]})
    extract(src, tmp_path / "out")
    by_source = {e["source"]: e for e in manifest(tmp_path / "out")["organizations"]}
    city = by_source["Косонсой_шаҳар.docx"]
    assert city["org"] is None  # Kosonsoy TUMAN bor, lekin bu — shahar
    assert city["create"] == {
        "code": "d-nm-03",
        "name": "Kosonsoy shahar axborot-kutubxona markazi",
        "shortName": "Kosonsoy SHAKM",
        "type": "Shahar AKM",
    }
    assert city["profile"]["profile.address.district"] == "Kosonsoy shahri"
    assert by_source["Тўрақўрғон.docx"]["create"]["code"] == "d-nm-04"


def test_extract_viloyat_akm_fayli(coded: Tree, tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "Наманган вилоят АКМ.docx",
        "(Надирабегим номидаги Наманган вилояти ахборот-кутубхона маркази)",
        {"Кадастр маълумотлари": [("Туман", "Наманган шаҳар"), ("Манзил", "Навоий кўчаси, 1-уй")]},
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "r-nm"
    assert entry["profile"]["profile.address.district"] == "Namangan shahri"


def test_extract_qavssiz_sarlavha_va_raqamli_fayl_nomi(coded: Tree, tmp_path: Path) -> None:
    """Fayl nomi «10_Саволнома…» — joy sarlavhadan; «Наманган вилояти» — hudud, tashkilot emas."""
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "10_Саволномага_2_илова.docx",
        "Наманган вилояти Чуст туман ахборот-кутубхона маркази бино ва иншоотлар ҳолатини ўрганиш бўйича ЖАДВАЛ",
        {"Кадастр маълумотлари": [("Тўлиқ номланиши", "Туман ахборот-кутубхона маркази"), ("Манзил", "1-уй")]},
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert (entry["org"], entry["create"]) == ("d-nm-02", None)
    assert entry["profile"]["profile.fullName"] == "Chust tuman axborot-kutubxona markazi"
    assert entry["profile"]["profile.address.district"] == "Chust tumani"


def test_extract_joy_kadastrdan_turi_yozilmagan_nom_olinmaydi_gektar(coded: Tree, tmp_path: Path) -> None:
    """Sarlavha umumiy; joy — kadastrdagi «Туман» dan. «Косонсой Ахборот кутубхона маркази» (turi yo'q) to'liq nom emas.
    Maydon gektarda bo'lsa — m² ga o'giriladi (hujjatda nima bo'lsa, o'sha yoziladi)."""
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "3_Саволномага_2_илова.docx",
        "",
        {
            "Кадастр маълумотлари": [
                ("Тўлиқ номланиши", "Косонсой Ахборот кутубхона маркази"),
                ("Туман", "Косонсой тумани"),
                ("Умумий майдон", "0.2 га"),
            ],
            "Бино маълумотлари": [("Умумий майдон", "0.2 га"), ("Бино қуввати (ўрин сони)", "56")],
        },
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert (entry["org"], entry["create"]) == ("d-nm-01", None)
    assert "profile.fullName" not in entry["profile"]
    assert entry["profile"]["profile.building.areaM2"] == 2000  # 0.2 га — hujjatdagidek, m² da
    assert entry["profile"]["profile.building.seats"] == 56


def test_extract_aniqlanmagan_fayl_import_qilinmaydi(coded: Tree, tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    make_docx(src / "9_Саволномага.docx", "", {"Кадастр маълумотлари": [("Манзил", "1-уй")]}, {docs.BUILDING_PHOTO_ROW: [JPEG]})
    output = extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert (entry["org"], entry["create"], entry["profile"]) == (None, None, {})
    assert "ANIQLANMADI" in output and any("aniqlanmadi" in note for note in entry["notes"])
    before = (Organization.objects.count(), OrganizationPhoto.objects.count())
    assert "o'tkazib yuborildi" in run_import(tmp_path / "out")
    assert (Organization.objects.count(), OrganizationPhoto.objects.count()) == before


def test_extract_bir_tashkilotga_bir_nechta_bino(coded: Tree, tmp_path: Path) -> None:
    """Asosiy bino + «2 бино»: profil asosiysidan, suratlar ikkalasidan (fayl nomlari to'qnashmaydi).
    Yo'q joyning ikkinchi binosi ikkinchi marta yaratilmaydi."""
    src = tmp_path / "src"
    src.mkdir()
    title = "(Чуст туман ахборот-кутубхона маркази)"
    make_docx(
        src / "Чуст_2_бино.docx",
        title,
        {"Кадастр маълумотлари": [("Манзил", "Иккинчи кўча, 2-уй"), (docs.BUILDING_PHOTO_ROW, "")]},
        {docs.BUILDING_PHOTO_ROW: [PNG + b"b2"]},
    )
    make_docx(
        src / "Чуст_асосий.docx",
        title,
        {"Кадастр маълумотлари": [("Манзил", "Асосий кўча, 1-уй"), (docs.BUILDING_PHOTO_ROW, "")]},
        {docs.BUILDING_PHOTO_ROW: [JPEG + b"b1"]},
    )
    city = "(Косонсой шаҳар ахборот-кутубхона маркази)"
    make_docx(src / "Косонсой_шаҳар.docx", city, {"Кадастр маълумотлари": [("Манзил", "1-уй")]})
    make_docx(src / "Косонсой_шаҳар_иккинчи_биноси.docx", city, {"Кадастр маълумотлари": [("Манзил", "2-уй")]})
    extract(src, tmp_path / "out")
    by_source = {e["source"]: e for e in manifest(tmp_path / "out")["organizations"]}

    main, second = by_source["Чуст_асосий.docx"], by_source["Чуст_2_бино.docx"]
    assert main["org"] == second["org"] == "d-nm-02"
    assert main["profile"]["profile.address.street"] == "Asosiy ko'cha, 1-uy"
    assert second["profile"] == {} and any("qo'shimcha bino" in n for n in second["notes"])
    files = [p["file"] for e in (main, second) for p in e["photos"]]
    assert len(set(files)) == 2

    first, other = by_source["Косонсой_шаҳар.docx"], by_source["Косонсой_шаҳар_иккинчи_биноси.docx"]
    assert first["create"]["code"] == other["create"]["code"] == "d-nm-03"
    run_import(tmp_path / "out")
    assert Organization.objects.filter(code="d-nm-03").count() == 1
    assert Organization.objects.filter(name="Kosonsoy shahar axborot-kutubxona markazi").count() == 1
    org = Organization.objects.get(pk=coded.chust.pk)
    assert org.address_street == "Asosiy ko'cha, 1-uy"
    assert OrganizationPhoto.objects.filter(organization=org).count() == 2


def test_extract_asosiysi_aniqlanmagan_ikki_fayl_qayta_importda_ozgarmaydi(coded: Tree, tmp_path: Path) -> None:
    """Bitta hujjatning ikki nusxasi («(2)», «(3)»): har maydonni oxirgi fayl yozadi, qayta import — o'zgarishsiz."""
    src = tmp_path / "src"
    src.mkdir()
    title = "(Чуст туман ахборот-кутубхона маркази)"
    for name, area in (("Чуст (2).docx", "370.35 м²"), ("Чуст (3).docx", "298.49 м²")):
        make_docx(src / name, title, {"Кадастр маълумотлари": [("Манзил", "1-уй"), ("Умумий майдон", area)]})
    extract(src, tmp_path / "out")
    entries = manifest(tmp_path / "out")["organizations"]
    assert all(any("asosiysi aniqlanmadi" in n for n in e["notes"]) for e in entries)
    assert "profile.building.areaM2" not in entries[0]["profile"]
    run_import(tmp_path / "out")
    assert Organization.objects.get(pk=coded.chust.pk).area_m2 == 298
    before = AuditLog.objects.count()
    assert "o'zgarish yo'q" in run_import(tmp_path / "out")
    assert AuditLog.objects.count() == before


def test_extract_lotin_yozuvidagi_savolnoma(coded: Tree, tmp_path: Path) -> None:
    """Bo'lim va qator nomlari lotinda («Kadastr ma’lumotlari», «To‘liq nomlanishi») — kirillchadagidek o'qiladi."""
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "Chust_tuman_AKM.docx",
        "Bino va inshootlar holatini o‘rganish bo‘yicha JADVAL",
        {
            "Kadastr ma’lumotlari": [("To‘liq nomlanishi", "Chust tuman axborot-kutubxona markazi"), ("Manzil", "Navoiy ko‘chasi, 5-uy")],
            "Bino pasporti": [("Tashkil etilgan yili", "2019-yil")],
            "Bino ma’lumotlari": [("Umumiy maydon", "250 m²"), ("Bino holatidan fotolavhalar", "")],
            "Xona ma’lumotlari": [("Xona quvvati (o‘rin soni)", "30")],
        },
        {"Bino holatidan fotolavhalar": [JPEG]},
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "d-nm-02"
    profile = entry["profile"]
    assert profile["profile.fullName"] == "Chust tuman axborot-kutubxona markazi"
    assert (profile["profile.foundedYear"], profile["profile.building.areaM2"], profile["profile.building.seats"]) == (2019, 250, 30)
    assert profile["profile.address.street"].startswith("Navoiy ko")
    assert [p["kind"] for p in entry["photos"]] == ["exterior"]


def test_extract_buzilgan_rasm_havolasi(coded: Tree, tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    path = make_docx(
        src / "Чуст.docx",
        "(Чуст туман ахборот-кутубхона маркази)",
        {"Кадастр маълумотлари": [("Манзил", "1-уй"), (docs.BUILDING_PHOTO_ROW, "")]},
        {docs.BUILDING_PHOTO_ROW: [JPEG]},
    )
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    parts["word/_rels/document.xml.rels"] = parts["word/_rels/document.xml.rels"].replace(b"media/image1.jpeg", b"NULL")
    with zipfile.ZipFile(path, "w") as z:
        for name, data in parts.items():
            z.writestr(name, data)
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "d-nm-02" and entry["photos"] == []
    assert any("buzilgan" in n for n in entry["notes"])


def test_extract_nomalum_hudud(tmp_path: Path, tree: Tree) -> None:
    with pytest.raises(CommandError):
        extract(tmp_path, tmp_path / "out", region="zz")


# ───────────── import_buildings ─────────────


@pytest.fixture
def prepared(coded: Tree, tmp_path: Path) -> Path:
    src = tmp_path / "src"
    src.mkdir()
    kosonsoy_docx(src)
    make_docx(
        src / "Косонсой_шаҳар.docx", "(Косонсой шаҳар ахборот-кутубхона маркази)", {"Кадастр маълумотлари": [("Манзил", "Обод кўча, 1-уй")]}
    )
    extract(src, tmp_path / "out")
    return tmp_path / "out"


def test_import_profil_va_suratlarni_yozadi(prepared: Path, coded: Tree, manager: APIClient) -> None:
    run_import(prepared)
    org = Organization.objects.get(pk=coded.kosonsoy.pk)
    assert (org.full_name, org.address_street, org.founded_year, org.area_m2, org.seats, org.wifi) == (
        "Kosonsoy tuman axborot-kutubxona markazi",
        '"Yoshlik" MFY, Mustaqillik ko\'chasi, 1-uy',
        2019,
        444,
        40,
        True,
    )
    assert (org.address_region, org.address_district) == ("Namangan viloyati", "Kosonsoy tumani")
    assert org.director_name == ""  # «Масъул шахс» — direktor emas

    photos = list(OrganizationPhoto.objects.filter(organization=org).order_by("position"))
    assert [(p.kind, p.is_main) for p in photos] == [("exterior", True), ("interior", False)]
    for p in photos:
        assert p.url == f"/api/organizations/{org.pk}/photos/{p.pk}/file"
        assert p.file.name.startswith(f"org-photos/{org.pk}/")

    entry = AuditLog.objects.get(action="organization.import", object_type=ORG_TYPE, object_id=str(org.pk))
    assert entry.actor is None
    assert entry.after["profile.building.seats"] == 40 and len(entry.after["profile.photos"]) == 2
    history = card(manager, org)["history"]
    assert any(row["note"] == "Savolnomadan import" and row["field"] == "profile.building.seats" for row in history)


def test_import_yoq_tashkilotni_yaratadi(prepared: Path, coded: Tree) -> None:
    run_import(prepared)
    city = Organization.objects.get(code="d-nm-03")
    assert (city.name, city.short_name, city.type, city.level, city.parent_id) == (
        "Kosonsoy shahar axborot-kutubxona markazi",
        "Kosonsoy SHAKM",
        "Shahar AKM",
        "district",
        coded.namangan.pk,
    )
    assert city.address_district == "Kosonsoy shahri" and city.address_street == "Obod ko'cha, 1-uy"
    assert AuditLog.objects.filter(action="organization.create", object_id=str(city.pk)).exists()


def test_import_idempotent(prepared: Path) -> None:
    run_import(prepared)
    state = (
        sorted(Organization.objects.values_list("pk", "version", "updated_at")),
        OrganizationPhoto.objects.count(),
        AuditLog.objects.count(),
    )
    output = run_import(prepared)
    assert "+0 surat" in output and "o'zgarish yo'q" in output
    assert (
        sorted(Organization.objects.values_list("pk", "version", "updated_at")),
        OrganizationPhoto.objects.count(),
        AuditLog.objects.count(),
    ) == state


def test_dry_run_hech_narsa_yozmaydi(prepared: Path, media_root: Path) -> None:
    state = (sorted(Organization.objects.values_list("pk", "version")), OrganizationPhoto.objects.count(), AuditLog.objects.count())
    output = run_import(prepared, "--dry-run")
    assert "YARATILADI" in output
    assert (sorted(Organization.objects.values_list("pk", "version")), OrganizationPhoto.objects.count(), AuditLog.objects.count()) == state
    assert not media_root.exists() or not any(media_root.rglob("*.*"))


def test_foydalanuvchi_ozgartirgan_maydonga_tegilmaydi(prepared: Path, coded: Tree, manager: APIClient) -> None:
    r = patch_org(manager, coded.kosonsoy, {"profile": {"building": {"seats": 12}}})
    assert r.status_code == 200, r.content
    output = run_import(prepared)
    org = Organization.objects.get(pk=coded.kosonsoy.pk)
    assert org.seats == 12 and org.founded_year == 2019
    assert "profile.building.seats (foydalanuvchi o'zgartirgan)" in output


def test_olib_tashlangan_surat_qaytmaydi(prepared: Path, coded: Tree, manager: APIClient) -> None:
    run_import(prepared)
    current = card(manager, coded.kosonsoy)["profile"]["photos"]
    r = patch_org(manager, coded.kosonsoy, {"profile": {"photos": [current[1]]}})  # bino surati olib tashlandi
    assert r.status_code == 200, r.content
    run_import(prepared)
    active = OrganizationPhoto.objects.filter(organization=coded.kosonsoy, removed_at__isnull=True)
    assert [p.kind for p in active] == ["interior"]


def test_suratlar_ondan_oshmaydi(prepared: Path, coded: Tree) -> None:
    for i in range(9):
        OrganizationPhoto.objects.create(organization=coded.kosonsoy, url=f"/x/{i}.jpg", kind="hall", position=i)
    output = run_import(prepared)
    assert OrganizationPhoto.objects.filter(organization=coded.kosonsoy, removed_at__isnull=True).count() == 10
    assert "10 tadan oshadi" in output


def test_manifestdagi_skip_va_tur(prepared: Path, coded: Tree) -> None:
    data = manifest(prepared)
    kosonsoy = next(e for e in data["organizations"] if e["org"] == "d-nm-01")
    kosonsoy["photos"][0]["skip"] = True
    kosonsoy["photos"][1]["kind"] = "hall"
    (prepared / "manifest.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    run_import(prepared)
    assert [(p.kind, p.is_main) for p in OrganizationPhoto.objects.filter(organization=coded.kosonsoy)] == [("hall", False)]


def test_manifest_topilmasa_xato(tmp_path: Path, tree: Tree) -> None:
    with pytest.raises(CommandError):
        run_import(tmp_path)


# ───────────── surat fayli endpointi ─────────────


def photo_of(org: Organization, kind: str = "exterior") -> OrganizationPhoto:
    return OrganizationPhoto.objects.get(organization=org, kind=kind, removed_at__isnull=True)


def test_surat_fayli_beriladi(prepared: Path, coded: Tree, district_akm: APIClient, leader: APIClient) -> None:
    run_import(prepared)
    photo = photo_of(coded.kosonsoy)
    for client in (district_akm, leader):
        r = client.get(photo.url)
        assert r.status_code == 200
        assert r["Content-Type"] == "image/jpeg"
        assert r["X-Content-Type-Options"] == "nosniff"
        assert b"".join(r.streaming_content) == JPEG + b"bino"
    png = photo_of(coded.kosonsoy, "interior")
    assert district_akm.get(png.url)["Content-Type"] == "image/png"


def test_qamrovdan_tashqarida_404(prepared: Path, coded: Tree, tmp_path: Path) -> None:
    run_import(prepared)
    chust_akm = client_as("chust", ["akm"], coded.chust)
    assert chust_akm.get(photo_of(coded.kosonsoy).url).status_code == 404
    # boshqa tashkilot id'si bilan so'ralsa ham — 404
    other = f"/api/organizations/{coded.chust.pk}/photos/{photo_of(coded.kosonsoy).pk}/file"
    assert client_as("boshqaruvchi2", ["manager"]).get(other).status_code == 404


def test_olib_tashlangan_va_faylsiz_surat_404(prepared: Path, coded: Tree, manager: APIClient) -> None:
    run_import(prepared)
    photo = photo_of(coded.kosonsoy)
    url = photo.url
    OrganizationPhoto.objects.filter(pk=photo.pk).update(removed_at="2026-12-11T10:00:00+05:00")
    assert manager.get(url).status_code == 404
    plain = OrganizationPhoto.objects.create(organization=coded.kosonsoy, url="idb:abc", kind="hall")
    assert manager.get(f"/api/organizations/{coded.kosonsoy.pk}/photos/{plain.pk}/file").status_code == 404


def test_tizimga_kirmagan_va_rolsiz(prepared: Path, coded: Tree) -> None:
    run_import(prepared)
    url = photo_of(coded.kosonsoy).url
    assert APIClient().get(url).status_code in (401, 403)


def test_profil_saqlanganda_fayl_saqlanib_qoladi(prepared: Path, coded: Tree, manager: APIClient) -> None:
    run_import(prepared)
    photos = card(manager, coded.kosonsoy)["profile"]["photos"]
    photos[0]["caption"] = "Yangi izoh"
    r = patch_org(manager, coded.kosonsoy, {"profile": {"photos": photos}})
    assert r.status_code == 200, r.content
    photo = photo_of(coded.kosonsoy)
    assert photo.caption == "Yangi izoh" and photo.file
    assert manager.get(photo.url).status_code == 200


def test_extract_bir_xil_skeletli_boshqa_soz_joy_emas(coded: Tree, tmp_path: Path) -> None:
    """«ochist» skeleti «Chust» bilan bir xil (chst), lekin birinchi harfi boshqa — joy deb olinmaydi."""
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "savolnoma.docx",
        "Izoh: bino ochist holatda",
        {"Кадастр маълумотлари": [("Тўлиқ номланиши", "Косонсой туман ахборот-кутубхона маркази")]},
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "d-nm-01"


def test_extract_kochirilgan_sarlavha_qolgan_maydonlarni_bosmaydi(coded: Tree, tmp_path: Path) -> None:
    """Sarlavha boshqa tuman faylidan ko'chirilgan («Чуст туман АКМ … ЖАДВАЛ»), qolgan hamma joyda — Kosonsoy."""
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "15Косонсой_туман_Саволномага_2_илова.docx",
        "Чуст туман АКМ Бино ва иншоотлар ҳолатини ўрганиш бўйича ЖАДВАЛ",
        {
            "Кадастр маълумотлари": [
                ("Тўлиқ номланиши", "Косонсой туман ахборот-кутубхона маркази"),
                ("Туман", "Косонсой тумани"),
                ("Қисқа номланиши", "Косонсой ТАКМ"),
            ]
        },
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "d-nm-01"
    assert entry["profile"]["profile.fullName"] == "Kosonsoy tuman axborot-kutubxona markazi"


def test_extract_respublika_akm_viloyat_akm_deb_olinadi(coded: Tree, tmp_path: Path) -> None:
    """Qoraqalpog'iston: «… Respublikasi Axborot-kutubxona markazi» / «QR AKM» — hudud AKM; bino joyi («Kosonsoy tumani»)
    tashkilotni belgilamaydi."""
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "QR AKM_ BINO.docx",
        "Бино ва иншоотлар ҳолатини ўрганиш бўйича ЖАДВАЛ",
        {
            "Кадастр маълумотлари": [
                ("Тўлиқ номланиши", "Қорақалпоғистон Республикаси Ахборот-кутубхона маркази"),
                ("Туман", "Косонсой тумани"),
                ("Қисқа номланиши", "QR AKM"),
            ]
        },
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "r-nm"
    assert entry["profile"]["profile.fullName"] == "Qoraqalpog'iston Respublikasi axborot-kutubxona markazi"


def test_extract_yuqori_tashkilot_nomi_viloyat_akm_emas(coded: Tree, tmp_path: Path) -> None:
    """«… Respublikasi Axborot-kutubxona markaziga qarashli Kosonsoy tumani …» — Kosonsoy TAKM, hudud AKM emas."""
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "savolnoma.docx",
        "Қорақалпоғистон Республикаси Ахборот-кутубхона марказига қарашли Косонсой тумани Ахборот-кутубхона маркази",
        {"Кадастр маълумотлари": [("Туман", "Косонсой тумани")]},
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "d-nm-01"
