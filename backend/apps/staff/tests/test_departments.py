"""Bo'limlar → lavozimlar (docs/staff-spec.md, loyiha egasi 2026-12-07): avval bo'lim, so'ng shu bo'limdagi lavozim;
bo'limlar ro'yxati tashkilot darajasiga qarab (viloyat AKM va tuman AKM alohida)."""

from __future__ import annotations

import io
from typing import Any

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.organizations.tests.utils import Tree
from apps.staff.models import Department, DepartmentPosition, Position

from .conftest import employee_body

pytestmark = pytest.mark.django_db

URL = "/api/staff/employees"
DEPTS = "/api/staff/departments"
TECH = "Texnik va xizmat ko'rsatuvchi xodimlar"
ADMIN = "Ma'muriy-boshqaruv xodimlari"
CATALOG = "Kataloglashtirish va axborot-kutubxona fondlariga ishlov berish xizmati"


def dept(level: str, name: str) -> Department:
    return Department.objects.get(level=level, name=name)


def pos(name: str) -> Position:
    return Position.objects.get(name=name)


def create(client: APIClient, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post(URL, body, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def names(results: list[dict[str, Any]]) -> list[str]:
    return [d["name"] for d in results]


# ───────────── seed: hujjatlardagi tuzilma ─────────────


def test_tuman_tuzilmasi() -> None:
    district = Department.objects.filter(level="district", parent__isnull=True).order_by("position")
    assert [d.name for d in district] == [
        ADMIN,
        "Axborot-bibliografiya xizmati",
        "Fondlarni to'ldirish, saqlash va ularga ishlov berish xizmati",
        "Abonementlar va foydalanuvchilarga xizmat ko'rsatish xizmati",
        "Axborot-kommunikatsiya texnologiyalari va raqamlashtirish xizmati",
        TECH,
    ]
    assert not Department.objects.filter(level="district", parent__isnull=False).exists()
    admin = [link.position.name for link in DepartmentPosition.objects.filter(department=dept("district", ADMIN)).order_by("order")]
    assert admin == ["Direktor", "Bosh hisobchi", "Kadrlar bo'yicha inspektor"]
    assert DepartmentPosition.objects.filter(department=dept("district", TECH)).count() == 9


def test_viloyat_tuzilmasi() -> None:
    assert Department.objects.filter(level="region", parent__isnull=True).count() == 8
    sectors = Department.objects.filter(level="region", parent=dept("region", CATALOG)).order_by("position")
    assert [d.name for d in sectors] == [
        "Yig'ma elektron katalog sektori",
        "Axborot-bibliografiya xizmati",
        "O'lkashunoslik axborotlari sektori",
        "Huquqiy axborotlar sektori",
    ]
    admin = [link.position for link in DepartmentPosition.objects.filter(department=dept("region", ADMIN)).order_by("order")]
    assert len(admin) == 6 and all(p.is_management for p in admin)
    assert DepartmentPosition.objects.filter(department=dept("region", TECH)).count() == 12
    # bir lavozim nomi bir necha bo'limda — umumiy ma'lumotnomada bitta yozuv
    assert Position.objects.filter(name__iexact="Xizmat rahbari").count() == 1


# ───────────── ro'yxat: daraja bo'yicha ─────────────


def test_tuman_akm_oz_darajasini_koradi(district_akm: APIClient) -> None:
    body = district_akm.get(DEPTS).json()
    assert body["level"] == "district"
    assert names(body["results"])[0] == ADMIN and len(body["results"]) == 6
    first = body["results"][0]
    assert [p["name"] for p in first["positions"]] == ["Direktor", "Bosh hisobchi", "Kadrlar bo'yicha inspektor"]
    assert first["parentId"] is None and first["positions"][0]["isManagement"] is True


def test_viloyat_akm_oz_darajasini_koradi_sektorlar_bolimidan_keyin(region_akm: APIClient) -> None:
    body = region_akm.get(DEPTS).json()
    assert body["level"] == "region" and len(body["results"]) == 16
    ordered = names(body["results"])
    catalog = ordered.index(CATALOG)
    assert ordered[catalog + 1] == "Yig'ma elektron katalog sektori"
    sector = body["results"][catalog + 1]
    assert sector["parentId"] == body["results"][catalog]["id"]
    assert sector["path"] == f"{CATALOG} › Yig'ma elektron katalog sektori"


def test_viloyat_akm_tuman_darajasini_orgid_bilan(region_akm: APIClient, tree: Tree) -> None:
    assert region_akm.get(DEPTS, {"orgId": tree.kosonsoy.pk}).json()["level"] == "district"
    assert region_akm.get(DEPTS, {"orgId": tree.olot.pk}).status_code == 404  # qamrovdan tashqarida


def test_boshqaruvchi_daraja_va_tashkilot_boyicha(manager: APIClient, tree: Tree) -> None:
    both = manager.get(DEPTS).json()
    assert both["level"] is None and len(both["results"]) == 22
    assert manager.get(DEPTS, {"level": "district"}).json()["level"] == "district"
    assert manager.get(DEPTS, {"orgId": tree.buxoro.pk}).json()["level"] == "region"
    assert manager.get(DEPTS, {"orgId": tree.national.pk}).json()["level"] == "region"  # respublika — viloyat ro'yxati
    assert manager.get(DEPTS, {"level": "city"}).status_code == 400
    assert manager.get(DEPTS, {"foo": 1}).status_code == 400


def test_nofaol_bolim_va_lavozim_korinmaydi(district_akm: APIClient) -> None:
    tech = dept("district", TECH)
    tech.is_active = False
    tech.save()
    guard = pos("Qorovul")
    guard.is_active = False
    guard.save()
    body = district_akm.get(DEPTS).json()
    assert TECH not in names(body["results"])
    assert all("Qorovul" not in [p["name"] for p in d["positions"]] for d in body["results"])


def test_nofaol_bolim_sektorlari_ham_korinmaydi(region_akm: APIClient) -> None:
    catalog = dept("region", CATALOG)
    catalog.is_active = False
    catalog.save()
    listed = names(region_akm.get(DEPTS).json()["results"])
    assert CATALOG not in listed and "Yig'ma elektron katalog sektori" not in listed


def test_bolimlar_royxati_hech_kimga_yopiq_emas_lekin_kirish_shart(leader: APIClient) -> None:
    assert leader.get(DEPTS).status_code == 200
    assert APIClient().get(DEPTS).status_code in (401, 403)


# ───────────── xodim: bo'lim + lavozim ─────────────


def test_bolim_va_undagi_lavozim_bilan_kiritish(district_akm: APIClient) -> None:
    tech = dept("district", TECH)
    body = create(district_akm, employee_body(pos("Qorovul"), departmentId=tech.pk))
    assert body["departmentId"] == tech.pk and body["departmentName"] == TECH
    assert body["positionName"] == "Qorovul"


def test_sektor_nomi_yoli_bilan(region_akm: APIClient) -> None:
    sector = dept("region", "Huquqiy axborotlar sektori")
    body = create(region_akm, employee_body(pos("Sektor mudiri"), departmentId=sector.pk))
    assert body["departmentName"] == f"{CATALOG} › Huquqiy axborotlar sektori"


def test_bolimda_yoq_lavozim_400(district_akm: APIClient) -> None:
    r = district_akm.post(URL, employee_body(pos("Direktor"), departmentId=dept("district", TECH).pk), format="json")
    assert r.status_code == 400 and "positionId" in r.json()["errors"]


def test_boshqa_darajadagi_bolim_400(district_akm: APIClient, region_akm: APIClient) -> None:
    r = district_akm.post(URL, employee_body(pos("Direktor"), departmentId=dept("region", ADMIN).pk), format="json")
    assert r.status_code == 400 and "departmentId" in r.json()["errors"]
    r = region_akm.post(URL, employee_body(pos("Direktor"), departmentId=dept("district", ADMIN).pk), format="json")
    assert r.status_code == 400 and "departmentId" in r.json()["errors"]


def test_yoq_va_nofaol_bolim_400(district_akm: APIClient) -> None:
    r = district_akm.post(URL, employee_body(pos("Qorovul"), departmentId=999999), format="json")
    assert r.status_code == 400 and "departmentId" in r.json()["errors"]
    tech = dept("district", TECH)
    tech.is_active = False
    tech.save()
    r = district_akm.post(URL, employee_body(pos("Qorovul"), departmentId=tech.pk), format="json")
    assert r.status_code == 400 and "departmentId" in r.json()["errors"]


def test_boshqaruvchi_tanlagan_tashkilot_darajasi_boyicha(manager: APIClient, tree: Tree) -> None:
    tech = dept("district", TECH)
    assert create(manager, employee_body(pos("Qorovul"), orgId=tree.olot.pk, departmentId=tech.pk))["departmentId"] == tech.pk
    r = manager.post(URL, employee_body(pos("Qorovul"), orgId=tree.buxoro.pk, departmentId=tech.pk), format="json")
    assert r.status_code == 400 and "departmentId" in r.json()["errors"]


def test_boshqa_lavozim_bolimga_ham_qoshiladi(district_akm: APIClient, chust_akm: APIClient) -> None:
    tech = dept("district", TECH)
    first = create(district_akm, employee_body(departmentId=tech.pk, positionName="Liftchi"))
    position = Position.objects.get(pk=first["positionId"])
    assert DepartmentPosition.objects.filter(department=tech, position=position).exists()
    listed = next(d for d in chust_akm.get(DEPTS).json()["results"] if d["id"] == tech.pk)
    assert "Liftchi" in [p["name"] for p in listed["positions"]]
    # ikkinchi marta — takroriy bog'lanish yo'q
    create(chust_akm, employee_body(departmentId=tech.pk, positionName="LIFTCHI"))
    assert DepartmentPosition.objects.filter(department=tech, position=position).count() == 1
    assert AuditLog.objects.filter(action="staff.department_position_add").count() == 1


def test_boshqa_nomi_bor_lavozim_bolimga_bog_lanadi(district_akm: APIClient) -> None:
    tech = dept("district", TECH)
    body = create(district_akm, employee_body(departmentId=tech.pk, positionName="kutubxonachi"))
    assert body["positionId"] == pos("Kutubxonachi").pk
    assert DepartmentPosition.objects.filter(department=tech, position=pos("Kutubxonachi")).exists()


def test_bolimsiz_kiritish_eski_yozuvlar_uchun_ruxsat(district_akm: APIClient, librarian: Position) -> None:
    body = create(district_akm, employee_body(librarian))
    assert body["departmentId"] is None and body["departmentName"] is None


# ───────────── tahrirlash ─────────────


def _patch(client: APIClient, employee: dict[str, Any], **changes: Any) -> Any:
    return client.patch(f"{URL}/{employee['id']}", {"version": employee["version"], **changes}, format="json")


def test_bolimni_ozgartirish_juftlik_tekshiriladi(district_akm: APIClient) -> None:
    worker = create(district_akm, employee_body(pos("Qorovul"), departmentId=dept("district", TECH).pk))
    admin = dept("district", ADMIN)
    r = _patch(district_akm, worker, departmentId=admin.pk)  # Qorovul ma'muriy bo'limda yo'q
    assert r.status_code == 400 and "positionId" in r.json()["errors"]
    r = _patch(district_akm, worker, departmentId=admin.pk, positionId=pos("Bosh hisobchi").pk)
    assert r.status_code == 200, r.content
    assert r.json()["departmentId"] == admin.pk and r.json()["isManagement"] is True
    log = AuditLog.objects.filter(action="staff.employee_update").latest("id")
    assert "departmentId" in log.after and "positionId" in log.after


def test_eski_bolimsiz_yozuvga_bolim_berish(district_akm: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    # boshqa maydon o'zgarsa — eski juftlik tekshirilmaydi
    r = _patch(district_akm, worker, phone="+998 90 000 00 00")
    assert r.status_code == 200
    worker = r.json()
    r = _patch(district_akm, worker, departmentId=dept("district", TECH).pk, positionId=pos("Qorovul").pk)
    assert r.status_code == 200 and r.json()["departmentName"] == TECH


def test_bolimni_olib_tashlash_null(district_akm: APIClient) -> None:
    worker = create(district_akm, employee_body(pos("Qorovul"), departmentId=dept("district", TECH).pk))
    r = _patch(district_akm, worker, departmentId=None)
    assert r.status_code == 200 and r.json()["departmentId"] is None


def test_bolim_nofaol_bolsa_ham_ozgarmagan_xodim_tahrirlanadi(district_akm: APIClient) -> None:
    tech = dept("district", TECH)
    worker = create(district_akm, employee_body(pos("Qorovul"), departmentId=tech.pk))
    tech.is_active = False
    tech.save()
    r = _patch(district_akm, worker, departmentId=tech.pk, fullName="Yangi Ism")
    assert r.status_code == 200, r.content


# ───────────── filtr, statistika, eksport ─────────────


def test_filtr_statistika_eksport(district_akm: APIClient, librarian: Position) -> None:
    tech = dept("district", TECH)
    create(district_akm, employee_body(pos("Qorovul"), departmentId=tech.pk, fullName="Qorovul A"))
    create(district_akm, employee_body(pos("Elektrik"), departmentId=tech.pk, fullName="Elektrik B"))
    create(district_akm, employee_body(librarian, fullName="Bo'limsiz C"))

    listed = district_akm.get(URL, {"departmentId": tech.pk}).json()
    assert listed["count"] == 2

    stats = district_akm.get("/api/staff/stats").json()
    assert stats["departments"] == [
        {"departmentId": tech.pk, "name": TECH, "count": 2},
        {"departmentId": None, "name": None, "count": 1},
    ]
    assert next(d for d in district_akm.get(DEPTS).json()["results"] if d["id"] == tech.pk)["employees"] == 2

    r = district_akm.get(f"{URL}/export")
    sheet = load_workbook(io.BytesIO(r.content)).active
    header = [c.value for c in sheet[1]]
    column = header.index("Bo'limi")
    values = {sheet.cell(row=i, column=column + 1).value for i in range(2, sheet.max_row + 1)}
    assert TECH in values
