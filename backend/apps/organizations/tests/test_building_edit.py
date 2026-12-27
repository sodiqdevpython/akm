"""«Bino va jihozlar»ni boshqaruvchi tahriri — docs/org-building-spec.md 1.3, 2 (1-, 3-, 4-qoidalar), 4.2.

`PATCH /api/organizations/{id}/building`: «Bino» shakli qiymatlari, savolnoma mazmuni va «Qo'shimcha maydonlar».
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.organizations.models import BuildingQuestionnaire, DataConfirmation, OrganizationFormData

from .test_building_data import bino_docx, building_url
from .test_buildings_import import coded, extract, media_root, run_import  # noqa: F401
from .utils import Tree

pytestmark = pytest.mark.django_db

SECTIONS = [{"title": "Bino", "rows": [["Qurilgan yili", "1961-1966 y."], ["Holati", "o'rta"]]}]


@pytest.fixture
def bino(coded: Tree) -> OrganizationFormData:  # noqa: F811
    return OrganizationFormData.objects.create(
        organization=coded.kosonsoy, form_code="BINO", values={"7.1": {"maydon": 443.6}}, source="import", note="a.docx"
    )


@pytest.fixture
def document(coded: Tree) -> BuildingQuestionnaire:  # noqa: F811
    return BuildingQuestionnaire.objects.create(organization=coded.kosonsoy, source="a.docx", sections=SECTIONS)


def patch(client: APIClient, org_id: int, **body: Any) -> Any:
    return client.patch(building_url(org_id), body, format="json")


def questionnaire_body(sections: Any, record: BuildingQuestionnaire | None = None, version: int | None = None) -> dict[str, Any]:
    return {
        "id": str(record.pk) if record else None,
        "version": version if version is not None else (record.version if record else 0),
        "sections": sections,
    }


# ───────────── shakl qiymatlari ─────────────


def test_shakl_qiymatlari_almashadi(manager: APIClient, coded: Tree, bino: OrganizationFormData) -> None:  # noqa: F811
    values = {"3.1": {"son": 1972}, "3.2": {"son": None}, "5": {"moslashgan": ""}, "4": {"qaror": "Yangi bino so'ralgan"}}
    r = patch(manager, coded.kosonsoy.pk, form={"code": "BINO", "version": bino.version, "values": values})
    assert r.status_code == 200, r.content
    saved = r.json()["forms"]["BINO"]
    # to'liq almashadi (7.1 yuborilmagan — olib tashlangan), bo'sh qiymat saqlanmaydi
    assert saved["values"] == {"3.1": {"son": 1972}, "4": {"qaror": "Yangi bino so'ralgan"}}
    assert (saved["source"], saved["submissionId"], saved["version"]) == ("manual", None, bino.version + 1)
    assert saved["note"]  # kim tahrirlagani
    log = AuditLog.objects.get(action="organization.form_data", object_id=str(coded.kosonsoy.pk))
    assert log.actor is not None and log.role == "manager"
    assert log.before["values"] == {"7.1": {"maydon": 443.6}} and log.after["values"] == saved["values"]


def test_shakl_yozuvi_yoq_bolsa_yaratiladi(manager: APIClient, coded: Tree) -> None:  # noqa: F811
    body = {"code": "BINO", "version": 0, "values": {"7.1": {"maydon": 120}}}
    r = patch(manager, coded.kosonsoy.pk, form=body)
    assert r.status_code == 200, r.content
    assert r.json()["forms"]["BINO"]["values"] == {"7.1": {"maydon": 120}}
    assert patch(manager, coded.kosonsoy.pk, form=body).status_code == 409  # endi yozuv bor — versiya 0 eskirgan


# ───────────── savolnoma ─────────────


def test_savolnoma_tahriri_va_yangi_maydon(
    manager: APIClient,
    coded: Tree,  # noqa: F811
    document: BuildingQuestionnaire,
) -> None:
    sections = [
        {"title": "Bino", "rows": [["Qurilgan yili", "1966"], ["Lift", "yo'q"], ["Izoh", ""], ["", ""]]},
        {"title": "", "rows": []},
        {"title": "Jihozlar", "rows": [["Proyektor", "2 ta, 2024-yil"]]},
    ]
    r = patch(manager, coded.kosonsoy.pk, questionnaire=questionnaire_body(sections, document))
    assert r.status_code == 200, r.content
    [saved] = r.json()["questionnaires"]
    assert saved["sections"] == [
        {"title": "Bino", "rows": [["Qurilgan yili", "1966"], ["Lift", "yo'q"], ["Izoh", ""]]},
        {"title": "Jihozlar", "rows": [["Proyektor", "2 ta, 2024-yil"]]},
    ]
    assert (saved["id"], saved["source"], saved["manual"], saved["version"]) == (str(document.pk), "a.docx", False, document.version + 1)
    assert saved["editedBy"] and saved["editedAt"]
    log = AuditLog.objects.get(action="organization.questionnaire", object_id=str(coded.kosonsoy.pk))
    assert log.actor is not None
    assert log.before["sections"] == SECTIONS  # olib tashlangan «Holati» ham jurnalda qoladi
    assert log.after["sections"] == saved["sections"]


def test_qoshimcha_maydonlar_savolnomasiz_tashkilotda(manager: APIClient, district_akm: APIClient, coded: Tree) -> None:  # noqa: F811
    sections = [{"title": "", "rows": [["Generator", "bor, 5 kVt"]]}]
    r = patch(manager, coded.kosonsoy.pk, questionnaire=questionnaire_body(sections))
    assert r.status_code == 200, r.content
    [saved] = r.json()["questionnaires"]
    assert saved["manual"] is True and saved["sections"] == sections
    assert district_akm.get(building_url(coded.kosonsoy.pk)).json()["questionnaires"] == [saved]  # AKM ko'radi

    r = patch(manager, coded.kosonsoy.pk, questionnaire=questionnaire_body(sections))
    assert r.status_code == 409 and r.json()["code"] == "conflict"  # ikkinchisi yaratilmaydi
    assert BuildingQuestionnaire.objects.filter(organization=coded.kosonsoy).count() == 1


def test_shakl_va_savolnoma_birga(
    manager: APIClient,
    coded: Tree,  # noqa: F811
    bino: OrganizationFormData,
    document: BuildingQuestionnaire,
) -> None:
    """Bitta tranzaksiya: savolnoma versiyasi eskirgan bo'lsa, shakl ham yozilmaydi."""
    form = {"code": "BINO", "version": bino.version, "values": {"7.1": {"maydon": 1}}}
    r = patch(manager, coded.kosonsoy.pk, form=form, questionnaire=questionnaire_body([], document, version=document.version + 5))
    assert r.status_code == 409 and r.json()["code"] == "conflict"
    bino.refresh_from_db()
    document.refresh_from_db()
    assert bino.values == {"7.1": {"maydon": 443.6}} and document.sections == SECTIONS
    assert not AuditLog.objects.filter(action__in=("organization.form_data", "organization.questionnaire")).exists()


