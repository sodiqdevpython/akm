"""Yuklanadigan fayllar uchun umumiy xavfsizlik tekshiruvlari (barcha modullar uchun YAGONA joy).

Loyiha egasining talabi (2026-12-04): «tizim bo'ylab executable fayl yuklanmasa bo'ldi». Shu sababli:
    • fayl boshi bajariladigan dastur / skript imzosi bo'lsa — kengaytmasidan qat'i nazar rad etiladi;
    • bajariladigan yoki makrosli kengaytmalar rad etiladi;
    • ZIP konteyner (docx, xlsx, pptx, zip …) ichida bajariladigan qism yoki makros bo'lsa — rad etiladi.

Hisobot fayllari (`apps/submissions/files.py`) bundan tashqari faqat ruxsat etilgan turlarni qabul qiladi; xodim hujjatlari
(`apps/staff`) esa bajariladigan bo'lmagan istalgan turni (`inspect_any`).
"""

from __future__ import annotations

import mimetypes
import re
import zipfile
from pathlib import PurePosixPath
from typing import Any

from rest_framework import serializers

#: bajariladigan fayl boshlari — kengaytmasidan qat'i nazar har doim rad etiladi
EXECUTABLE: tuple[bytes, ...] = (
    b"MZ",  # Windows PE: .exe, .dll, .scr, .com
    b"\x7fELF",  # Linux
    b"\xfe\xed\xfa\xce",  # Mach-O (macOS)
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",  # Mach-O universal / Java class
    b"#!",  # skript
)
#: bajariladigan, skript yoki makrosli fayl kengaytmalari
FORBIDDEN_EXTENSIONS = frozenset(
    {
        "exe", "dll", "scr", "com", "bat", "cmd", "msi", "msp", "mst", "ps1", "psm1", "vbs", "vbe", "js", "jse", "mjs",
        "wsf", "wsh", "hta", "jar", "sh", "bash", "lnk", "cpl", "apk", "app", "appx", "msix", "deb", "rpm", "dmg", "pkg",
        "run", "bin", "elf", "so", "dylib", "reg", "msc", "inf", "gadget", "application", "pif", "py", "pyw", "pl", "rb",
        "php", "asp", "aspx", "jsp", "cgi", "html", "htm", "xhtml", "svg", "xht", "url", "iso", "img", "vhd", "vhdx",
        "docm", "dotm", "xlsm", "xltm", "xlam", "pptm", "potm", "ppsm", "sldm",
    }
)  # fmt: skip
#: ZIP konteyner ichida bo'lmasligi kerak bo'lgan qismlar: bajariladigan fayllar va makroslar
ZIP_FORBIDDEN = re.compile(
    r"(\.(exe|dll|scr|com|bat|cmd|msi|ps1|vbs|vbe|js|jse|wsf|hta|jar|sh|lnk|cpl|apk|app)$|vbaproject\.bin$)",
    re.IGNORECASE,
)
_ZIP_SIGNATURE = b"PK\x03\x04"
MAX_NAME = 200
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
EXECUTABLE_MESSAGE = "Bajariladigan fayl (dastur, skript) biriktirib bo'lmaydi"


def fail(message: str) -> serializers.ValidationError:
    return serializers.ValidationError({"file": [message]})


def clean_name(raw: Any) -> str:
    """Asl fayl nomi: yo'l qismlarisiz, boshqaruv belgilarisiz, ≤ 200 belgi (kengaytma saqlanadi)."""
    name = PurePosixPath(str(raw or "").replace("\\", "/")).name
    name = _CONTROL.sub("", name).strip()
    if len(name) > MAX_NAME:
        suffix = PurePosixPath(name).suffix[:20]
        name = name[: MAX_NAME - len(suffix)] + suffix
    return name


def extension_of(name: str) -> str:
    return PurePosixPath(name).suffix.lower().lstrip(".")


def is_executable_head(head: bytes) -> bool:
    return any(head.lstrip(b"\xef\xbb\xbf").startswith(signature) for signature in EXECUTABLE)


def zip_forbidden_member(upload: Any) -> str | None:
    """ZIP arxiv ichidagi taqiqlangan qism nomi (bo'lmasa — None). Arxiv o'qilmasa — None (hech narsa ishga tushmaydi)."""
    upload.seek(0)
    try:
        with zipfile.ZipFile(upload) as archive:
            names = archive.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return None
    finally:
        upload.seek(0)
    return next((n for n in names if ZIP_FORBIDDEN.search(n) or extension_of(n) in FORBIDDEN_EXTENSIONS), None)


def inspect_any(upload: Any, *, max_bytes: int) -> tuple[str, str]:
    """Istalgan turdagi hujjat (Word, Excel, PDF, rasm, arxiv …) — faqat bajariladigan bo'lmasa.

    Qaytaradi: (tozalangan nom, MIME turi). Xato — 400 (`errors.file`)."""
    name = clean_name(getattr(upload, "name", ""))
    if not name:
        raise fail("Fayl nomi bo'sh")
    extension = extension_of(name)
    if extension in FORBIDDEN_EXTENSIONS:
        raise fail(f"«.{extension}» turidagi fayl yuklab bo'lmaydi: bajariladigan, skript yoki makrosli fayl")
    size = int(getattr(upload, "size", 0) or 0)
    if size <= 0:
        raise fail("Fayl bo'sh")
    if size > max_bytes:
        raise fail(f"Fayl juda katta: ko'pi bilan {max_bytes // (1024 * 1024)} MB")
    upload.seek(0)
    head = upload.read(64)
    upload.seek(0)
    if is_executable_head(head):
        raise fail(EXECUTABLE_MESSAGE)
    if head.startswith(_ZIP_SIGNATURE):
        bad = zip_forbidden_member(upload)
        if bad is not None:
            raise fail(f"Fayl ichida bajariladigan qism yoki makros bor ({PurePosixPath(bad).name}) — yuklab bo'lmaydi")
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return name, mime[:120]
