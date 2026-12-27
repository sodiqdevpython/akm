"""Hudud va AKM pasportlari — docs/passport-spec.md 1–4-bo'limlar."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.campaigns.models import Campaign
from apps.core.models import AuditLog
from apps.organizations.models import BuildingQuestionnaire, DataConfirmation, District, Organization, OrganizationFormData
from apps.organizations.tests.utils import DISTRICT, T_CITY, Tree, make_org
from apps.passports.models import Passport
from apps.staff.models import Employee, Position, StaffUnits
from apps.submissions.models import Submission
from apps.templates.tests.utils import make_template

pytestmark = pytest.mark.django_db

BLOCKS = {
    "main": ["population", "orgCount", "buildings", "rooms", "fund", "users", "coverage"],
    "building": ["mainBuildings", "extraBuildings", "overhaul", "emergency", "adapted", "accessible", "area"],
    "equipment": ["computers", "oldComputers", "seats", "internet"],
    "fund": ["fund", "newItems", "purchased", "fundPerCapita", "fundPer1000", "renewal", "fundTurnover"],
    "staff": ["staffUnits", "staffActual", "libraryEducated", "vacancies", "trained", "specialistShare", "vacancyRate"],
    "service": ["users", "visits", "issued", "visitsPerUser", "visitsPer1000", "issuedPerUser"],
    "digital": ["eResources", "catalogued", "catalogCoverage", "digitized", "eServices"],
    "events": ["events", "participants", "youthParticipants", "outreachEvents"],
    "finance": ["budget", "spent", "absorption", "fundBudget", "purchasedPerMillion"],
}
REGIONS = "/api/passports/regions"


def url(kind: str, pk: int) -> str:
    return f"/api/passports/{kind}s/{pk}"


def get(client: APIClient, kind: str, pk: int) -> dict[str, Any]:
    r = client.get(url(kind, pk))
    assert r.status_code == 200, r.content
    return r.json()


def cell(data: dict[str, Any], key: str) -> dict[str, Any]:
    return next(f for b in data["blocks"] for f in b["fields"] if f["key"] == key)


def value(data: dict[str, Any], key: str) -> Any:
    return cell(data, key)["value"]


def patch(client: APIClient, kind: str, pk: int, version: int, **values: Any) -> Any:
    return client.patch(url(kind, pk), {"version": version, "values": values}, format="json")


def campaign(days: int = 0) -> Campaign:
    now = timezone.now()
    return Campaign.objects.create(
        title="Yillik",
        period="2026-Y",
        status="closed",
        opens_at=now - timedelta(days=1),
        deadline=now + timedelta(days=days),
        closed_at=now,
        published_at=now,
        scoring_snapshot={},
    )


def report(org: Organization, code: str, values: dict[str, Any], status: str = "accepted", at: Campaign | None = None) -> Submission:
    from apps.templates.models import Template

    template = Template.objects.filter(code=code).first() or make_template(code, status="published")
    return Submission.objects.create(
        campaign=at or campaign(), organization=org, region=org.region, template=template, status=status, values=values
    )


# ───────────── tuman hududi ─────────────


def test_shahar_va_tuman_AKMi_bitta_hududda(tree: Tree) -> None:
    kogon_tuman = make_org("Kogon tuman AKM", "Kogon tumani AKM", "Tuman AKM", DISTRICT, tree.bu, tree.buxoro)
    assert tree.kogon.district is not None and tree.kogon.district.name == "Kogon"
    assert kogon_tuman.district_id == tree.kogon.district_id
    assert tree.kosonsoy.district_id != tree.chust.district_id
    # viloyat AKM va Milliy kutubxona tumanga biriktirilmaydi
    assert (tree.buxoro.district_id, tree.national.district_id) == (None, None)
    # bir xil nomli hudud boshqa viloyatda — alohida
    other = make_org("Kogon shahar AKM", "Kogon SHAKM", T_CITY, DISTRICT, tree.nm, tree.namangan)
    assert other.district_id != kogon_tuman.district_id


def test_kochirilganda_yangi_viloyat_hududiga_otadi(manager: APIClient, tree: Tree) -> None:
    r = manager.post(f"/api/organizations/{tree.olot.pk}/move", {"regionId": tree.nm.pk}, format="json")
    assert r.status_code == 200, r.content
    olot = Organization.objects.get(pk=tree.olot.pk)
    assert olot.district is not None and (olot.district.name, olot.district.region_id) == ("Olot", tree.nm.pk)


# ───────────── AKM pasporti ─────────────


def test_bosh_pasport_barcha_maydonlari_bilan(manager: APIClient, tree: Tree) -> None:
    data = get(manager, "organization", tree.kosonsoy.pk)
    # AKMlar soni — faqat hudud pasportida
    expected = {**BLOCKS, "main": [k for k in BLOCKS["main"] if k != "orgCount"]}
    assert {b["key"]: [f["key"] for f in b["fields"]] for b in data["blocks"]} == expected
    assert all(f["value"] is None and f["source"] is None and f["filled"] == 0 for b in data["blocks"] for f in b["fields"])
    assert (data["version"], data["updatedBy"], data["districts"]) == (0, None, [])
    assert data["district"] == {"id": tree.kosonsoy.district_id, "name": "Kosonsoy"}
    assert {f["key"] for b in data["blocks"] for f in b["fields"] if not f["editable"]} == {
        "coverage", "fundPer1000", "renewal", "visitsPerUser", "catalogCoverage", "absorption",
        "fundPerCapita", "fundTurnover", "specialistShare", "vacancyRate", "visitsPer1000", "issuedPerUser", "purchasedPerMillion",
    }  # fmt: skip


def test_qabul_qilingan_hisobotlardan(manager: APIClient, tree: Tree) -> None:
    org = tree.kosonsoy
    report(
        org, "FOND", {"1": {"nusxada": 40000}, "2.1": {"soni": 300}, "2.2": {"soni": 500}, "3.1": {"mablag": 12.5}, "3.2": {"mablag": 2.25}}
    )
    report(org, "FOYD", {"3.1": {"soni": 1500}, "3.2": {"soni": 2500}, "1.1": {"soni": 9}})
    report(org, "XIZMAT", {"1": {"anana": 9000, "masofa": 1000}, "2.1": {"anana": 7000, "kochma": 500}, "2.4": {"masofa": 20}})
    report(org, "MTB", {"1": {"jami": 14}, "2": {"internet": "Internet sekin yoki tez-tez uziladi"}})
    report(
        org, "KADR", {"1": {"soni": 12}, "2": {"soni": 10}, "3": {"soni": 2}, "5.1": {"soni": 4}, "5.3": {"soni": 1}, "7.1": {"soni": 3}}
    )
    Organization.objects.filter(pk=org.pk).update(population=200000, computers=99)
    data = get(manager, "organization", org.pk)
    got = {f["key"]: f["value"] for b in data["blocks"] for f in b["fields"] if f["value"] is not None}
    assert got == {
        "population": 200000, "fund": 40000, "users": 4000, "coverage": 2.0, "computers": 14, "internet": True, "newItems": 800,
        "fundPer1000": 200.0, "renewal": 2.0, "staffUnits": 12, "staffActual": 10, "libraryEducated": 5, "vacancies": 2, "trained": 3,
        "visits": 10000, "issued": 7520, "visitsPerUser": 2.5, "fundBudget": 14.75,
        # «Формулалар.docx»: 10000/200000×1000, 7520/4000, 7520/40000, 40000/200000, 500/14.75, 5/10×100, 2/12×100
        "visitsPer1000": 50.0, "issuedPerUser": 1.88, "fundTurnover": 0.19, "fundPerCapita": 0.2, "purchased": 500,
        "purchasedPerMillion": 33.9, "specialistShare": 50.0, "vacancyRate": 16.67,
    }  # fmt: skip
    assert (cell(data, "fund")["source"], cell(data, "population")["source"], cell(data, "coverage")["source"]) == (
        "report",
        "profile",
        "formula",
    )


def test_formula_maxraji_bosh_yoki_nol_bolsa_bosh(manager: APIClient, tree: Tree) -> None:
    pk = tree.kosonsoy.pk
    assert patch(manager, "organization", pk, 0, visits=100, issued=50, purchased=10, users=0, vacancies=1).status_code == 200
    data = get(manager, "organization", pk)
    for key in ("visitsPer1000", "issuedPerUser", "fundTurnover", "purchasedPerMillion", "specialistShare", "vacancyRate"):
        assert value(data, key) is None, key


def test_faqat_qabul_qilingan_va_eng_oxirgisi(manager: APIClient, tree: Tree) -> None:
    report(tree.kosonsoy, "FOND", {"1": {"nusxada": 200}}, at=campaign(days=30))
    report(tree.kosonsoy, "FOND", {"1": {"nusxada": 100}}, at=campaign(days=1))
    report(tree.kosonsoy, "FOND", {"1": {"nusxada": 999}}, status="submitted", at=campaign(days=60))
    assert value(get(manager, "organization", tree.kosonsoy.pk), "fund") == 200


def test_xodimlar_moduli_KADRdan_ustun(manager: APIClient, tree: Tree) -> None:
    org = tree.kosonsoy
    report(org, "KADR", {"1": {"soni": 50}, "2": {"soni": 40}, "3": {"soni": 10}})
    StaffUnits.objects.create(organization=org, approved="5.50")
    common = {
        "organization": org, "birth_date": date(1990, 1, 1), "gender": "female",
        "position": Position.objects.create(name="Sinov lavozimi"), "hired_at": date(2020, 1, 1),
    }  # fmt: skip
    Employee.objects.create(full_name="Birinchi", education="higher_specialist", last_course_at=timezone.localdate(), rate="1.00", **common)
    Employee.objects.create(full_name="Ikkinchi", education="higher_other", rate="0.50", **common)
    Employee.objects.create(full_name="Ketgan", education="higher_specialist", dismissed_at=date(2024, 1, 1), **common)
    data = get(manager, "organization", org.pk)
    assert [value(data, k) for k in BLOCKS["staff"]] == [5.5, 2, 1, 4, 1, 50.0, 72.73]
    assert cell(data, "staffUnits")["source"] == "staff"


def test_bino_savolnomasidan(manager: APIClient, tree: Tree) -> None:
    def document(state: str, access: str, net: str) -> list[dict[str, Any]]:
        rows = [["Binoning texnik holati:", state], ["Internet turi", net]]
        access_label = "Nogironligi bo'lgan shaxslar uchun imkoniyat mavjudligi"
        return [{"title": "Bino ma'lumotlari", "rows": rows}, {"title": "Kampus ma'lumotlari", "rows": [[access_label, access]]}]

    OrganizationFormData.objects.create(
        organization=tree.kosonsoy, form_code="BINO", values={"5": {"moslashgan": "Moslashgan"}, "7.1": {"maydon": 443.6}}, source="import"
    )
    BuildingQuestionnaire.objects.create(
        organization=tree.kosonsoy, source="1.docx", sections=document("yaxshi", "yo'q", "kabel(optik/mis)")
    )
    BuildingQuestionnaire.objects.create(organization=tree.kosonsoy, source="2.docx", sections=document("Kapital ta'mirtalab", "Xa", "0"))
    data = get(manager, "organization", tree.kosonsoy.pk)
    keys = ("buildings", *BLOCKS["building"], "internet")
    assert [value(data, k) for k in keys] == [2, 1, 1, True, False, True, True, 443.6, True]
    assert cell(data, "overhaul")["source"] == "building"

    # tushunarsiz javoblar taxmin qilinmaydi
    BuildingQuestionnaire.objects.create(organization=tree.chust, source="3.docx", sections=document("0", "0", "0"))
    BuildingQuestionnaire.objects.create(
        organization=tree.olot, source="4.docx", sections=document("avariyaviy holatda", "Mavjud emas", "mavjud emas")
    )
    chust, olot = get(manager, "organization", tree.chust.pk), get(manager, "organization", tree.olot.pk)
    assert [value(chust, k) for k in ("overhaul", "emergency", "accessible", "internet")] == [None] * 4
    assert [value(olot, k) for k in ("overhaul", "emergency", "accessible", "internet")] == [False, True, False, False]


# ───────────── hudud pasportlari ─────────────


@pytest.fixture
def kogon_tuman(tree: Tree) -> Organization:
    return make_org("Kogon tuman AKM", "Kogon TAKM", "Tuman AKM", DISTRICT, tree.bu, tree.buxoro)


def test_tuman_AKMlar_yigindisi(manager: APIClient, tree: Tree, kogon_tuman: Organization) -> None:
    Organization.objects.filter(pk=tree.kogon.pk).update(
        population=60000, seats=40, latitude=39.7188, longitude=64.5496, map_url="https://maps.example/1"
    )
    Organization.objects.filter(pk=kogon_tuman.pk).update(population=80000)
    report(tree.kogon, "FOND", {"1": {"nusxada": 14000}})
    assert patch(manager, "organization", tree.kogon.pk, 0, internet=True, overhaul=False).status_code == 200
    assert patch(manager, "organization", kogon_tuman.pk, 0, internet=True).status_code == 200
    data = get(manager, "district", tree.kogon.district_id or 0)
    assert (data["name"], data["region"]["code"]) == ("Kogon", "bu")
    got = {
        k: (cell(data, k)["value"], cell(data, k)["filled"], cell(data, k)["total"])
        for k in ("orgCount", "population", "fund", "seats", "internet", "overhaul", "events")
    }
    assert got == {
        "orgCount": (2, 2, 2), "population": (140000, 2, 2), "fund": (14000, 1, 2), "seats": (40, 1, 2),
        "internet": (2, 2, 2), "overhaul": (0, 1, 2), "events": (None, 0, 2),
    }  # fmt: skip
    assert value(data, "fundPer1000") == 100.0
    by_id = {o["id"]: o for o in data["organizations"]}
    assert set(by_id) == {tree.kogon.pk, kogon_tuman.pk}
    assert by_id[tree.kogon.pk]["location"] == {"lat": 39.7188, "lng": 64.5496}
    assert by_id[tree.kogon.pk]["mapUrl"] == "https://maps.example/1" and by_id[kogon_tuman.pk]["location"] is None


def test_viloyat_pasporti(manager: APIClient, tree: Tree, kogon_tuman: Organization) -> None:
    for org, seats in ((tree.buxoro, 100), (tree.kogon, 40), (kogon_tuman, 30), (tree.olot, 20)):
        Organization.objects.filter(pk=org.pk).update(seats=seats)
    data = get(manager, "region", tree.bu.pk)
    assert (data["name"], value(data, "orgCount"), value(data, "seats")) == ("Buxoro viloyati", 4, 190)
    # aholi — hududlar ma'lumotnomasidan
    assert (value(data, "population"), cell(data, "population")["source"]) == (2_030_000, "registry")
    assert [d["name"] for d in data["districts"]] == ["Kogon", "Olot"]
    assert set(data["districts"][0]["orgIds"]) == {tree.kogon.pk, kogon_tuman.pk}
    assert data["organizations"][0]["id"] == tree.buxoro.pk  # viloyat AKM birinchi

    # tumanda qo'lda kiritilgan qiymat viloyat yig'indisiga ham o'tadi
    assert patch(manager, "district", tree.kogon.district_id or 0, 0, seats=100, events=7).status_code == 200
    data = get(manager, "region", tree.bu.pk)
    assert (value(data, "seats"), value(data, "events"), cell(data, "events")["filled"]) == (220, 7, 2)
    # viloyatning o'zida kiritilgani — ustun; avtomatik qiymat ham ko'rinadi
    assert patch(manager, "region", tree.bu.pk, 0, seats=500).status_code == 200
    seats = cell(get(manager, "region", tree.bu.pk), "seats")
    assert (seats["value"], seats["auto"], seats["source"], seats["filled"]) == (500, 220, "manual", 4)


def test_viloyat_AKMi_aholisi_tumanlarga_qoshilmaydi(manager: APIClient, tree: Tree) -> None:
    tree.bu.population = None
    tree.bu.save()
    Organization.objects.filter(pk=tree.buxoro.pk).update(population=2_000_000)
    Organization.objects.filter(pk=tree.kogon.pk).update(population=60_000)
    Organization.objects.filter(pk=tree.olot.pk).update(population=100_000)
    assert value(get(manager, "region", tree.bu.pk), "population") == 160_000


def test_arxivlangan_va_milliy_kutubxona_kirmaydi(manager: APIClient, tree: Tree) -> None:
    Organization.objects.filter(pk=tree.olot.pk).update(status="archived", seats=20)
    Organization.objects.filter(pk=tree.national.pk).update(seats=900)
    data = get(manager, "region", tree.bu.pk)
    assert (value(data, "orgCount"), [d["name"] for d in data["districts"]]) == (2, ["Kogon"])
    empty = get(manager, "region", tree.ts.pk)
    assert (value(empty, "orgCount"), value(empty, "seats"), empty["organizations"]) == (0, None, [])


def test_viloyatlar_royxati(manager: APIClient, leader: APIClient, tree: Tree) -> None:
    Organization.objects.filter(pk=tree.kogon.pk).update(latitude=39.7, longitude=64.5, sigla="XAC")
    data = manager.get(REGIONS).json()
    regions = {r["code"]: r for r in data["regions"]}
    assert set(regions) == {"ts", "nm", "bu"}
    assert {k: regions["bu"][k] for k in ("orgCount", "districtCount", "locatedCount")} == {
        "orgCount": 3,
        "districtCount": 2,
        "locatedCount": 1,
    }
    assert regions["bu"]["summary"]["population"] == 2_030_000
    # qidiruv — barcha AKMlar, siglasi bilan (Milliy kutubxonasiz)
    assert {o["id"] for o in data["organizations"]} == {o.pk for o in tree.all()} - {tree.national.pk}
    assert next(o for o in data["organizations"] if o["id"] == tree.kogon.pk)["sigla"] == "XAC"
    assert leader.get(REGIONS).json() == data


# ───────────── tahrir ─────────────


def test_tahrir_qaytarish_va_audit(manager: APIClient, tree: Tree) -> None:
    Organization.objects.filter(pk=tree.kosonsoy.pk).update(seats=60)
    r = patch(manager, "organization", tree.kosonsoy.pk, 0, seats=75, budget=120.456, spent=60, adapted=True)
    assert r.status_code == 200, r.content
    data = r.json()
    assert (value(data, "seats"), value(data, "budget"), value(data, "absorption"), value(data, "adapted")) == (75, 120.46, 49.81, True)
    assert data["version"] == 1 and data["updatedBy"]
    log = AuditLog.objects.get(action="passport.update")
    assert (log.object_type, log.object_id, log.role) == ("passports.organization", str(tree.kosonsoy.pk), "manager")
    assert log.after == {"seats": 75, "budget": 120.46, "spent": 60, "adapted": True}

    # null — avtomatik qiymatga qaytadi; yuborilmagan maydonlar joyida
    data = patch(manager, "organization", tree.kosonsoy.pk, 1, seats=None).json()
    assert (value(data, "seats"), cell(data, "seats")["source"], value(data, "spent")) == (60, "profile", 60)
    # o'zgarish yo'q — versiya ham, audit ham oshmaydi
    assert patch(manager, "organization", tree.kosonsoy.pk, 2, spent=60).json()["version"] == 2
    assert AuditLog.objects.filter(action="passport.update").count() == 2


def test_eski_versiya_409(manager: APIClient, tree: Tree) -> None:
    assert patch(manager, "region", tree.bu.pk, 0, events=1).status_code == 200
    assert patch(manager, "region", tree.bu.pk, 0, events=2).status_code == 409
    assert Passport.objects.get(region=tree.bu).values == {"events": 1}


@pytest.mark.parametrize(
    "values",
    [
        {"yoq": 1},
        {"coverage": 5},
        {"events": -1},
        {"events": 1.5},
        {"events": "5"},
        {"events": True},
        {"adapted": 1},
        {"budget": 10**13},
        {},
    ],
)
def test_yaroqsiz_qiymat_400(manager: APIClient, tree: Tree, values: dict[str, Any]) -> None:
    r = patch(manager, "organization", tree.kosonsoy.pk, 0, **{"participants": 5, **values} if values else {})
    assert r.status_code == 400, r.content
    assert not Passport.objects.exists()


def test_hududda_flag_son_orgCount_tahrirlanmaydi(manager: APIClient, tree: Tree) -> None:
    pk = tree.kogon.district_id or 0
    assert patch(manager, "district", pk, 0, adapted=1).status_code == 200
    assert patch(manager, "district", pk, 1, adapted=True).status_code == 400
    assert patch(manager, "district", pk, 1, orgCount=5).status_code == 400


# ───────────── ruxsat ─────────────


def test_AKM_faqat_oz_qamrovini_koradi(district_akm: APIClient, region_akm: APIClient, tree: Tree) -> None:
    assert district_akm.get(url("organization", tree.kosonsoy.pk)).status_code == 200
    assert district_akm.get(url("organization", tree.chust.pk)).status_code == 404
    assert region_akm.get(url("organization", tree.chust.pk)).status_code == 200
    assert region_akm.get(url("organization", tree.olot.pk)).status_code == 404
    assert district_akm.get(REGIONS).status_code == 403
    assert region_akm.get(REGIONS).status_code == 403


def test_viloyat_AKM_oz_hududi_pasportini_koradi(region_akm: APIClient, district_akm: APIClient, tree: Tree) -> None:
    """Viloyat AKM — o'z viloyati va uning tumanlari; boshqa viloyat va tuman AKM uchun — 404."""
    data = get(region_akm, "region", tree.nm.pk)
    assert {o["id"] for o in data["organizations"]} >= {tree.namangan.pk, tree.kosonsoy.pk, tree.chust.pk}
    assert data["confirmation"] is None
    assert get(region_akm, "district", tree.kosonsoy.district_id or 0)["organizations"][0]["id"] == tree.kosonsoy.pk
    assert region_akm.get(url("region", tree.olot.region_id)).status_code == 404
    assert region_akm.get(url("district", tree.olot.district_id or 0)).status_code == 404
    assert district_akm.get(url("region", tree.nm.pk)).status_code == 404
    assert district_akm.get(url("district", tree.kosonsoy.district_id or 0)).status_code == 404
    for kind, pk in (("region", tree.nm.pk), ("district", tree.kosonsoy.district_id or 0)):
        assert patch(region_akm, kind, pk, 0, computers=1).status_code == 403  # faqat o'qish