def test_ozgarishsiz_saqlash_yozilmaydi(
    manager: APIClient,
    coded: Tree,  # noqa: F811
    bino: OrganizationFormData,
    document: BuildingQuestionnaire,
) -> None:
    r = patch(
        manager,
        coded.kosonsoy.pk,
        form={"code": "BINO", "version": bino.version, "values": bino.values},
        questionnaire=questionnaire_body(SECTIONS, document),
    )
    assert r.status_code == 200, r.content
    body = r.json()
    assert (body["forms"]["BINO"]["source"], body["forms"]["BINO"]["version"]) == ("import", bino.version)
    assert (body["questionnaires"][0]["editedAt"], body["questionnaires"][0]["version"]) == (None, document.version)
    assert not AuditLog.objects.filter(action__in=("organization.form_data", "organization.questionnaire")).exists()


# ───────────── ruxsat, mavjudlik, tekshiruv ─────────────


def test_boshqaruvchi_va_AKMning_ozidan_boshqaga_403(
    region_akm: APIClient,
    leader: APIClient,
    coded: Tree,  # noqa: F811
    document: BuildingQuestionnaire,
) -> None:
    for client in (region_akm, leader):  # viloyat AKM o'z tumaninikini faqat o'qiydi
        assert patch(client, coded.kosonsoy.pk, questionnaire=questionnaire_body([], document)).status_code == 403
    assert APIClient().patch(building_url(coded.kosonsoy.pk), {}, format="json").status_code == 401
    document.refresh_from_db()
    assert document.sections == SECTIONS


