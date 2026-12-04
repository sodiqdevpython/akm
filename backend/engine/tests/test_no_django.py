"""`engine/` — sof Python paket: Django, DRF, baza va tarmoq import qilinmaydi (DRF-BACKEND-REJA.md 4.1).

Har bir `.py` fayl (tests/ dan tashqari) AST orqali tekshiriladi; qo'shimcha — alohida jarayonda `import engine`
qilib, taqiqlangan uchinchi tomon paketlari yuklanmaganini tekshiramiz.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

ENGINE_DIR = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent

#: to'liq modul nomi yoki uning ota paketi shu ro'yxatda bo'lsa — taqiqlangan
FORBIDDEN = ("django", "rest_framework", "psycopg", "psycopg2", "requests", "httpx", "urllib.request", "socket", "sqlite3")
#: dinamik import funksiyalari: __import__("django"), importlib.import_module("django")
DYNAMIC_IMPORTERS = {"__import__", "import_module"}


def is_forbidden(module: str) -> bool:
    return any(module == bad or module.startswith(bad + ".") for bad in FORBIDDEN)


def imported_modules(source: str) -> list[tuple[int, str]]:
    """Fayldagi barcha import qilingan modul nomlari: (satr raqami, to'liq nom)."""
    out: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            out.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # nisbiy import — paket ichida
                continue
            module = node.module or ""
            out.append((node.lineno, module))
            # "from urllib import request" → urllib.request
            out.extend((node.lineno, f"{module}.{alias.name}") for alias in node.names)
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else None
            if name in DYNAMIC_IMPORTERS and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                out.append((node.lineno, node.args[0].value))
    return out


def violations(source: str) -> list[str]:
    return [f"{line}-satr: {module}" for line, module in imported_modules(source) if is_forbidden(module)]


def engine_files() -> list[Path]:
    return sorted(p for p in ENGINE_DIR.rglob("*.py") if TESTS_DIR not in p.parents and "__pycache__" not in p.parts)


ENGINE_FILES = engine_files()


def test_scan_covers_the_engine_package():
    names = {p.relative_to(ENGINE_DIR).as_posix() for p in ENGINE_FILES}
    assert len(names) >= 15
    assert {"__init__.py", "validate.py", "scoring.py", "seed.py", "rules/__init__.py"} <= names
    assert not any(n.startswith("tests/") for n in names)


@pytest.mark.parametrize("path", ENGINE_FILES, ids=lambda p: p.relative_to(ENGINE_DIR).as_posix())
def test_engine_file_has_no_django_db_or_network_imports(path):
    bad = violations(path.read_text(encoding="utf-8"))
    assert bad == [], f"{path.relative_to(ENGINE_DIR)} taqiqlangan modulni import qiladi: {bad}"


@pytest.mark.parametrize(
    "source",
    [
        "import django",
        "import django.db.models as m",
        "from django.db import models",
        "from rest_framework import serializers",
        "import psycopg",
        "import psycopg2.extras",
        "import requests",
        "import httpx",
        "import urllib.request",
        "from urllib import request",
        "from urllib.request import urlopen",
        "import socket",
        "from sqlite3 import connect",
        "def f():\n    import socket\n",
        "try:\n    import httpx\nexcept ImportError:\n    httpx = None\n",
        "import importlib\nimportlib.import_module('django.conf')",
        "__import__('sqlite3')",
        "import os, sqlite3",
    ],
)
def test_scanner_detects_forbidden_import(source):
    assert violations(source) != []


@pytest.mark.parametrize(
    "source",
    [
        "import json\nimport re\nfrom pathlib import Path",
        "from . import values\nfrom .rules import REGISTRY\nfrom ..context import Rule",
        "import urllib.parse",
        "from urllib import parse",
        "from datetime import datetime, timezone",
        "x = 'import django'  # satr ichida — import emas",
        "import django_like_name",
        "import requests_mock_free",
    ],
)
def test_scanner_allows_stdlib_and_relative_imports(source):
    assert violations(source) == []


def test_importing_engine_does_not_load_django_or_http_clients():
    """Bilvosita import ham bo'lmasligi kerak: toza jarayonda `import engine` dan keyin sys.modules tekshiriladi."""
    code = (
        "import sys\n"
        "import engine, engine.seed\n"
        "bad = sorted({m.split('.')[0] for m in sys.modules} & {'django', 'rest_framework', 'psycopg', 'psycopg2', 'requests', 'httpx', 'sqlite3'})\n"
        "print(','.join(bad))\n"
    )
    res = subprocess.run([sys.executable, "-c", code], cwd=ENGINE_DIR.parent, capture_output=True, text=True, timeout=60, check=False)
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == "", f"engine import qilinganda yuklangan: {res.stdout.strip()}"
