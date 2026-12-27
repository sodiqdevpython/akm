"""Sigla, manzil va koordinata importi; sigla bo'yicha loginlar — docs/passport-spec.md 1, 5-bo'limlar."""

from __future__ import annotations

import csv
import json
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User
from apps.core.tests.utils import create_user
from apps.organizations.models import Organization

from .utils import Tree, patch_org

pytestmark = pytest.mark.django_db

LINK = "https://maps.google.com/maps?q=41.24,71.54"


@pytest.fixture
def coded(tree: Tree) -> Tree:
    for org, code in ((tree.kosonsoy, "d-nm-01"), (tree.chust, "d-nm-02"), (tree.kogon, "d-bu-01")):
        Organization.objects.filter(pk=org.pk).update(code=code)
    return tree


def run(tmp_path: Path, data: Any, *flags: str) -> str:
    path = tmp_path / "directory.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    out = StringIO()
    call_command("import_org_directory", str(path), *flags, stdout=out)
    return out.getvalue()


def fresh(org: Organization) -> Organization:
    return Organization.objects.get(pk=org.pk)


FULL = {
    "name": "Kosonsoy TAKM",
    "sigla": "XAA",
    "address": "Sinov MFY, Namuna ko'chasi",
    "latitude": 41.24,
    "longitude": 71.54,
    "mapUrl": LINK,
}


def test_import_boshini_toldiradi_va_idempotent(coded: Tree, tmp_path: Path) -> None:
    run(tmp_path, {"d-nm-01": FULL, "d-nm-02": {"sigla": "XAB"}})
    org = fresh(coded.kosonsoy)
    assert (org.sigla, org.address_street, org.latitude, org.longitude, org.map_url) == ("XAA", FULL["address"], 41.24, 71.54, LINK)
    assert fresh(coded.chust).sigla == "XAB"
    logs = AuditLog.objects.filter(action="organization.import")
    assert logs.count() == 2
    assert logs.get(object_id=str(org.pk)).after["sigla"] == "XAA"
    assert "sigla: 0, manzil: 0, koordinata: 0, havola: 0" in run(tmp_path, {"d-nm-01": FULL, "d-nm-02": {"sigla": "XAB"}})
    assert (logs.count(), fresh(coded.kosonsoy).version) == (2, org.version)


def test_mavjud_manzil_va_koordinataga_tegmaydi(coded: Tree, tmp_path: Path) -> None:
    Organization.objects.filter(pk=coded.kosonsoy.pk).update(address_street="Eski manzil", latitude=41.0, longitude=71.0)
    out = run(tmp_path, {"d-nm-01": FULL})
    org = fresh(coded.kosonsoy)
    assert (org.address_street, org.latitude, org.longitude, org.map_url, org.sigla) == ("Eski manzil", 41.0, 71.0, "", "XAA")
    assert "Eski manzil" in out


def test_siglalar_orin_almashadi(coded: Tree, tmp_path: Path) -> None:
    run(tmp_path, {"d-nm-01": {"sigla": "XAA"}, "d-nm-02": {"sigla": "XAB"}})
    run(tmp_path, {"d-nm-01": {"sigla": "XAB"}, "d-nm-02": {"sigla": "XAA"}})
    assert (fresh(coded.kosonsoy).sigla, fresh(coded.chust).sigla) == ("XAB", "XAA")


@pytest.mark.parametrize(
    "bad",
    [
        {"yoq-kod": {"sigla": "AAA"}},
        {"d-nm-02": {"latitude": 20.8, "longitude": 0.000005}},
        {"d-nm-02": {"latitude": 41.0}},
        {"d-nm-02": {"mapUrl": "javascript:alert(1)"}},
        {"d-nm-02": {"sigla": "XAA"}},
        {"d-nm-02": {"sigla": "hd1"}},
        {"d-nm-02": {"parol": "x"}},
    ],
)
def test_xato_bolsa_hech_narsa_yozilmaydi(coded: Tree, tmp_path: Path, bad: dict[str, Any]) -> None:
    with pytest.raises(CommandError):
        run(tmp_path, {"d-nm-01": FULL, **bad})
    assert fresh(coded.kosonsoy).sigla is None and not AuditLog.objects.filter(action="organization.import").exists()