def test_AKM_ozinikini_tasdiqlab_saqlaydi(
    manager: APIClient,
    district_akm: APIClient,
    coded: Tree,  # noqa: F811
    bino: OrganizationFormData,
    document: BuildingQuestionnaire,
) -> None:
    """docs/passport-spec.md 4.1: to'g'riligiga AKMning o'zi javobgar — tasdiqsiz saqlanmaydi."""
    pk = coded.kosonsoy.pk
    form = {"code": "BINO", "version": bino.version, "values": {"7.1": {"maydon": 500}}}
    r = patch(district_akm, pk, form=form)
    assert r.status_code == 400 and "confirmed" in r.json()["errors"], r.content
    assert patch(district_akm, pk, confirmed=True).status_code == 400  # o'zgarish yuborilmadi
    assert patch(district_akm, coded.chust.pk, form={**form, "version": 0}, confirmed=True).status_code == 404
    bino.refresh_from_db()
    assert bino.values == {"7.1": {"maydon": 443.6}} and not DataConfirmation.objects.exists()

    r = patch(district_akm, pk, form=form, questionnaire=questionnaire_body([], document), confirmed=True)
    assert r.status_code == 200, r.content
    assert r.json()["forms"]["BINO"]["values"] == {"7.1": {"maydon": 500}}
    assert DataConfirmation.objects.get(organization=coded.kosonsoy).is_current is True

    # boshqaruvchi keyin o'zgartirsa — tasdiq eskiradi
    version = r.json()["forms"]["BINO"]["version"]
    assert patch(manager, pk, form={**form, "version": version, "values": {"7.1": {"maydon": 501}}}).status_code == 200
    assert DataConfirmation.objects.get(organization=coded.kosonsoy).is_current is False


def test_topilmasa_404(manager: APIClient, coded: Tree, document: BuildingQuestionnaire) -> None:  # noqa: F811
    assert patch(manager, 999_999, questionnaire=questionnaire_body([])).status_code == 404
    # boshqa tashkilotning savolnomasi
    assert patch(manager, coded.chust.pk, questionnaire=questionnaire_body([], document)).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"boshqa": 1},
        {"form": {"code": "J1", "version": 0, "values": {}}},
        {"form": {"code": "BINO", "values": {}}},
        {"form": {"code": "BINO", "version": 0, "values": []}},
        {"form": {"code": "BINO", "version": 0, "values": {"1": 5}}},
        {"form": {"code": "BINO", "version": 0, "values": {"1": {"son": {"a": 1}}}}},
        {"form": {"code": "BINO", "version": 0, "values": {"1": {"qaror": "x" * 5001}}}},
        {"questionnaire": {"id": None, "version": 0}},
        {"questionnaire": {"id": None, "version": 0, "sections": [{"title": "A", "rows": [["", "nomsiz qiymat"]]}]}},
        {"questionnaire": {"id": None, "version": 0, "sections": [{"title": "A", "rows": [["bitta"]]}]}},
        {"questionnaire": {"id": None, "version": 0, "sections": [{"title": "A", "rows": [["a", "x" * 5001]]}]}},
        {"questionnaire": {"id": None, "version": 0, "sections": [{"title": "A", "rows": [["a", "b"]], "x": 1}]}},
        {"questionnaire": {"id": None, "version": 0, "sections": [{"title": "A", "rows": [["a", "b"]] * 501}]}},
        {"questionnaire": {"id": None, "version": 0, "sections": [{"title": str(i), "rows": []} for i in range(51)]}},
    ],
)
def test_notogri_tana_400(manager: APIClient, coded: Tree, body: dict[str, Any]) -> None:  # noqa: F811
    r = manager.patch(building_url(coded.kosonsoy.pk), body, format="json")
    assert r.status_code == 400, r.content
    assert r.json()["code"] == "validation_error"
    assert not OrganizationFormData.objects.exists() and not BuildingQuestionnaire.objects.exists()


# ───────────── import bilan munosabat (2-bo'lim) ─────────────


def test_tahrirlangan_yozuvga_import_tegmaydi(manager: APIClient, coded: Tree, tmp_path: Path) -> None:  # noqa: F811
    src = tmp_path / "src"
    src.mkdir()
    bino_docx(src)
    extract(src, tmp_path / "out")
    run_import(tmp_path / "out")
    form = OrganizationFormData.objects.get(organization=coded.kosonsoy)
    document = BuildingQuestionnaire.objects.get(organization=coded.kosonsoy)
    sections = [{"title": "Bino", "rows": [["Qurilgan yili", "1970"]]}]
    r = patch(
        manager,
        coded.kosonsoy.pk,
        form={"code": "BINO", "version": form.version, "values": {"3.1": {"son": 1970}}},
        questionnaire=questionnaire_body(sections, document),
    )
    assert r.status_code == 200, r.content

    output = run_import(tmp_path / "out")
    form.refresh_from_db()
    document.refresh_from_db()
    assert (form.source, form.values) == ("manual", {"3.1": {"son": 1970}})
    assert document.sections == sections
    assert output.count("boshqaruvchi") == 2  # ikkalasi ham chiqishda aytiladi