def test_yozish_boshqaruvchi_va_AKMning_oziga(leader: APIClient, region_akm: APIClient, district_akm: APIClient, tree: Tree) -> None:
    for client in (leader, region_akm):  # viloyat AKM o'z tumaninikini faqat o'qiydi
        assert patch(client, "organization", tree.kosonsoy.pk, 0, events=1).status_code == 403
    assert patch(district_akm, "organization", tree.chust.pk, 0, events=1).status_code == 404
    assert not Passport.objects.exists()
    assert leader.get(url("district", tree.kogon.district_id or 0)).status_code == 200


# ───────────── AKM tahriri va tasdiq (4.1) ─────────────


def confirmed_patch(client: APIClient, pk: int, version: int, **values: Any) -> Any:
    return client.patch(url("organization", pk), {"version": version, "values": values, "confirmed": True}, format="json")


def test_AKM_oz_pasportini_faqat_tasdiqlab_saqlaydi(district_akm: APIClient, tree: Tree) -> None:
    pk = tree.kosonsoy.pk
    assert get(district_akm, "organization", pk)["confirmation"] is None
    for body in ({}, {"confirmed": False}):
        r = district_akm.patch(url("organization", pk), {"version": 0, "values": {"events": 5}, **body}, format="json")
        assert r.status_code == 400 and "confirmed" in r.json()["errors"], r.content
    assert not Passport.objects.exists() and not DataConfirmation.objects.exists()

    r = confirmed_patch(district_akm, pk, 0, events=5)
    assert r.status_code == 200, r.content
    data = r.json()
    assert value(data, "events") == 5
    assert data["confirmation"]["current"] is True
    assert data["confirmation"]["confirmedAt"] and data["confirmation"]["confirmedBy"] == data["updatedBy"]
    log = AuditLog.objects.get(action="organization.confirm", object_id=str(pk))
    assert log.actor is not None and log.role == "akm"


