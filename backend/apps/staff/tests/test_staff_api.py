"""Xodimlar moduli (docs/staff-spec.md): ruxsatlar, kiritish, lavozim faqat ro'yxatdan, bo'shatish, hujjatlar, shtat, statistika."""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.organizations.tests.utils import Tree
from apps.staff.models import Employee, NeverDeleted, Position

from .conftest import employee_body

pytestmark = pytest.mark.django_db

URL = "/api/staff/employees"


def url_of(pk: int, *rest: str) -> str:
    return "/".join([URL, str(pk), *rest])


def create(client: APIClient, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post(URL, body, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def patch(client: APIClient, employee: dict[str, Any], **changes: Any) -> Any:
    return client.patch(url_of(employee["id"]), {"version": employee["version"], **changes}, format="json")


def actions() -> list[str]:
    return list(AuditLog.objects.filter(action__startswith="staff.").order_by("id").values_list("action", flat=True))


def upload(client: APIClient, pk: int, name: str, content: bytes, **extra: str) -> Any:
    return client.post(url_of(pk, "documents"), {"file": SimpleUploadedFile(name, content), **extra}, format="multipart")


def zip_bytes(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


# ───────────── lavozimlar ─────────────


def test_boshlangich_lavozimlar_boshqaruv_xodimlari_bilan(district_akm: APIClient) -> None:
    rows = district_akm.get("/api/staff/positions").json()["results"]
    management = [r["name"] for r in rows if r["isManagement"]]
    # 0002 dagi 6 ta + «АКМ бўлимлари.docx» dagi 2 ta direktor o'rinbosari (0004, loyiha egasi 2026-12-07)
    initial = {
        "Direktor",
        "Direktor o'rinbosari",
        "Bosh hisobchi",
        "Yuriskonsult",
        "Komplaens nazorati bo'yicha mas'ul",
        "Kadrlar bo'yicha inspektor",
    }
    deputies = {
        "Axborot-kutubxona ishlari bo'yicha direktor o'rinbosari",
        "Axborot texnologiyalari va innovatsiyalarni joriy etish bo'yicha direktor o'rinbosari",
    }
    assert set(management) == initial | deputies and management[0] == "Direktor"
    assert "Kutubxonachi" in {r["name"] for r in rows}


def test_lavozimlarni_faqat_boshqaruvchi_boshqaradi(manager: APIClient, district_akm: APIClient, leader: APIClient) -> None:
    for client in (district_akm, leader):
        assert client.post("/api/staff/positions", {"name": "Arxivchi"}, format="json").status_code == 403
    created = manager.post("/api/staff/positions", {"name": "  Arxivchi  ", "isManagement": False}, format="json")
    assert created.status_code == 201 and created.json()["name"] == "Arxivchi"
    assert manager.post("/api/staff/positions", {"name": "arxivchi"}, format="json").status_code == 400  # takroriy (harfsiz)

    position = created.json()
    hidden = manager.patch(f"/api/staff/positions/{position['id']}", {"version": position["version"], "isActive": False}, format="json")
    assert hidden.status_code == 200 and hidden.json()["isActive"] is False
    assert "Arxivchi" not in {r["name"] for r in district_akm.get("/api/staff/positions").json()["results"]}
    assert "Arxivchi" in {r["name"] for r in manager.get("/api/staff/positions?includeInactive=true").json()["results"]}
    # nofaol lavozim yangi xodimga tanlanmaydi
    r = district_akm.post(URL, employee_body(positionId=position["id"]), format="json")
    assert r.status_code == 400 and "positionId" in r.json()["errors"]


def test_akm_yangi_lavozim_qosha_olmaydi(district_akm: APIClient) -> None:
    """Loyiha egasi (2026-12-07): «Boshqa…» yopildi — lavozim faqat ro'yxatdan tanlanadi (avval nom umumiy ro'yxatga
    qo'shilardi; endi 400 va hech narsa yaratilmaydi)."""
    before = Position.objects.count()
    r = district_akm.post(URL, employee_body(positionName="  Ma'naviyat   bo'yicha mas'ul "), format="json")
    assert r.status_code == 400 and "positionName" in r.json()["errors"]
    # ro'yxatda bor nom yozilsa ham — faqat `positionId` bilan
    r = district_akm.post(URL, employee_body(positionName="Kutubxonachi"), format="json")
    assert r.status_code == 400 and "positionName" in r.json()["errors"]
    assert Position.objects.count() == before
    assert not Employee.objects.exists()
    assert "staff.position_create" not in actions()


def test_lavozim_tanlanmasa_yoki_ikkalasi_berilsa_400(district_akm: APIClient, librarian: Position) -> None:
    r = district_akm.post(URL, employee_body(), format="json")
    assert r.status_code == 400 and "positionId" in r.json()["errors"]
    r = district_akm.post(URL, employee_body(librarian, positionName="Yangi"), format="json")
    assert r.status_code == 400 and "positionName" in r.json()["errors"]
    assert not Employee.objects.exists()


# ───────────── kiritish va ruxsatlar ─────────────


def test_akm_oz_xodimini_kiritadi_darhol_amalda(district_akm: APIClient, tree: Tree, librarian: Position) -> None:
    body = create(district_akm, employee_body(librarian, rate=0.5, phone="+998 90 123 45 67"))
    assert body["orgId"] == tree.kosonsoy.pk
    assert (body["fullName"], body["positionName"], body["rate"], body["status"], body["canEdit"]) == (
        "Karimova Dilnoza Akmalovna",
        "Kutubxonachi",
        0.5,
        "active",
        True,
    )
    assert body["skills"] == {"librarySystems": True, "excel": True, "eResources": False, "socialMedia": True}
    assert body["training"]["courseRecent"] is True
    assert body["documents"] == []
    assert actions() == ["staff.employee_create"]
    listed = district_akm.get(URL).json()
    assert listed["count"] == 1 and listed["results"][0]["id"] == body["id"]


def test_akm_boshqa_tashkilotga_kirita_olmaydi(district_akm: APIClient, tree: Tree, librarian: Position) -> None:
    assert district_akm.post(URL, employee_body(librarian, orgId=tree.chust.pk), format="json").status_code == 400  # qamrovda emas
    assert district_akm.post(URL, employee_body(librarian, orgId=tree.buxoro.pk), format="json").status_code == 400


def test_viloyat_akm_tumanlarini_koradi_lekin_ozgartira_olmaydi(
    district_akm: APIClient, region_akm: APIClient, tree: Tree, librarian: Position
) -> None:
    worker = create(district_akm, employee_body(librarian))
    seen = region_akm.get(url_of(worker["id"]))
    assert seen.status_code == 200 and seen.json()["canEdit"] is False
    assert patch(region_akm, worker, fullName="Boshqa").status_code == 403
    assert region_akm.post(URL, employee_body(librarian, orgId=tree.kosonsoy.pk), format="json").status_code == 403
    assert upload(region_akm, worker["id"], "b.pdf", b"%PDF-1.4 x").status_code == 403
    assert region_akm.put(f"/api/staff/units/{tree.kosonsoy.pk}", {"approvedUnits": 5}, format="json").status_code == 403
    # o'ziniki — mumkin
    own = create(region_akm, employee_body(librarian))
    assert own["orgId"] == tree.namangan.pk


def test_boshqa_tuman_xodimi_korinmaydi(district_akm: APIClient, chust_akm: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    assert chust_akm.get(url_of(worker["id"])).status_code == 404
    assert patch(chust_akm, worker, fullName="X").status_code == 404
    assert chust_akm.get(URL).json()["count"] == 0
    assert chust_akm.get(url_of(worker["id"], "documents", "1", "download")).status_code == 404


def test_rahbar_faqat_oqiydi(leader: APIClient, district_akm: APIClient, tree: Tree, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    assert leader.get(URL).json()["count"] == 1
    assert leader.get(url_of(worker["id"])).json()["canEdit"] is False
    assert leader.post(URL, employee_body(librarian, orgId=tree.kosonsoy.pk), format="json").status_code == 403
    assert patch(leader, worker, fullName="X").status_code == 403
    assert leader.get("/api/staff/stats").status_code == 200


def test_boshqaruvchi_tashkilotni_korsatadi_va_tahrirlaydi(
    manager: APIClient, district_akm: APIClient, tree: Tree, librarian: Position
) -> None:
    r = manager.post(URL, employee_body(librarian), format="json")
    assert r.status_code == 400 and "orgId" in r.json()["errors"]
    created = create(manager, employee_body(librarian, orgId=tree.olot.pk))
    assert created["orgId"] == tree.olot.pk
    worker = create(district_akm, employee_body(librarian))
    fixed = patch(manager, worker, fullName="Karimova Dilnoza")
    assert fixed.status_code == 200 and fixed.json()["fullName"] == "Karimova Dilnoza"


def test_xodim_ochirilmaydi(district_akm: APIClient, manager: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    for client in (district_akm, manager):
        assert client.delete(url_of(worker["id"])).status_code == 405
    with pytest.raises(NeverDeleted):
        Employee.objects.get(pk=worker["id"]).delete()
    with pytest.raises(NeverDeleted):
        Employee.objects.all().delete()


def test_tana_tekshiruvi(district_akm: APIClient, librarian: Position) -> None:
    future = (timezone.localdate().replace(year=timezone.localdate().year + 1)).isoformat()
    for over, field in (
        ({"nomalum": 1}, "nomalum"),
        ({"hiredAt": future}, "hiredAt"),
        ({"birthDate": "2020-01-01"}, "birthDate"),
        ({"hiredAt": "1985-01-01"}, "hiredAt"),  # tug'ilishidan oldin
        ({"gender": "x"}, "gender"),
        ({"rate": 3}, "rate"),
        ({"fullName": "   "}, "fullName"),
        ({"dismissedAt": "2017-01-01", "dismissalReason": "own_will"}, "dismissedAt"),  # ishga kirishidan oldin
        ({"skills": {"excel": True}}, "skills"),
    ):
        r = district_akm.post(URL, employee_body(librarian, **over), format="json")
        assert r.status_code == 400, (over, r.content)
        assert field in r.json()["errors"], (over, r.json())
    assert not Employee.objects.exists()


def test_eskirgan_versiya_409_va_tashkilot_ozgarmaydi(district_akm: APIClient, tree: Tree, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    assert patch(district_akm, worker, fullName="A").status_code == 200
    assert patch(district_akm, worker, fullName="B").status_code == 409
    fresh = district_akm.get(url_of(worker["id"])).json()
    r = patch(district_akm, fresh, orgId=tree.chust.pk)
    assert r.status_code == 400 and "orgId" in r.json()["errors"]


# ───────────── bo'shatish ─────────────


def test_boshatish_va_xatoni_tuzatish(district_akm: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    r = patch(district_akm, worker, dismissedAt="2026-01-15")
    assert r.status_code == 400 and "dismissalReason" in r.json()["errors"]

    dismissed = patch(district_akm, worker, dismissedAt="2026-01-15", dismissalReason="own_will", dismissalNote="Ariza bilan")
    assert dismissed.status_code == 200, dismissed.content
    body = dismissed.json()
    assert (body["status"], body["dismissalReason"], body["dismissalNote"]) == ("dismissed", "own_will", "Ariza bilan")
    assert district_akm.get(URL).json()["count"] == 0  # standart — ishlayotganlar
    assert district_akm.get(f"{URL}?status=dismissed").json()["count"] == 1
    assert district_akm.get(f"{URL}?status=all").json()["count"] == 1

    restored = patch(district_akm, body, dismissedAt=None)
    assert restored.status_code == 200
    assert (restored.json()["status"], restored.json()["dismissalReason"], restored.json()["dismissalNote"]) == ("active", None, "")
    assert actions() == ["staff.employee_create", "staff.employee_dismiss", "staff.employee_restore"]
    assert Employee.objects.count() == 1


def test_ozgarishsiz_patch_versiyani_oshirmaydi(district_akm: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    r = patch(district_akm, worker, fullName=worker["fullName"], positionId=librarian.pk)
    assert r.status_code == 200 and r.json()["version"] == worker["version"]
    assert actions() == ["staff.employee_create"]


# ───────────── hujjatlar ─────────────


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("buyruq.pdf", b"%PDF-1.4 buyruq"),
        ("buyruq.docx", zip_bytes({"[Content_Types].xml": b"<x/>", "word/document.xml": b"<w/>"})),
        ("rasm.jpg", b"\xff\xd8\xff\xe0 jpeg"),
        ("izoh.txt", "Buyruq № 15".encode()),
        ("jadval.ods", zip_bytes({"content.xml": b"<x/>"})),
        ("eski.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 doc"),
    ],
)
def test_istalgan_hujjat_turi_yuklanadi(district_akm: APIClient, librarian: Position, name: str, content: bytes) -> None:
    worker = create(district_akm, employee_body(librarian))
    r = upload(district_akm, worker["id"], name, content, kind="hire_order", number="15-k", issuedAt="2018-08-30")
    assert r.status_code == 201, r.content
    assert (r.json()["name"], r.json()["number"], r.json()["kind"]) == (name, "15-k", "hire_order")
    detail = district_akm.get(url_of(worker["id"])).json()
    assert [d["name"] for d in detail["documents"]] == [name]
    download = district_akm.get(url_of(worker["id"], "documents", str(r.json()["id"]), "download"))
    assert download.status_code == 200
    assert b"".join(download.streaming_content) == content
    assert download["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("dastur.exe", b"MZ\x90\x00"),
        ("buyruq.pdf", b"MZ\x90\x00 yashirin dastur"),  # kengaytma aldaydi — fayl boshi tekshiriladi
        ("skript.sh", b"echo 1"),
        ("skript.txt", b"#!/bin/sh\nrm -rf /"),
        ("makros.docm", zip_bytes({"[Content_Types].xml": b"<x/>", "word/document.xml": b"<w/>"})),
        ("arxiv.zip", zip_bytes({"ichida.exe": b"MZ"})),
        ("hujjat.docx", zip_bytes({"[Content_Types].xml": b"<x/>", "word/vbaProject.bin": b"x"})),
        ("bo'sh.pdf", b""),
    ],
)
def test_bajariladigan_fayl_yuklanmaydi(district_akm: APIClient, librarian: Position, name: str, content: bytes) -> None:
    worker = create(district_akm, employee_body(librarian))
    r = upload(district_akm, worker["id"], name, content)
    assert r.status_code == 400, r.content
    assert "file" in r.json()["errors"]
    assert district_akm.get(url_of(worker["id"])).json()["documents"] == []


def test_hujjatni_olib_tashlash_va_qamrov(district_akm: APIClient, region_akm: APIClient, leader: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    doc = upload(district_akm, worker["id"], "b.pdf", b"%PDF-1.4 x").json()
    path = url_of(worker["id"], "documents", str(doc["id"]))
    for client in (region_akm, leader):
        assert client.get(f"{path}/download").status_code == 200
        assert client.delete(path).status_code == 403
    assert district_akm.delete(path).status_code == 204
    assert district_akm.get(f"{path}/download").status_code == 404
    assert district_akm.get(url_of(worker["id"])).json()["documents"] == []
    assert "staff.document_remove" in actions()


def test_hujjat_formasida_nomalum_maydon(district_akm: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    r = upload(district_akm, worker["id"], "b.pdf", b"%PDF-1.4 x", nomalum="1")
    assert r.status_code == 400 and "nomalum" in r.json()["errors"]


# ───────────── shtat va statistika ─────────────


def test_statistika(district_akm: APIClient, manager: APIClient, tree: Tree, director: Position, librarian: Position) -> None:
    assert district_akm.put(f"/api/staff/units/{tree.kosonsoy.pk}", {"approvedUnits": 4.5}, format="json").json() == {
        "orgId": tree.kosonsoy.pk,
        "approvedUnits": 4.5,
    }
    create(district_akm, employee_body(director, fullName="Direktor A", gender="male", birthDate="1970-01-01", hiredAt="2010-01-01"))
    create(district_akm, employee_body(librarian, fullName="Kutubxonachi B", rate=0.5, birthDate="2000-06-01", hiredAt="2026-02-01",
                                       priorExperienceYears=0, training={"lastCourseAt": None, "seminars": False, "webinars": True, "certificates": False}))  # fmt: skip
    gone = create(district_akm, employee_body(librarian, fullName="Ketgan C", hiredAt="2020-01-01"))
    patch(district_akm, gone, dismissedAt="2026-03-01", dismissalReason="released")

    stats = district_akm.get("/api/staff/stats?dateFrom=2026-01-01&dateTo=2026-06-30").json()
    summary = stats["summary"]
    assert (summary["approvedUnits"], summary["activeCount"], summary["occupiedUnits"], summary["vacancy"]) == (4.5, 2, 1.5, 3)
    assert (summary["hired"], summary["dismissed"]) == (1, 1)
    assert stats["gender"] == {"male": 1, "female": 1}
    assert stats["management"] == 1
    assert stats["dismissalReasons"] == {"own_will": 0, "released": 1, "other": 0}
    assert stats["training"]["courseOverdue"] == 1 and stats["training"]["webinars"] == 1
    assert sum(stats["age"].values()) == 2 and stats["age"]["51-59"] == 1
    assert [row["orgId"] for row in stats["byOrg"]] == [tree.kosonsoy.pk]  # tuman AKM — faqat o'zi

    overview = manager.get("/api/staff/stats").json()
    by_org = {row["orgId"]: row for row in overview["byOrg"]}
    assert set(by_org) >= {o.pk for o in tree.all()}  # xodimi yo'q tashkilotlar ham ko'rinadi
    assert by_org[tree.chust.pk]["activeCount"] == 0 and by_org[tree.chust.pk]["approvedUnits"] is None
    assert by_org[tree.kosonsoy.pk]["activeCount"] == 2
    assert manager.get(f"/api/staff/stats?regionId={tree.bu.pk}").json()["summary"]["activeCount"] == 0


def test_statistika_qamrovdan_tashqari_tashkilot_404(district_akm: APIClient, tree: Tree) -> None:
    assert district_akm.get(f"/api/staff/stats?orgId={tree.chust.pk}").status_code == 404
    assert district_akm.get(f"{URL}?orgId={tree.chust.pk}").status_code == 404


def test_excel_eksport(manager: APIClient, district_akm: APIClient, librarian: Position) -> None:
    create(district_akm, employee_body(librarian))
    r = manager.get(f"{URL}/export")
    assert r.status_code == 200
    sheet = load_workbook(io.BytesIO(r.content)).active
    assert sheet.cell(row=1, column=4).value == "F.I.Sh."
    assert sheet.cell(row=2, column=4).value == "Karimova Dilnoza Akmalovna"
    assert sheet.max_row == 2
    assert "staff.export" in actions()


# ───────────── obyektivka (loyiha egasi, 2026-12-07) ─────────────


def test_obyektivka_alohida_hujjat_turi(district_akm: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    assert worker["hasObjective"] is False
    order = upload(district_akm, worker["id"], "buyruq.pdf", b"%PDF-1.4 buyruq", kind="hire_order", number="15-k")
    objective = upload(district_akm, worker["id"], "obyektivka.docx", zip_bytes({"word/document.xml": b"<w/>"}), kind="objective")
    assert order.status_code == 201 and objective.status_code == 201, objective.content
    assert objective.json()["kind"] == "objective"

    detail = district_akm.get(url_of(worker["id"])).json()
    assert sorted(d["kind"] for d in detail["documents"]) == ["hire_order", "objective"]
    assert detail["hasObjective"] is True and detail["documentCount"] == 2
    listed = district_akm.get(URL).json()["results"]
    assert [r["hasObjective"] for r in listed] == [True]

    # olib tashlansa — yana yo'q
    district_akm.delete(url_of(worker["id"], "documents", str(objective.json()["id"])))
    assert district_akm.get(url_of(worker["id"])).json()["hasObjective"] is False


def test_obyektivka_eksportda(district_akm: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    upload(district_akm, worker["id"], "obyektivka.pdf", b"%PDF-1.4 cv", kind="objective")
    sheet = load_workbook(io.BytesIO(district_akm.get(f"{URL}/export").content)).active
    header = [c.value for c in sheet[1]]
    assert sheet.cell(row=2, column=header.index("Obyektivka") + 1).value == "ha"


def test_noma_lum_hujjat_turi_400(district_akm: APIClient, librarian: Position) -> None:
    worker = create(district_akm, employee_body(librarian))
    r = upload(district_akm, worker["id"], "cv.pdf", b"%PDF-1.4 cv", kind="resume")
    assert r.status_code == 400 and "kind" in r.json()["errors"]