def test_dry_run_yozmaydi(coded: Tree, tmp_path: Path) -> None:
    assert "sigla: 1" in run(tmp_path, {"d-nm-01": FULL}, "--dry-run")
    assert fresh(coded.kosonsoy).sigla is None and not AuditLog.objects.filter(action="organization.import").exists()


def test_koordinata_ozgarsa_eski_havola_ochadi(manager: APIClient, coded: Tree) -> None:
    Organization.objects.filter(pk=coded.kosonsoy.pk).update(latitude=41.0, longitude=71.0, map_url=LINK)
    assert patch_org(manager, coded.kosonsoy, {"profile": {"population": 5}}).status_code == 200
    assert fresh(coded.kosonsoy).map_url == LINK
    assert patch_org(manager, coded.kosonsoy, {"profile": {"location": {"lat": 41.2, "lng": 71.5}}}).status_code == 200
    assert fresh(coded.kosonsoy).map_url == ""


# ───────────── sigla bo'yicha loginlar ─────────────


@pytest.fixture
def siglas(coded: Tree) -> Tree:
    Organization.objects.filter(pk=coded.kosonsoy.pk).update(sigla="XAA")
    Organization.objects.filter(pk=coded.chust.pk).update(sigla="XAB")
    Organization.objects.filter(pk=coded.kogon.pk).update(sigla="XAC", status="archived")
    return coded


def create_users(path: Path | None = None, *flags: str) -> str:
    out = StringIO()
    call_command("create_sigla_users", *(["--out", str(path)] if path else []), *flags, stdout=out)
    return out.getvalue()


def test_sigla_bilan_kiriladi_parol_faqat_faylda(siglas: Tree, tmp_path: Path) -> None:
    path = tmp_path / "loginlar.csv"
    out = create_users(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = {r["Login (sigla)"]: r for r in csv.DictReader(stream, delimiter=";")}
    assert set(rows) == {"XAA", "XAB"}  # arxivlangan AKM — yo'q
    password = rows["XAA"]["Parol"]
    assert password != rows["XAB"]["Parol"]
    assert password not in out and password not in str(list(AuditLog.objects.values_list("after", flat=True)))
    user = User.objects.get(login="xaa")
    assert (user.organization_id, user.roles) == (siglas.kosonsoy.pk, ["akm"])
    for login in ("XAA", " xaa "):
        r = APIClient().post("/api/auth/login", {"login": login, "password": password}, format="json")
        assert r.status_code == 200, r.content


def test_qayta_ishga_tushirish_eskilarga_tegmaydi(siglas: Tree, tmp_path: Path) -> None:
    create_user("xaa", ["akm"], organization=siglas.kosonsoy)
    before = User.objects.get(login="xaa").password
    create_users(tmp_path / "a.csv")
    assert User.objects.get(login="xaa").password == before
    assert "XAA" not in (tmp_path / "a.csv").read_text(encoding="utf-8-sig")
    create_users(tmp_path / "b.csv")
    assert not (tmp_path / "b.csv").exists()  # yangi foydalanuvchi yo'q


def test_fayl_ustidan_yozmaydi_va_login_band_bolsa_toxtaydi(siglas: Tree, tmp_path: Path) -> None:
    path = tmp_path / "loginlar.csv"
    path.write_text("eski", encoding="utf-8")
    with pytest.raises(CommandError):
        create_users(path)
    assert path.read_text(encoding="utf-8") == "eski" and not User.objects.exists()
    with pytest.raises(CommandError):
        create_users()  # --out siz parollar yo'qoladi
    create_user("xab", ["akm"], organization=siglas.olot)
    with pytest.raises(CommandError):
        create_users(tmp_path / "yangi.csv")
    assert not User.objects.filter(login="xaa").exists() and not (tmp_path / "yangi.csv").exists()


def test_dry_run_foydalanuvchi_yaratmaydi(siglas: Tree) -> None:
    assert "Yaratiladi: 2" in create_users(None, "--dry-run")
    assert not User.objects.exists()
