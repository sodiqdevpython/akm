"""Tashkilot binosi ma'lumotlari — docs/org-building-spec.md (savolnoma → «Bino» shakli, savolnoma jadvali, API).

Qabul qilingan hisobot va oldindan to'ldirish — `apps/submissions/tests/test_org_building.py`.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.organizations import building_docs as docs
from apps.organizations.models import BuildingQuestionnaire, OrganizationFormData

from .test_buildings_import import coded, extract, make_docx, manifest, media_root, run_import  # noqa: F401
from .utils import Tree, client_as

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 11)


# ───────────── qoidalar (3-bo'lim) ─────────────


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1959-й", 1959),
        ("1956 йил", 1956),
        ("1961-1966 й.", None),  # oraliq — qaysi yil ekani hujjatda aniq emas
        ("2014-2015 йилларда қисман", None),
        ("", None),
        ("2030", None),  # kelajak
    ],
)
def test_bitta_yil_qoidasi(text: str, expected: int | None) -> None:
    assert docs.single_year(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("мос келади", "Moslashgan"),
        ("Ҳа, мос келади", "Moslashgan"),
        ("ҳа", "Moslashgan"),
        ("мос келмайди", "Moslashmagan"),
        ("Moskelmaydi", "Moslashmagan"),  # imlo xatosi
        ("mos kelamaydi", "Moslashmagan"),
        ("йўқ", "Moslashmagan"),
        ("қисман мос келади", None),
        ("Kisman mos", None),
        ("0", None),
        ("", None),
    ],
)
def test_moslik_qoidasi(text: str, expected: str | None) -> None:
    assert docs.suitability(text) == expected


def test_kasrli_maydon_olinmaydi() -> None:
    assert docs.area_number("157/1 m²") is None  # 157,1 mi yoki boshqa narsami — hujjatdan aniq emas
    assert docs.area_number("346.29 m²") == 346.29


def test_ming_ajratgichli_maydon_noaniq() -> None:
    """«1.252 m²» — 1252 mi, 1,252 mi, hujjatdan aniq emas: olinmaydi. 2 yoki 4 xonali kasr — oddiy son."""
    assert docs.area_number("1.252 m²") is None
    assert docs.area_number("1,252 м2") is None
    assert docs.area_number("1085,78 m²") == 1085.78
    assert docs.area_number("0.1086 m²") == 0.1086


def test_bino_maydoni_birlik_xatosi_bolsa_kadastrdagisi(tmp_path: Path) -> None:
    """«Бино»da «0.1086 m²» (1 m² dan kichik — birlik xatosi) — «Кадастр»dagi umumiy maydon olinadi."""
    q = docs.read(
        make_docx(
            tmp_path / "a.docx",
            "Косонсой туман ахборот-кутубхона маркази",
            {
                "Кадастр маълумотлари": [("Умумий майдон", "1085,78 m²")],
                "Бино маълумотлари": [("Умумий майдон", "0.1086 m²")],
            },
        )
    )
    assert docs.building_area(q) == 1085.78


def test_bino_va_kadastr_maydoni_noaniq_bolsa_bosh(tmp_path: Path) -> None:
    q = docs.read(
        make_docx(
            tmp_path / "a.docx",
            "Косонсой туман ахборот-кутубхона маркази",
            {
                "Кадастр маълумотлари": [("Умумий майдон", "1.252 m²")],
                "Бино маълумотлари": [("Умумий майдон", "1.252 m²")],
            },
        )
    )
    assert docs.building_area(q) is None


@pytest.mark.parametrize("answer", ["Мавжуд эмас", "Mavjud emas.", "Йўқ", "-"])
def test_manzil_orniga_javob_yoqligi_yozilmaydi(tmp_path: Path, answer: str) -> None:
    """«Манзил: Мавжуд эмас» — manzil emas: profilga yozilmaydi (eski manzil ustiga tushmasin)."""
    q = docs.read(
        make_docx(
            tmp_path / "a.docx",
            "Косонсой туман ахборот-кутубхона маркази",
            {"Кадастр маълумотлари": [("Манзил", answer)], "Бино маълумотлари": [("Умумий майдон", "160")]},
        )
    )
    values = docs.profile_values(q, docs.Identity("district", place="Kosonsoy"))
    assert "profile.address.street" not in values
    assert values["profile.building.areaM2"] == 160


def test_toliq_nomdan_yuqori_tashkilot_olib_tashlanadi(coded: Tree, tmp_path: Path) -> None:  # noqa: F811
    """«Alisher Navoiy nomidagi Milliy kutubxona tasarrufidagi … Respublikasi Kosonsoy tumani …» → «Kosonsoy tuman …»."""
    src = tmp_path / "src"
    src.mkdir()
    make_docx(
        src / "a.docx",
        "Бино ва иншоотлар ҳолатини ўрганиш бўйича ЖАДВАЛ",
        {
            "Кадастр маълумотлари": [
                (
                    "Тўлиқ номланиши",
                    "Алишер Навоий номидаги Миллий кутубхона тасарруфидаги Қорақалпоғистон Республикаси "
                    "Косонсой тумани Ахборот-кутубхона маркази",
                ),
            ]
        },
    )
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    assert entry["org"] == "d-nm-01"
    assert entry["profile"]["profile.fullName"] == "Kosonsoy tuman axborot-kutubxona markazi"


# ───────────── import ─────────────


def bino_docx(folder: Path, name: str = "Косонсой_ТАКМ.docx", built: str = "1961-1966 й.") -> Path:
    return make_docx(
        folder / name,
        "Косонсой туман ахборот-кутубхона маркази",
        {
            "Кўрсаткичлар": [("Кўрсаткичлар / Савол", "Маълумот")],
            "Бино маълумотлари": [
                ("Қурилган йили", built),
                ("Охирги таъмирланган йил", "2016-й"),
                ("Бино ташкилот фаолиятига мос келиши", "мос келади"),
                ("Умумий майдон", "443,6 м²"),
                ("Масъул шахс", "-"),
                ("Ногиронлиги бўлган шахслар учун имконият мавжудлиги", "йўқ"),
                ("Бино ҳолати", "ўрта"),
            ],
        },
    )


def test_import_bino_shakli_va_savolnoma(coded: Tree, tmp_path: Path) -> None:  # noqa: F811
    src = tmp_path / "src"
    src.mkdir()
    bino_docx(src)
    extract(src, tmp_path / "out")
    [entry] = manifest(tmp_path / "out")["organizations"]
    # faqat hujjatda aniq yozilgani: yil oralig'i, «ўрта» holat — olinmaydi
    assert entry["form"] == {"BINO": {"3.2": {"son": 2016}, "5": {"moslashgan": "Moslashgan"}, "7.1": {"maydon": 443.6}}}
    [section] = entry["questionnaire"]
    assert section["title"] == docs.latin("Бино маълумотлари")
    labels = [label for label, _ in section["rows"]]
    assert docs.latin("Масъул шахс") not in labels  # «-» — bo'sh
    assert [docs.latin("Ногиронлиги бўлган шахслар учун имконият мавжудлиги"), docs.latin("йўқ")] in section["rows"]
    assert [docs.latin("Қурилган йили"), docs.latin("1961-1966 й.")] in section["rows"]  # jadvalda — hujjatdagidek

    run_import(tmp_path / "out")
    record = OrganizationFormData.objects.get(organization=coded.kosonsoy, form_code="BINO")
    assert record.source == "import" and record.note == "Косонсой_ТАКМ.docx"
    assert record.values == entry["form"]["BINO"]
    questionnaire = BuildingQuestionnaire.objects.get(organization=coded.kosonsoy)
    assert questionnaire.sections == entry["questionnaire"]

    before = (AuditLog.objects.count(), record.updated_at, questionnaire.updated_at)
    run_import(tmp_path / "out")  # qayta import — o'zgarishsiz
    assert (
        AuditLog.objects.count(),
        OrganizationFormData.objects.get(pk=record.pk).updated_at,
        BuildingQuestionnaire.objects.get(pk=questionnaire.pk).updated_at,
    ) == before


def test_import_dry_run_yozmaydi(coded: Tree, tmp_path: Path) -> None:  # noqa: F811
    src = tmp_path / "src"
    src.mkdir()
    bino_docx(src)
    extract(src, tmp_path / "out")
    output = run_import(tmp_path / "out", "--dry-run")
    assert "BINO: 3.2/son, 5/moslashgan, 7.1/maydon" in output and "savolnoma" in output
    assert not OrganizationFormData.objects.exists() and not BuildingQuestionnaire.objects.exists()


def test_import_hisobot_malumotiga_tegmaydi(coded: Tree, tmp_path: Path) -> None:  # noqa: F811
    OrganizationFormData.objects.create(
        organization=coded.kosonsoy, form_code="BINO", values={"7.1": {"maydon": 500}}, source="report", submission_id=1
    )
    src = tmp_path / "src"
    src.mkdir()
    bino_docx(src)
    extract(src, tmp_path / "out")
    output = run_import(tmp_path / "out")
    assert "qabul qilingan hisobot" in output
    record = OrganizationFormData.objects.get(organization=coded.kosonsoy, form_code="BINO")
    assert (record.source, record.values) == ("report", {"7.1": {"maydon": 500}})
    assert BuildingQuestionnaire.objects.filter(organization=coded.kosonsoy).exists()  # savolnoma baribir saqlanadi


def test_import_hujjat_yangilansa_qiymat_yangilanadi(coded: Tree, tmp_path: Path) -> None:  # noqa: F811
    src = tmp_path / "src"
    src.mkdir()
    bino_docx(src)
    extract(src, tmp_path / "out")
    run_import(tmp_path / "out")
    bino_docx(src, built="1987-йил")
    extract(src, tmp_path / "out2")
    output = run_import(tmp_path / "out2")
    assert "BINO: 3.1/son" in output
    record = OrganizationFormData.objects.get(organization=coded.kosonsoy, form_code="BINO")
    assert record.values["3.1"] == {"son": 1987} and record.values["7.1"] == {"maydon": 443.6}
    assert BuildingQuestionnaire.objects.filter(organization=coded.kosonsoy).count() == 1  # fayl nomi bo'yicha bitta


# ───────────── API (4-bo'lim) ─────────────


def building_url(org_id: int) -> str:
    return f"/api/organizations/{org_id}/building"


def test_api_bino_malumotlari(coded: Tree, district_akm: APIClient, manager: APIClient, tmp_path: Path) -> None:  # noqa: F811
    src = tmp_path / "src"
    src.mkdir()
    bino_docx(src)
    extract(src, tmp_path / "out")
    run_import(tmp_path / "out")

    for client in (district_akm, manager):
        r = client.get(building_url(coded.kosonsoy.pk))
        assert r.status_code == 200, r.content
        body = r.json()
        assert body["forms"]["BINO"]["values"]["7.1"] == {"maydon": 443.6}
        assert body["forms"]["BINO"]["source"] == "import"
        assert body["forms"]["BINO"]["note"] == "Косонсой_ТАКМ.docx"
        assert [q["source"] for q in body["questionnaires"]] == ["Косонсой_ТАКМ.docx"]

    r = manager.get(building_url(coded.chust.pk))
    assert r.status_code == 200 and r.json() == {"forms": {}, "questionnaires": []}


def test_api_qamrovdan_tashqarida_404(coded: Tree, district_akm: APIClient, manager: APIClient) -> None:  # noqa: F811
    assert district_akm.get(building_url(coded.chust.pk)).status_code == 404  # qo'shni tuman
    assert manager.get(building_url(999_999)).status_code == 404


def test_api_tizimga_kirmagan_401(coded: Tree) -> None:  # noqa: F811
    assert APIClient().get(building_url(coded.kosonsoy.pk)).status_code == 401


def test_api_rahbar_va_viloyat_oqiydi(coded: Tree, leader: APIClient, region_akm: APIClient) -> None:  # noqa: F811
    assert leader.get(building_url(coded.kosonsoy.pk)).status_code == 200
    assert region_akm.get(building_url(coded.kosonsoy.pk)).status_code == 200
    assert client_as("buxoro", ["akm"], coded.buxoro).get(building_url(coded.kosonsoy.pk)).status_code == 404