def test_eski_versiyada_tasdiq_ham_yozilmaydi(manager: APIClient, district_akm: APIClient, tree: Tree) -> None:
    assert patch(manager, "organization", tree.kosonsoy.pk, 0, events=1).status_code == 200
    assert confirmed_patch(district_akm, tree.kosonsoy.pk, 0, events=2).status_code == 409
    assert not DataConfirmation.objects.exists()


def test_boshqaruvchi_ozgartirsa_tasdiq_eskiradi(manager: APIClient, district_akm: APIClient, tree: Tree) -> None:
    pk = tree.kosonsoy.pk
    version = confirmed_patch(district_akm, pk, 0, events=5).json()["version"]
    data = patch(manager, "organization", pk, version, events=5).json()  # o'zgarish yo'q — tasdiq kuchda
    assert data["confirmation"]["current"] is True
    data = patch(manager, "organization", pk, data["version"], events=6).json()
    assert data["confirmation"]["current"] is False

    # AKM tekshirib, o'zgartirmasdan qayta tasdiqlaydi
    r = district_akm.post(f"/api/organizations/{pk}/confirm")
    assert r.status_code == 200, r.content
    assert r.json()["confirmation"]["current"] is True
    assert get(manager, "organization", pk)["confirmation"]["current"] is True
    assert value(get(manager, "organization", pk), "events") == 6
    assert AuditLog.objects.filter(action="organization.confirm", object_id=str(pk)).count() == 2


def test_tasdiqlash_faqat_oziniki(
    manager: APIClient, leader: APIClient, region_akm: APIClient, district_akm: APIClient, tree: Tree
) -> None:
    for client in (manager, leader, region_akm):
        assert client.post(f"/api/organizations/{tree.kosonsoy.pk}/confirm").status_code == 403
    assert district_akm.post(f"/api/organizations/{tree.chust.pk}/confirm").status_code == 404
    assert not DataConfirmation.objects.exists()


def test_mavjud_emas_404(manager: APIClient, tree: Tree) -> None:
    for kind in ("region", "district", "organization"):
        assert manager.get(url(kind, 999999)).status_code == 404
        assert patch(manager, kind, 999999, 0).status_code == 404
    assert District.objects.count() == 4
