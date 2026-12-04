"""Fayllar: `POST /api/submissions/<id>/attachments`, `GET …/attachments/<fayl id>/download`, `DELETE …/attachments/<fayl id>`.

Spetsifikatsiya: docs/submissions-spec.md — 4.6 (yuklash: hajm, kengaytma, mazmun, 30 ta chegara, `rowCode`; `name` / `mime` /
`size`; yuklab olish sarlavhalari va qamrovi; yumshoq o'chirish; saqlash joyi), 2.5 (fayl obyekti; `removed_at`), 2.1 (fayl
`version` ni oshirmaydi), 14-bo'lim (2- va 4-qarorlar), 11-bo'lim (audit).

Egalik va rollar bo'yicha rad etishlar — `test_permissions_and_audit.py` da; begona fayl — `test_read_and_scope.py` da.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from rest_framework.test import APIClient

from .utils import (
    ATTACHMENT_KEYS,
    EDITABLE,
    JPEG,
    MISSING_ID,
    NOT_EDITABLE,
    OLE,
    PDF,
    PNG,
    STATUSES,
    SUBMISSION_TYPE,
    ZIP,
    World,
    assert_error,
    attach,
    audit_actions,
    body_of,
    clean_values,
    counts,
    database_state,
    delete_attachment,
    download,
    dynamic_form,
    extra_row,
    fetch,
    fill_and_submit,
    force,
    only,
    open_campaign,
    person,
    post_attachment,
    save,
    stored,
    sub_id,
    submission_audit,
    upload_file,
    url_of,
)

pytestmark = pytest.mark.django_db

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
#: ruxsat etilgan kengaytma → (to'g'ri mazmun, kutilgan `mime`)
ALLOWED = {
    "pdf": (PDF, "application/pdf"),
    "png": (PNG, "image/png"),
    "jpg": (JPEG, "image/jpeg"),
    "jpeg": (JPEG, "image/jpeg"),
    "docx": (ZIP, DOCX_MIME),
    "xlsx": (ZIP, XLSX_MIME),
    "doc": (OLE, "application/msword"),
    "xls": (OLE, "application/vnd.ms-excel"),
}


def attachment_row(pk: int) -> Any:
    from apps.submissions.models import Attachment

    return Attachment.objects.get(pk=pk)


def names(body: dict[str, Any]) -> list[str]:
    return [item["name"] for item in body["attachments"]]


# ───────────── yuklash: muvaffaqiyat ─────────────


def test_fayl_yuklanadi(district_akm: APIClient, own: int) -> None:
    r = post_attachment(district_akm, own, "dalil.pdf", PDF)
    assert r.status_code == 201, r.content
    body = r.json()
    assert set(body) == ATTACHMENT_KEYS
    assert (body["name"], body["size"], body["mime"]) == ("dalil.pdf", len(PDF), "application/pdf")
    assert body["rowCode"] is None  # butun hisobotga
    assert body["uploadedBy"] == person("kosonsoy")
    assert body["uploadedAt"].endswith("+05:00")
    assert body["url"] == f"/api/submissions/{own}/attachments/{body['id']}/download"
    assert fetch(district_akm, own)["attachments"] == [body]


def test_row_code_bilan_fayl_qatorga_biriktiriladi(district_akm: APIClient, own: int) -> None:
    assert attach(district_akm, own, row_code="2")["rowCode"] == "2"
    assert attach(district_akm, own, row_code="1.1")["rowCode"] == "1.1"
    assert [item["rowCode"] for item in fetch(district_akm, own)["attachments"]] == ["2", "1.1"]


def test_dinamik_qatorga_fayl(manager: APIClient, district_akm: APIClient, world: World) -> None:
    template = dynamic_form()
    campaign = open_campaign(manager, [template], period="2026-Q1", audience=only(world.tree.kosonsoy))
    pk = sub_id(campaign, world.tree.kosonsoy, template)
    assert "rowCode" in assert_error(post_attachment(district_akm, pk, row_code="1.d1"), 400, "validation_error")["errors"]
    save(district_akm, pk, {}, dynamicRows={"1": [extra_row()]})
    assert attach(district_akm, pk, row_code="1.d1")["rowCode"] == "1.d1"


@pytest.mark.parametrize("extension", sorted(ALLOWED))
def test_ruxsat_etilgan_kengaytmalar_va_mime_kengaytmadan(district_akm: APIClient, own: int, extension: str) -> None:
    content, mime = ALLOWED[extension]
    # mijoz yuborgan tur ishonchsiz — ataylab noto'g'ri tur bilan
    r = post_attachment(district_akm, own, f"hujjat.{extension}", content, content_type="text/html")
    assert r.status_code == 201, r.content
    body = r.json()
    assert (body["name"], body["mime"], body["size"]) == (f"hujjat.{extension}", mime, len(content))
    assert attachment_row(body["id"]).mime == mime


def test_fayllar_yozilish_tartibida(district_akm: APIClient, own: int) -> None:
    for name in ("uchinchi.pdf", "birinchi.pdf", "ikkinchi.pdf"):
        attach(district_akm, own, name)
    assert names(fetch(district_akm, own)) == ["uchinchi.pdf", "birinchi.pdf", "ikkinchi.pdf"]


def test_bir_xil_nomli_fayllar_alohida_saqlanadi(district_akm: APIClient, own: int) -> None:
    first = attach(district_akm, own, "dalil.pdf", PDF + b"birinchi")
    second = attach(district_akm, own, "dalil.pdf", PDF + b"ikkinchi nusxa")
    assert first["id"] != second["id"]
    assert body_of(download(district_akm, own, first["id"])) == PDF + b"birinchi"
    assert body_of(download(district_akm, own, second["id"])) == PDF + b"ikkinchi nusxa"
    assert attachment_row(first["id"]).file.name != attachment_row(second["id"]).file.name


def test_fayl_version_ni_oshirmaydi_va_holatni_ozgartirmaydi(district_akm: APIClient, own: int) -> None:
    attach(district_akm, own)
    body = fetch(district_akm, own)
    assert (body["status"], body["version"], body["history"], body["attachmentCount"]) == ("not_started", 1, [], 1)
    assert save(district_akm, own, clean_values())["version"] == 2


@pytest.mark.parametrize("status", EDITABLE)
def test_tahrir_holatlarida_yuklash_mumkin(district_akm: APIClient, own: int, status: str) -> None:
    force(own, status)
    assert attach(district_akm, own)["name"] == "dalil.pdf"
    assert stored(own)["status"] == status


def test_uzun_fayl_nomi_200_belgidan_oshmaydi(district_akm: APIClient, own: int) -> None:
    """`name` ≤ 200 belgi: uzunroq nom qisqartiriladi (yoki rad etiladi) — hech qachon butunligicha saqlanmaydi."""
    r = post_attachment(district_akm, own, "d" * 230 + ".pdf", PDF)
    assert r.status_code in (201, 400), r.content
    if r.status_code == 201:
        assert len(r.json()["name"]) <= 200
    else:
        assert "file" in r.json()["errors"]
    assert len(attach(district_akm, own, "d" * 196 + ".pdf")["name"]) == 200


# ───────────── saqlash joyi ─────────────


def test_fayl_media_root_ostida_tasodifiy_nom_bilan_saqlanadi(
    district_akm: APIClient, world: World, campaign: dict[str, Any], own: int, media_root: Path
) -> None:
    """Yo'l: `submissions/<e'lon id>/<tashkilot id>/<hisobot id>/<tasodifiy nom>.<kengaytma>`; bazada faqat havola."""
    body = attach(district_akm, own, "yillik-dalil.pdf", PDF + b"mazmun")
    record = attachment_row(body["id"])
    relative = record.file.name.replace("\\", "/")
    assert re.fullmatch(rf"submissions/{campaign['id']}/{world.tree.kosonsoy.pk}/{own}/[^/]+\.pdf", relative), relative
    assert "yillik-dalil" not in relative  # asl nom yo'lda ishlatilmaydi
    on_disk = media_root / relative
    assert on_disk.is_file()
    assert on_disk.read_bytes() == PDF + b"mazmun"
    assert (record.name, record.size, record.row_code or None, record.uploaded_by.login) == (
        "yillik-dalil.pdf",
        len(PDF) + 6,
        None,
        "kosonsoy",
    )


def test_fayllar_statik_media_yoli_orqali_tarqatilmaydi(
    district_akm: APIClient, anonymous: APIClient, manager: APIClient, own: int
) -> None:
    body = attach(district_akm, own)
    relative = attachment_row(body["id"]).file.name.replace("\\", "/")
    for client in (anonymous, district_akm, manager):
        for path in (f"/media/{relative}", f"/{relative}", f"/api/media/{relative}"):
            assert client.get(path).status_code == 404, path


# ───────────── yuklash: holat ─────────────


@pytest.mark.parametrize("status", NOT_EDITABLE)
def test_tahrir_holatida_bolmagan_hisobotga_fayl_yuklanmaydi(district_akm: APIClient, own: int, status: str) -> None:
    force(own, status)
    before = database_state()
    assert_error(post_attachment(district_akm, own), 409, "invalid_state")
    assert database_state() == before


def test_tartib_holat_tanadan_oldin(district_akm: APIClient, own: int) -> None:
    force(own, "submitted")
    assert_error(post_attachment(district_akm, own, "virus.exe", b"MZ", row_code="404"), 409, "invalid_state")


# ───────────── yuklash: fayl tekshiruvi ─────────────


def test_fayl_majburiy(district_akm: APIClient, own: int) -> None:
    before = database_state()
    body = assert_error(district_akm.post(url_of(own, "attachments"), {"rowCode": "2"}, format="multipart"), 400, "validation_error")
    assert "file" in body["errors"]
    body = assert_error(
        district_akm.post(url_of(own, "attachments"), {"file": "matn, fayl emas"}, format="multipart"), 400, "validation_error"
    )
    assert "file" in body["errors"]
    assert database_state() == before


def test_bosh_fayl_rad_etiladi(district_akm: APIClient, own: int) -> None:
    before = database_state()
    body = assert_error(post_attachment(district_akm, own, "bosh.pdf", b""), 400, "validation_error")
    assert "file" in body["errors"]
    assert database_state() == before


def test_hajm_chegarasi_sozlamadan(district_akm: APIClient, own: int, settings: Any) -> None:
    """Chegara — `AKM_ATTACHMENT_MAX_BYTES`: aynan chegaradagi fayl o'tadi, bir bayt kattasi — yo'q."""
    settings.AKM_ATTACHMENT_MAX_BYTES = 2048
    exact = PDF + b"0" * (2048 - len(PDF))
    assert attach(district_akm, own, "chegarada.pdf", exact)["size"] == 2048

    before = database_state()
    body = assert_error(post_attachment(district_akm, own, "katta.pdf", exact + b"0"), 400, "validation_error")
    assert "file" in body["errors"]
    assert database_state() == before


def test_standart_hajm_chegarasi_10_mb(district_akm: APIClient, own: int) -> None:
    """10 MB dan katta fayl rad etiladi; 10 MB dan kichigi — qabul qilinadi."""
    mebibyte = 1024 * 1024
    before = database_state()
    too_big = PDF + b"0" * (10 * mebibyte + 1 - len(PDF))
    body = assert_error(post_attachment(district_akm, own, "juda-katta.pdf", too_big), 400, "validation_error")
    assert "file" in body["errors"]
    assert database_state() == before

    almost = PDF + b"0" * (9_900_000 - len(PDF))
    assert attach(district_akm, own, "katta.pdf", almost)["size"] == 9_900_000


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("dastur.exe", b"MZ\x90\x00" + b"\x00" * 32),
        ("matn.txt", b"oddiy matn"),
        ("arxiv.zip", ZIP),
        ("rasm.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"),
        ("sahifa.html", b"<html><script>alert(1)</script></html>"),
        ("rasm.gif", b"GIF89a" + b"\x00" * 16),
        ("jadval.csv", b"a;b\n1;2\n"),
        ("kengaytmasiz", PDF),
        ("dalil.pdf.exe", PDF),
        (".pdf", PDF),
    ],
    ids=["exe", "txt", "zip", "svg", "html", "gif", "csv", "kengaytmasiz", "ikki-kengaytma", "faqat-kengaytma"],
)
def test_ruxsat_etilmagan_kengaytma_rad_etiladi(district_akm: APIClient, own: int, name: str, content: bytes) -> None:
    before = database_state()
    r = post_attachment(district_akm, own, name, content)
    if name == ".pdf" and r.status_code == 201:
        return  # nomi faqat kengaytmadan iborat PDF — haqiqiy PDF, qabul qilinishi ham mumkin
    body = assert_error(r, 400, "validation_error")
    assert "file" in body["errors"]
    assert database_state() == before


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("soxta.pdf", PNG),
        ("soxta.pdf", b"<html>bu PDF emas</html>"),
        ("soxta.pdf", b"MZ\x90\x00 bajariladigan fayl"),
        ("soxta.png", PDF),
        ("soxta.png", JPEG),
        ("soxta.jpg", PNG),
        ("soxta.jpeg", b"oddiy matn"),
        ("soxta.docx", OLE),
        ("soxta.docx", PDF),
        ("soxta.xlsx", b"a;b\n1;2\n"),
        ("soxta.doc", ZIP),
        ("soxta.xls", PDF),
    ],
    ids=[
        "pdf-png",
        "pdf-html",
        "pdf-exe",
        "png-pdf",
        "png-jpeg",
        "jpg-png",
        "jpeg-matn",
        "docx-ole",
        "docx-pdf",
        "xlsx-csv",
        "doc-zip",
        "xls-pdf",
    ],
)
def test_mazmuni_kengaytmasiga_mos_bolmagan_fayl_rad_etiladi(district_akm: APIClient, own: int, name: str, content: bytes) -> None:
    """Fayl boshi tekshiriladi: PDF `%PDF`, PNG, JPEG, `docx` / `xlsx` — ZIP, `doc` / `xls` — OLE."""
    before = database_state()
    body = assert_error(post_attachment(district_akm, own, name, content), 400, "validation_error")
    assert "file" in body["errors"]
    assert database_state() == before


def test_mijoz_yuborgan_tur_mazmunni_oqlamaydi(district_akm: APIClient, own: int) -> None:
    r = post_attachment(district_akm, own, "skript.html", PDF, content_type="application/pdf")
    assert "file" in assert_error(r, 400, "validation_error")["errors"]
    r = post_attachment(district_akm, own, "soxta.pdf", b"<script>alert(1)</script>", content_type="application/pdf")
    assert "file" in assert_error(r, 400, "validation_error")["errors"]


def test_notogri_row_code_400(district_akm: APIClient, own: int) -> None:
    before = database_state()
    for row_code in ("404", "1.3", "a", "2/a"):
        body = assert_error(post_attachment(district_akm, own, row_code=row_code), 400, "validation_error")
        assert "rowCode" in body["errors"], row_code
    assert database_state() == before


def test_hisobotda_30_tadan_ortiq_fayl_bolmaydi(district_akm: APIClient, own: int) -> None:
    for index in range(30):
        attach(district_akm, own, f"dalil-{index:02d}.pdf")
    before = database_state()
    body = assert_error(post_attachment(district_akm, own, "ortiqcha.pdf"), 400, "validation_error")
    assert "file" in body["errors"]
    assert database_state() == before
    assert fetch(district_akm, own)["attachmentCount"] == 30


def test_30_ta_chegarasi_olib_tashlangan_fayllarni_hisoblamaydi(district_akm: APIClient, own: int) -> None:
    """Talqin: «hisobotda 30 ta fayl bor» — ro'yxatdagi (olib tashlanmagan) fayllar; o'chirilgani o'rniga yangisini yuklash mumkin."""
    created = [attach(district_akm, own, f"dalil-{index:02d}.pdf") for index in range(30)]
    assert delete_attachment(district_akm, own, created[0]["id"]).status_code == 204
    assert attach(district_akm, own, "ornidagi.pdf")["name"] == "ornidagi.pdf"
    assert fetch(district_akm, own)["attachmentCount"] == 30
    assert_error(post_attachment(district_akm, own, "ortiqcha.pdf"), 400, "validation_error")


def test_30_ta_chegarasi_har_bir_hisobot_uchun_alohida(district_akm: APIClient, region_akm: APIClient, own: int, region_sub: int) -> None:
    for index in range(30):
        attach(district_akm, own, f"dalil-{index:02d}.pdf")
    assert attach(region_akm, region_sub)["name"] == "dalil.pdf"


# ───────────── yuklash: audit ─────────────


def test_yuklash_auditi(district_akm: APIClient, own: int) -> None:
    attach(district_akm, own, row_code="2")
    (entry,) = submission_audit(own)
    assert entry.action == "submission.attachment_add"
    assert (entry.object_type, entry.object_id) == (SUBMISSION_TYPE, str(own))
    assert (entry.actor.login, entry.role) == ("kosonsoy", "akm")


def test_rad_etilgan_yuklash_audit_va_fayl_qoldirmaydi(district_akm: APIClient, own: int, media_root: Path) -> None:
    assert_error(post_attachment(district_akm, own, "dastur.exe", b"MZ"), 400, "validation_error")
    assert_error(post_attachment(district_akm, own, "soxta.pdf", PNG), 400, "validation_error")
    assert_error(post_attachment(district_akm, own, row_code="404"), 400, "validation_error")
    assert audit_actions() == []
    assert counts()["attachments"] == 0
    assert [path for path in media_root.rglob("*") if path.is_file()] == []


# ───────────── yuklab olish ─────────────


def test_yuklab_olish_mazmun_va_sarlavhalar(district_akm: APIClient, own: int) -> None:
    content = PDF + b"hisobot dalili"
    created = attach(district_akm, own, "dalil-2026.pdf", content)
    r = district_akm.get(created["url"])
    assert r.status_code == 200
    assert body_of(r) == content
    assert r["Content-Type"] == "application/pdf"
    disposition = r["Content-Disposition"]
    assert disposition.startswith("attachment")
    assert "dalil-2026.pdf" in disposition
    assert r["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("extension", ["png", "docx", "xls"])
def test_yuklab_olishda_content_type_saqlangan_mime(district_akm: APIClient, own: int, extension: str) -> None:
    content, mime = ALLOWED[extension]
    created = attach(district_akm, own, f"hujjat.{extension}", content)
    r = download(district_akm, own, created["id"])
    assert r.status_code == 200
    assert r["Content-Type"] == mime
    assert r["Content-Disposition"].startswith("attachment")
    assert r["X-Content-Type-Options"] == "nosniff"
    assert body_of(r) == content


def test_ozbekcha_nomli_fayl_ham_attachment_sifatida(district_akm: APIClient, own: int) -> None:
    created = attach(district_akm, own, "Yillik hisobot — dalil (o'zgartirilgan).pdf")
    assert created["name"] == "Yillik hisobot — dalil (o'zgartirilgan).pdf"
    r = download(district_akm, own, created["id"])
    assert r.status_code == 200
    assert r["Content-Disposition"].startswith("attachment")
    assert body_of(r) == PDF


def test_qamrovdagi_barcha_rollar_yuklab_oladi(
    manager: APIClient, leader: APIClient, region_akm: APIClient, district_akm: APIClient, own: int
) -> None:
    created = attach(district_akm, own)
    before = database_state()
    for client in (district_akm, region_akm, manager, leader):
        r = download(client, own, created["id"])
        assert r.status_code == 200
        assert body_of(r) == PDF
    assert database_state() == before  # o'qish — audit yozilmaydi


@pytest.mark.parametrize("status", STATUSES)
def test_istalgan_holatda_yuklab_olish_mumkin(manager: APIClient, district_akm: APIClient, own: int, status: str) -> None:
    created = attach(district_akm, own)
    force(own, status)
    for client in (district_akm, manager):
        assert download(client, own, created["id"]).status_code == 200


def test_qamrovdan_tashqarida_yuklab_olish_404(
    neighbour_akm: APIClient, other_region_akm: APIClient, orgless_akm: APIClient, district_akm: APIClient, own: int
) -> None:
    created = attach(district_akm, own)
    for client in (neighbour_akm, other_region_akm, orgless_akm):
        assert_error(download(client, own, created["id"]), 404, "not_found")


def test_kirmagan_mijoz_yuklab_ololmaydi_401(anonymous: APIClient, district_akm: APIClient, own: int) -> None:
    created = attach(district_akm, own)
    assert_error(anonymous.get(created["url"]), 401, "not_authenticated")


def test_boshqa_hisobotga_tegishli_fayl_404(
    manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, own: int, chust_sub: int
) -> None:
    mine = attach(district_akm, own)
    theirs = attach(neighbour_akm, chust_sub)
    assert_error(download(manager, own, theirs["id"]), 404, "not_found")
    assert_error(download(manager, chust_sub, mine["id"]), 404, "not_found")
    assert_error(download(manager, own, MISSING_ID), 404, "not_found")
    assert_error(download(manager, MISSING_ID, mine["id"]), 404, "not_found")
    assert download(manager, own, mine["id"]).status_code == 200


# ───────────── o'chirish (yumshoq) ─────────────


def test_fayl_ochiriladi_204(district_akm: APIClient, own: int) -> None:
    first = attach(district_akm, own, "bir.pdf")
    second = attach(district_akm, own, "ikki.pdf")
    r = delete_attachment(district_akm, own, first["id"])
    assert r.status_code == 204
    assert r.content == b""
    body = fetch(district_akm, own)
    assert body["attachments"] == [second]
    assert body["attachmentCount"] == 1


def test_ochirilgan_fayl_bazada_va_diskda_qoladi(district_akm: APIClient, own: int, media_root: Path) -> None:
    """14-bo'lim 4-qaror: yozuv `removed_at` bilan belgilanadi — bazadan ham, diskdan ham o'chmaydi."""
    created = attach(district_akm, own)
    relative = attachment_row(created["id"]).file.name
    assert delete_attachment(district_akm, own, created["id"]).status_code == 204

    record = attachment_row(created["id"])
    assert record.removed_at is not None
    assert record.removed_by.login == "kosonsoy"
    assert (record.name, record.size) == ("dalil.pdf", len(PDF))
    assert counts()["attachments"] == 1
    assert (media_root / relative).is_file()


def test_ochirilgan_faylni_yuklab_olish_404(manager: APIClient, district_akm: APIClient, own: int) -> None:
    created = attach(district_akm, own)
    delete_attachment(district_akm, own, created["id"])
    for client in (district_akm, manager):
        assert_error(download(client, own, created["id"]), 404, "not_found")


def test_ochirilgan_faylni_qayta_ochirish_404(district_akm: APIClient, own: int) -> None:
    created = attach(district_akm, own)
    assert delete_attachment(district_akm, own, created["id"]).status_code == 204
    removed_at = attachment_row(created["id"]).removed_at
    before = database_state()
    assert_error(delete_attachment(district_akm, own, created["id"]), 404, "not_found")
    assert database_state() == before
    assert attachment_row(created["id"]).removed_at == removed_at


@pytest.mark.parametrize("status", EDITABLE)
def test_tahrir_holatlarida_ochirish_mumkin(district_akm: APIClient, own: int, status: str) -> None:
    created = attach(district_akm, own)
    force(own, status)
    assert delete_attachment(district_akm, own, created["id"]).status_code == 204


@pytest.mark.parametrize("status", NOT_EDITABLE)
def test_tahrir_holatidan_tashqarida_ochirib_bolmaydi(district_akm: APIClient, own: int, status: str) -> None:
    created = attach(district_akm, own)
    force(own, status)
    before = database_state()
    body = assert_error(delete_attachment(district_akm, own, created["id"]), 409, "invalid_state")
    if status != "missed":
        assert "Yuborilgan hisobotdan faylni o'chirib bo'lmaydi" in body["detail"]
    assert database_state() == before
    assert download(district_akm, own, created["id"]).status_code == 200


def test_yuborilgan_hisobot_fayli_ochirilmaydi(district_akm: APIClient, own: int) -> None:
    created = attach(district_akm, own, row_code="2")
    submitted = fill_and_submit(district_akm, own)
    assert submitted["attachments"] == [created]
    body = assert_error(delete_attachment(district_akm, own, created["id"]), 409, "invalid_state")
    assert "Yuborilgan hisobotdan faylni o'chirib bo'lmaydi" in body["detail"]
    assert fetch(district_akm, own)["attachments"] == [created]


def test_mavjud_bolmagan_yoki_begona_faylni_ochirish_404(
    district_akm: APIClient, neighbour_akm: APIClient, own: int, chust_sub: int
) -> None:
    theirs = attach(neighbour_akm, chust_sub)
    before = database_state()
    assert_error(delete_attachment(district_akm, own, MISSING_ID), 404, "not_found")
    assert_error(delete_attachment(district_akm, own, theirs["id"]), 404, "not_found")
    assert database_state() == before
    assert attachment_row(theirs["id"]).removed_at is None


def test_ochirish_version_ni_oshirmaydi(district_akm: APIClient, own: int) -> None:
    saved = save(district_akm, own, clean_values())
    created = attach(district_akm, own)
    delete_attachment(district_akm, own, created["id"])
    assert fetch(district_akm, own)["version"] == saved["version"]


def test_ochirish_auditi(district_akm: APIClient, own: int) -> None:
    created = attach(district_akm, own)
    delete_attachment(district_akm, own, created["id"])
    assert audit_actions(own) == ["submission.attachment_add", "submission.attachment_remove"]
    entry = submission_audit(own)[-1]
    assert (entry.object_type, entry.object_id) == (SUBMISSION_TYPE, str(own))
    assert (entry.actor.login, entry.role) == ("kosonsoy", "akm")


def test_rad_etilgan_ochirish_audit_qoldirmaydi(district_akm: APIClient, own: int) -> None:
    created = attach(district_akm, own)
    assert_error(delete_attachment(district_akm, own, MISSING_ID), 404, "not_found")
    force(own, "submitted")
    assert_error(delete_attachment(district_akm, own, created["id"]), 409, "invalid_state")
    assert audit_actions(own) == ["submission.attachment_add"]


def test_upload_file_yordamchisi_standart_pdf() -> None:
    """Yordamchining o'zi: standart fayl — spetsifikatsiyadagi `%PDF` bilan boshlanadigan PDF."""
    file = upload_file()
    assert (file.name, file.content_type) == ("dalil.pdf", "application/pdf")
    assert file.read().startswith(b"%PDF")


def _office_zip(entries: list[str]) -> bytes:
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for entry in entries:
            archive.writestr(entry, "x")
    return buffer.getvalue()


def test_haqiqiy_docx_xlsx_qabul_qilinadi(district_akm: APIClient, own: int) -> None:
    assert attach(district_akm, own, "hujjat.docx", _office_zip(["[Content_Types].xml", "word/document.xml"]))["size"] > 0
    assert attach(district_akm, own, "jadval.xlsx", _office_zip(["[Content_Types].xml", "xl/workbook.xml"]))["size"] > 0


@pytest.mark.parametrize(
    ("name", "entries"),
    [
        ("makros.docx", ["[Content_Types].xml", "word/document.xml", "word/vbaProject.bin"]),
        ("ichida-exe.xlsx", ["[Content_Types].xml", "xl/workbook.xml", "xl/media/dastur.exe"]),
        ("ichida-skript.docx", ["[Content_Types].xml", "word/document.xml", "word/run.ps1"]),
        ("oddiy-arxiv.docx", ["rasm.png", "matn.txt"]),
        ("xlsx-emas.xlsx", ["[Content_Types].xml", "word/document.xml"]),
    ],
    ids=["docx-makros", "xlsx-exe", "docx-ps1", "docx-arxiv", "xlsx-docx-tuzilmasi"],
)
def test_office_arxiv_ichida_bajariladigan_yoki_begona_mazmun_rad_etiladi(
    district_akm: APIClient, own: int, name: str, entries: list[str]
) -> None:
    """docx / xlsx — ZIP: ichida dastur, skript yoki makros bo'lsa, yoki Office tuzilmasi bo'lmasa — 400."""
    before = database_state()
    body = assert_error(post_attachment(district_akm, own, name, _office_zip(entries)), 400, "validation_error")
    assert "file" in body["errors"]
    assert database_state() == before


@pytest.mark.parametrize(
    "content",
    [b"\x7fELF\x02\x01\x01", b"\xcf\xfa\xed\xfe\x07\x00", b"#!/bin/sh\nrm -rf /"],
    ids=["elf", "mach-o", "shebang"],
)
def test_bajariladigan_mazmun_har_qanday_kengaytmada_rad_etiladi(district_akm: APIClient, own: int, content: bytes) -> None:
    body = assert_error(post_attachment(district_akm, own, "hujjat.pdf", content), 400, "validation_error")
    assert "Bajariladigan" in body["errors"]["file"][0]
