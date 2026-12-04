"""Tashkilotlar seed'i: `manage.py seed_organizations` va `fixtures/organizations.json`.

Spetsifikatsiya: DRF-BACKEND-REJA.md 4.2 («Seed: 14 viloyat va 189 tuman. Real ro'yxat kerak: prototipdagisi to'qima»),
14-bo'lim 5-savol (real ro'yxat hali yo'q), 4.9 (buyruqlar idempotent), 4.0 (audit). Buyruq: Milliy kutubxona +
14 viloyat AKM + 189 tuman (shahar) AKM; qayta ishga tushirilsa hech narsa takrorlanmaydi va qo'lda kiritilgan
o'zgarishlar ustidan yozilmaydi (`--update` berilmaguncha).
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command

from apps.core.models import AuditLog, User
from apps.core.scope import scope_for
from apps.organizations.models import Organization, Region

pytestmark = pytest.mark.django_db

FIXTURE = Path(settings.BASE_DIR) / "fixtures" / "organizations.json"


def seed(*args: str, **options: Any) -> str:
    out = io.StringIO()
    call_command("seed_organizations", *args, stdout=out, **options)
    return out.getvalue()


def small_fixture(tmp_path: Path, **over: Any) -> Path:
    data: dict[str, Any] = {
        "_meta": {"warning": "sinov"},
        "national": {"code": "mk", "name": "Milliy kutubxona", "shortName": "MK", "type": "Milliy kutubxona", "region": "ts"},
        "regions": [
            {
                "code": "ts",
                "name": "Toshkent shahri",
                "shortName": "Toshkent sh.",
                "population": 3_100_000,
                "tile": {"x": 5, "y": 0},
                "districts": [],
            },
            {
                "code": "nm",
                "name": "Namangan viloyati",
                "shortName": "Namangan",
                "population": 3_000_000,
                "tile": {"x": 6, "y": 1},
                "organization": {
                    "code": "r-nm",
                    "name": "Namangan viloyati AKM",
                    "shortName": "Namangan AKM",
                    "type": "Viloyat AKM",
                    "population": 3_000_000,
                },
                "districts": [
                    {
                        "code": "d-nm-01",
                        "name": "Kosonsoy tuman AKM",
                        "shortName": "Kosonsoy TAKM",
                        "type": "Tuman AKM",
                        "district": "Kosonsoy",
                    },
                    {
                        "code": "d-nm-02",
                        "name": "Namangan shahar AKM",
                        "shortName": "Namangan SHAKM",
                        "type": "Shahar AKM",
                        "district": "Namangan shahri",
                    },
                ],
            },
        ],
    }
    data.update(over)
    path = tmp_path / "orgs.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


# ───────────── fixture fayli ─────────────


def test_fixture_is_marked_as_fabricated_and_has_203_centres() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # ro'yxat to'qima ekani faylning o'zida yozilgan — real reestr bilan adashtirilmasin
    assert "TO'QIMA" in data["_meta"]["warning"]
    assert len(data["regions"]) == 14
    assert sum(len(r["districts"]) for r in data["regions"]) == 189
    assert all("organization" in r for r in data["regions"])
    codes = (
        [data["national"]["code"]]
        + [r["organization"]["code"] for r in data["regions"]]
        + [d["code"] for r in data["regions"] for d in r["districts"]]
    )
    assert len(codes) == len(set(codes)) == 204


# ───────────── buyruq ─────────────


def test_seed_creates_national_14_regions_and_189_districts() -> None:
    out = seed()
    assert Region.objects.count() == 14
    assert Organization.objects.count() == 204
    assert Organization.objects.filter(level="national").count() == 1
    assert Organization.objects.filter(level="region").count() == 14
    assert Organization.objects.filter(level="district").count() == 189
    assert not Organization.objects.exclude(status="active").exists()
    assert "204" in out

    national = Organization.objects.get(level="national")
    assert (national.code, national.parent_id, national.type, national.region.code) == ("mk", None, "Milliy kutubxona", "ts")
    for region_org in Organization.objects.filter(level="region").select_related("region"):
        assert region_org.parent_id == national.pk and region_org.type == "Viloyat AKM"
        assert region_org.code == f"r-{region_org.region.code}"
        assert region_org.population == region_org.region.population
    for district in Organization.objects.filter(level="district").select_related("parent"):
        assert district.parent.level == "region" and district.parent.region_id == district.region_id
        assert district.type in ("Tuman AKM", "Shahar AKM")
        assert district.full_name == district.name

    namangan = Organization.objects.get(code="r-nm")
    assert namangan.name == "Nodirabegim nomidagi Namangan viloyati AKM"
    names = set(Organization.objects.filter(parent=namangan).values_list("short_name", flat=True))
    assert len(names) == 12 and {"Kosonsoy TAKM", "Chust TAKM"} <= names
    kosonsoy = Organization.objects.get(short_name="Kosonsoy TAKM")
    assert (kosonsoy.address_region, kosonsoy.address_district) == ("Namangan viloyati", "Kosonsoy")
    nm = Region.objects.get(code="nm")
    assert (nm.name, nm.short_name, nm.population, nm.tile_x, nm.tile_y) == ("Namangan viloyati", "Namangan", 3_000_000, 6, 1)


def test_seeded_tree_works_with_scope() -> None:
    seed()
    namangan = Organization.objects.get(code="r-nm")
    user = User.objects.create_user(login="namangan", password=None, full_name="Namangan viloyat AKM", roles=["akm"], organization=namangan)
    scope = scope_for(user, "akm")
    assert len(scope.org_ids) == 13 and scope.org_id == namangan.pk


def test_seed_is_idempotent() -> None:
    seed()
    ids = set(Organization.objects.values_list("pk", flat=True))
    audit = AuditLog.objects.count()
    out = seed()
    assert set(Organization.objects.values_list("pk", flat=True)) == ids
    assert Region.objects.count() == 14
    assert not Organization.objects.exclude(version=1).exists()
    assert not Region.objects.exclude(version=1).exists()
    assert AuditLog.objects.count() == audit  # hech narsa o'zgarmagan — yozuv ham yo'q
    assert "0" in out


def test_seed_is_audited() -> None:
    seed()
    (entry,) = AuditLog.objects.filter(action="organization.seed")
    assert entry.actor_id is None and entry.role == ""
    assert (entry.after["regions"]["created"], entry.after["organizations"]["created"]) == (14, 204)
    assert entry.after["source"] == "organizations.json"


def test_seed_does_not_overwrite_manual_changes_unless_asked(tmp_path: Path) -> None:
    path = small_fixture(tmp_path)
    seed(file=str(path))
    kosonsoy = Organization.objects.get(code="d-nm-01")
    kosonsoy.name = "Qo'lda o'zgartirilgan nom"
    kosonsoy.director_name = "Aziz Karimov"
    kosonsoy.status = "archived"
    kosonsoy.save()

    seed(file=str(path))
    kosonsoy.refresh_from_db()
    assert (kosonsoy.name, kosonsoy.director_name, kosonsoy.status) == ("Qo'lda o'zgartirilgan nom", "Aziz Karimov", "archived")

    # --update: reestr maydonlari fixture'dan yangilanadi; profil va holatga tegilmaydi
    out = seed(file=str(path), update=True)
    kosonsoy.refresh_from_db()
    assert (kosonsoy.name, kosonsoy.director_name, kosonsoy.status) == ("Kosonsoy tuman AKM", "Aziz Karimov", "archived")
    assert Organization.objects.count() == 4
    assert AuditLog.objects.filter(action="organization.seed").count() == 2
    assert "1" in out


def test_seed_adds_only_what_is_missing(tmp_path: Path) -> None:
    seed(file=str(small_fixture(tmp_path)))
    assert Organization.objects.count() == 4
    bigger = small_fixture(tmp_path)
    data = json.loads(bigger.read_text(encoding="utf-8"))
    data["regions"][1]["districts"].append(
        {"code": "d-nm-03", "name": "Chust tuman AKM", "shortName": "Chust TAKM", "type": "Tuman AKM", "district": "Chust"}
    )
    bigger.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    seed(file=str(bigger))
    assert Organization.objects.count() == 5
    assert Organization.objects.get(code="d-nm-03").parent.code == "r-nm"
    assert Organization.objects.exclude(code="d-nm-03").filter(version=1).count() == 4


def test_seed_never_deletes_organizations_missing_from_fixture(tmp_path: Path) -> None:
    path = small_fixture(tmp_path)
    seed(file=str(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["regions"][1]["districts"].pop()
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    out = seed(file=str(path), update=True)
    assert Organization.objects.filter(code="d-nm-02", status="active").exists()
    assert "d-nm-02" in out  # fixture'da yo'q tashkilot haqida ogohlantiradi


@pytest.mark.parametrize(
    "broken",
    [
        {"national": {"code": "mk", "name": "MK", "shortName": "MK", "type": "Viloyat AKM", "region": "ts"}},  # turi darajaga mos emas
        {"national": {"code": "mk", "name": "MK", "shortName": "MK", "type": "Milliy kutubxona", "region": "yoq"}},  # noma'lum hudud
        {"national": {"code": "r-nm", "name": "MK", "shortName": "MK", "type": "Milliy kutubxona", "region": "ts"}},  # takror kod
        {"regions": "ro'yxat emas"},
        {"regions": []},
    ],
)
def test_broken_fixture_writes_nothing(tmp_path: Path, broken: dict[str, Any]) -> None:
    with pytest.raises(CommandError):
        seed(file=str(small_fixture(tmp_path, **broken)))
    assert not Organization.objects.exists() and not Region.objects.exists()
    assert not AuditLog.objects.exists()


def test_fixture_conflicting_with_existing_registry_writes_nothing(tmp_path: Path) -> None:
    """Bazada shu hududning boshqa (qo'lda yaratilgan) faol viloyat AKMi bor — fayldagisi ikkinchisi bo'lib qolardi."""
    seed(file=str(small_fixture(tmp_path)))
    Organization.objects.filter(code="r-nm").update(code="qolda-yaratilgan")
    audit = AuditLog.objects.count()
    with pytest.raises(CommandError):
        seed(file=str(small_fixture(tmp_path)))
    assert Organization.objects.count() == 4
    assert AuditLog.objects.count() == audit


def test_missing_fixture_file(tmp_path: Path) -> None:
    with pytest.raises(CommandError) as e:
        seed(file=str(tmp_path / "yoq.json"))
    assert "topilmadi" in str(e.value)


# ───────────── createuser --org ─────────────


def test_createuser_binds_akm_to_organization(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("AKM_USER_PASSWORD", "Juda-Kuchli-Parol-2026")
    seed(file=str(small_fixture(tmp_path)))
    kosonsoy = Organization.objects.get(code="d-nm-01")
    call_command("createuser", "kosonsoy", full_name="Kosonsoy tuman AKM", roles="akm", org="d-nm-01", noinput=True, stdout=io.StringIO())
    user = User.objects.get(login="kosonsoy")
    assert user.organization_id == kosonsoy.pk
    assert AuditLog.objects.get(action="user.create").after["orgId"] == kosonsoy.pk
    # id bo'yicha ham
    call_command(
        "createuser", "kosonsoy2", full_name="Kosonsoy tuman AKM", roles="akm", org=str(kosonsoy.pk), noinput=True, stdout=io.StringIO()
    )
    assert User.objects.get(login="kosonsoy2").organization_id == kosonsoy.pk


def test_createuser_rejects_unknown_organization(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AKM_USER_PASSWORD", "Juda-Kuchli-Parol-2026")
    with pytest.raises(CommandError) as e:
        call_command("createuser", "kosonsoy", full_name="Kosonsoy tuman AKM", roles="akm", org="yoq-tashkilot", noinput=True)
    assert "tashkilot" in str(e.value).lower()
    assert not User.objects.exists()
