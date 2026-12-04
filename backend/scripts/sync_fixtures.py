"""Frontend'dagi seed va golden fayllarni backend/fixtures ga ko'chiradi (yoki farqini tekshiradi).

Yagona manba — frontend (TS dvigatel golden faylni hosil qiladi). Backend o'z nusxasini saqlaydi, chunki u
alohida deploy qilinadi (Docker konteksti — backend papkasi) va `templates` ilovasi seed'ni shu yerdan o'qiydi.

    python scripts/sync_fixtures.py            # nusxalash
    python scripts/sync_fixtures.py --check    # faqat tekshirish (CI): farq bo'lsa 1 qaytaradi

Golden faylni qayta hosil qilish (qoida ataylab o'zgartirilganda), frontend papkasida:
    GOLDEN_UPDATE=1 npx vitest run lib/validation/parity.test.ts
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND_SEED = BACKEND.parent / "frontend" / "seed"
FIXTURES = BACKEND / "fixtures"

#: frontend/seed ichidagi yo'l → backend/fixtures ichidagi yo'l
FILES = {
    "report-templates.json": "report-templates.json",
    "expected-findings.json": "expected-findings.json",
    "golden/engine-parity.json": "golden/engine-parity.json",
}


def digest(path: Path) -> str | None:
    if not path.exists():
        return None
    # qator oxiri (CRLF/LF) farqi hisobga olinmaydi — git autocrlf nusxalarni har xil qilishi mumkin
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def out_of_sync() -> list[str]:
    return [src for src, dst in FILES.items() if digest(FRONTEND_SEED / src) != digest(FIXTURES / dst)]


def main(argv: list[str]) -> int:
    if not FRONTEND_SEED.exists():
        print(f"frontend seed papkasi topilmadi: {FRONTEND_SEED}")
        return 1
    stale = out_of_sync()
    if "--check" in argv:
        for name in stale:
            print(f"FARQ: {name}")
        print("fixtures mos" if not stale else "fixtures eskirgan — `python scripts/sync_fixtures.py` ni ishga tushiring")
        return 1 if stale else 0
    for src, dst in FILES.items():
        target = FIXTURES / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FRONTEND_SEED / src, target)
        print(f"{'yangilandi' if src in stale else 'ozgarmagan'}: {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
