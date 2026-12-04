"""Hisobot fayllari: hajm, tur va mazmun tekshiruvi (docs/submissions-spec.md, 4.6).

Fayl mazmuni `MEDIA_ROOT` da (Docker'da `akm_media` volume) saqlanadi, bazada faqat havola. Tur KENGAYTMADAN aniqlanadi
(mijoz yuborgan `Content-Type` ishonchsiz) va fayl boshi shu turga mosligi tekshiriladi. Fayllar faqat qamrov tekshiruvidan
o'tadigan yuklab olish endpointi orqali beriladi — statik `/media/…` yo'li yo'q (22-invariant).
"""

from __future__ import annotations

import zipfile
from pathlib import PurePosixPath
from typing import Any

from django.conf import settings
from rest_framework import serializers

from apps.core.uploads import EXECUTABLE, MAX_NAME, ZIP_FORBIDDEN, clean_name

__all__ = ["ALLOWED", "EXECUTABLE", "MAX_NAME", "clean_name", "inspect", "max_bytes", "max_count"]

_ZIP = (b"PK\x03\x04",)
_OLE = (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",)
_JPEG = (b"\xff\xd8\xff",)

#: kengaytma → (MIME turi, fayl boshi imzolari)
ALLOWED: dict[str, tuple[str, tuple[bytes, ...]]] = {
    "pdf": ("application/pdf", (b"%PDF",)),
    "jpg": ("image/jpeg", _JPEG),
    "jpeg": ("image/jpeg", _JPEG),
    "png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    "doc": ("application/msword", _OLE),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", _ZIP),
    "xls": ("application/vnd.ms-excel", _OLE),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", _ZIP),
}
#: bajariladigan fayl imzolari va ZIP ichidagi taqiqlangan qismlar — umumiy joyda (`apps/core/uploads.py`)
_ZIP_FORBIDDEN = ZIP_FORBIDDEN
_ZIP_ROOT = {"docx": "word/", "xlsx": "xl/"}
_LEADING = b"\xef\xbb\xbf \t\r\n"


def max_bytes() -> int:
    return int(getattr(settings, "AKM_ATTACHMENT_MAX_BYTES", 10 * 1024 * 1024))


def max_count() -> int:
    return int(getattr(settings, "AKM_ATTACHMENT_MAX_COUNT", 30))


def _fail(message: str) -> serializers.ValidationError:
    return serializers.ValidationError({"file": [message]})


def inspect(upload: Any) -> tuple[str, str]:
    """Yuklangan faylni tekshiradi. Qaytaradi: (tozalangan nom, MIME turi). Xato — 400 (`errors.file`)."""
    name = clean_name(getattr(upload, "name", ""))
    extension = PurePosixPath(name).suffix.lower().lstrip(".")
    if not name or extension not in ALLOWED:
        raise _fail(f"Fayl turi ruxsat etilmagan. Mumkin: {', '.join(sorted(ALLOWED))}")
    size = int(getattr(upload, "size", 0) or 0)
    if size <= 0:
        raise _fail("Fayl bo'sh")
    limit = max_bytes()
    if size > limit:
        raise _fail(f"Fayl juda katta: ko'pi bilan {limit // (1024 * 1024)} MB")
    mime, signatures = ALLOWED[extension]
    upload.seek(0)
    head = upload.read(64)
    upload.seek(0)
    if extension == "pdf":
        head = head.lstrip(_LEADING)
    if any(head.startswith(signature) for signature in EXECUTABLE):
        raise _fail("Bajariladigan fayl (dastur, skript) biriktirib bo'lmaydi")
    if not any(head.startswith(signature) for signature in signatures):
        raise _fail(f"Fayl mazmuni «.{extension}» turiga mos emas")
    if extension in _ZIP_ROOT:
        _inspect_zip(upload, extension)
    return name, mime


def _inspect_zip(upload: Any, extension: str) -> None:
    """docx / xlsx — ZIP konteyner: ichida bajariladigan fayl yoki makros bo'lmasin, Office tuzilmasi bo'lsin.

    Fayl boshi ZIP bo'lsa-yu, arxiv o'qilmasa (buzilgan) — Office ham ochmaydi, hech narsa ishga tushmaydi; bunday faylni
    imzo tekshiruvi allaqachon o'tkazgan, shuning uchun bu yerda faqat o'qiladigan arxivlarning ichi tekshiriladi.
    """
    upload.seek(0)
    try:
        with zipfile.ZipFile(upload) as archive:
            names = archive.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return
    finally:
        upload.seek(0)
    bad = next((n for n in names if _ZIP_FORBIDDEN.search(n)), None)
    if bad is not None:
        raise _fail(f"Fayl ichida bajariladigan qism yoki makros bor ({PurePosixPath(bad).name}) — biriktirib bo'lmaydi")
    if "[Content_Types].xml" not in names or not any(n.startswith(_ZIP_ROOT[extension]) for n in names):
        raise _fail(f"Fayl mazmuni «.{extension}» turiga mos emas")
