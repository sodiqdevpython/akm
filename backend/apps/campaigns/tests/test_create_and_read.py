"""Yaratish va o'qish: `POST /api/campaigns`, `GET /api/campaigns`, `GET /api/campaigns/<id>`.

Spetsifikatsiya: docs/campaigns-spec.md — 5.2 (tana jadvali, `templateIds` / `audience` qoidalari, standart qiymatlar,
natija), 5.1 (so'rov parametrlari, tartib), 5 («E'lon obyekti»: barcha kalitlar har doim bor), 2.1–2.3 (JSON ko'rinishi:
`templateIds` kod bo'yicha tabiiy tartibda, `audience` doimiy tartibda), 1 (davr kalitlari). Ko'rinish (qoralama kimga
ko'rinadi) — `test_visibility.py`, band davr — `test_invariants.py`.
"""

from __future__ import annotations

from typing import Any

import pytest
import time_machine
from django.utils import timezone
from rest_framework.test import APIClient

from apps.campaigns.services import default_period
from apps.templates.tests.utils import archive as archive_template
from apps.templates.tests.utils import make_template

from .utils import (
    AUDIENCE_KEYS,
    CAMPAIGN_KEYS,
    DAY,
    DEADLINE,
    MANAGER_LOGIN,
    MISSING_ID,
    OPENS_AT,
    PERIOD,
    PERSON_KEYS,
    TEMPLATE_REF_KEYS,
    URL,
    World,
    archive_org,
    assert_error,
    campaign_body,
    change_settings,
    close,
    create_closed,
    create_draft,
    create_published,
    database_state,
    extend,
    fetch,
    get_settings,
    iso,
    listing,
    parse_time,
    person,
    published_template,
    row,
    text_of,
    url_of,
    without,
)

pytestmark = pytest.mark.django_db


def rejected(client: APIClient, body: dict[str, Any]) -> dict[str, Any]:
    """`POST` → `400 validation_error`; hech narsa yaratilmagan va audit yozilmagan."""
    before = database_state()
    error = assert_error(client.post(URL, body, format="json"), 400, "validation_error")
    assert database_state() == before
    return error


# ───────────── POST /api/campaigns: muvaffaqiyat ─────────────


def test_yangi_elon_qoralama_bolib_yaratiladi(manager: APIClient, world: World) -> None:
    r = manager.post(URL, campaign_body([world.j1, world.j2]), format="json")
    assert r.status_code == 201, r.content
    body = r.json()
    assert set(body) == CAMPAIGN_KEYS
    assert (body["title"], body["period"], body["status"], body["version"]) == ("2026-yil 3-chorak hisoboti", PERIOD, "draft", 1)
    assert (parse_time(body["opensAt"]), parse_time(body["deadline"])) == (OPENS_AT, DEADLINE)
    assert body["scoringSnapshot"] is None
    assert body["extensions"] == []
    assert (body["publishedAt"], body["publishedBy"], body["closedAt"], body["closedBy"]) == (None, None, None, None)
    assert body["createdBy"] == person(MANAGER_LOGIN)
    assert set(body["createdBy"]) == PERSON_KEYS
    assert parse_time(body["createdAt"]) <= parse_time(body["updatedAt"])

    assert fetch(manager, body["id"]) == body
    stored = row(body["id"])
    assert (stored["status"], stored["version"], stored["period"]) == ("draft", 1, PERIOD)


def test_vaqtlar_toshkent_vaqti_bilan_iso_korinishida(manager: APIClient, world: World) -> None:
    # so'rovda UTC — javobda Toshkent vaqti (+05:00)
    body = create_draft(manager, [world.j1], opensAt="2026-10-01T04:00:00Z", deadline="2026-10-18T13:00:00+00:00")
    assert (parse_time(body["opensAt"]), parse_time(body["deadline"])) == (OPENS_AT, DEADLINE)
    for key in ("opensAt", "deadline", "createdAt", "updatedAt"):
        assert body[key].endswith("+05:00"), key


def test_elondagi_shakllar_aniq_versiya_bilan_va_kod_tartibida(manager: APIClient, world: World) -> None:
    """`templateIds`: `{templateId, version, code, title, status}`; tartib — kod bo'yicha tabiiy (`IR`, `J1`, `J2`, `J10`)."""
    j10 = published_template("J10")
    ir = published_template("IR")
    v3 = published_template("J3", number=3)
    body = create_draft(manager, [j10, world.j2, v3, ir, world.j1])
    assert [ref["code"] for ref in body["templateIds"]] == ["IR", "J1", "J2", "J3", "J10"]
    for ref in body["templateIds"]:
        assert set(ref) == TEMPLATE_REF_KEYS
    assert body["templateIds"][0] == {"templateId": ir.pk, "version": 1, "code": "IR", "title": ir.title, "status": "published"}
    assert body["templateIds"][3] == {"templateId": v3.pk, "version": 3, "code": "J3", "title": v3.title, "status": "published"}


def test_shakl_versiyasi_mos_kelsa_qabul_qilinadi(manager: APIClient, world: World) -> None:
    v3 = published_template("J3", number=3)
    body = create_draft(manager, [], templateIds=[{"templateId": world.j1.pk, "version": 1}, {"templateId": v3.pk, "version": 3}])
    assert [(ref["templateId"], ref["version"]) for ref in body["templateIds"]] == [(world.j1.pk, 1), (v3.pk, 3)]


def test_qamrov_doimiy_korinishda_qaytadi(manager: APIClient, world: World) -> None:
    """`audience`: uchala kalit har doim bor; `levels` — (`region`, `district`) tartibida, takrorsiz; id'lar o'sish tartibida."""
    tree = world.tree
    plain = create_draft(manager, [world.j1], audience={"levels": ["district"]})
    assert set(plain["audience"]) == AUDIENCE_KEYS
    assert plain["audience"] == {"levels": ["district"], "regionIds": [], "orgIds": []}

    regions = sorted([tree.nm.pk, tree.bu.pk], reverse=True)
    orgs = sorted([tree.kosonsoy.pk, tree.buxoro.pk, tree.chust.pk], reverse=True)
    full = create_draft(manager, [world.j1], audience={"levels": ["district", "region", "district"], "regionIds": regions, "orgIds": orgs})
    assert full["audience"] == {"levels": ["region", "district"], "regionIds": sorted(regions), "orgIds": sorted(orgs)}
    assert fetch(manager, full["id"])["audience"] == full["audience"]


def test_aniq_tashkilotlar_tanlansa_levels_bosh_bolishi_mumkin(manager: APIClient, world: World) -> None:
    body = create_draft(manager, [world.j1], audience={"levels": [], "orgIds": [world.tree.kosonsoy.pk]})
    assert body["audience"] == {"levels": [], "regionIds": [], "orgIds": [world.tree.kosonsoy.pk]}


def test_eslatma_kunlari_standarti_va_tartibi(manager: APIClient, world: World) -> None:
    assert create_draft(manager, [world.j1])["reminders"] == [3, 1]
    assert create_draft(manager, [world.j1], reminders=[1, 7, 3, 7, 1])["reminders"] == [7, 3, 1]  # takrorsiz, kamayish tartibida
    assert create_draft(manager, [world.j1], reminders=[])["reminders"] == []
    assert create_draft(manager, [world.j1], reminders=[60, 1])["reminders"] == [60, 1]
    ten = [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]
    assert create_draft(manager, [world.j1], reminders=list(reversed(ten)))["reminders"] == ten


def test_kechikish_siyosati_standarti_global_sozlamalardan(manager: APIClient, world: World) -> None:
    """`latePolicy` berilmasa — yaratish paytidagi global sozlamalarning `late` qiymati."""
    first = create_draft(manager, [world.j1])
    assert first["latePolicy"] == get_settings(manager)["late"]
    assert set(first["latePolicy"]) == {"perDay", "cap", "graceDays"}

    changed = {"perDay": 4, "cap": 44, "graceDays": 2}
    change_settings(manager, late=changed)
    assert create_draft(manager, [world.j1])["latePolicy"] == changed
    # avval yaratilgan qoralamaning siyosati yaratilgan paytdagicha qoladi
    assert fetch(manager, first["id"])["latePolicy"] == first["latePolicy"]


def test_kechikish_siyosati_berilsa_shu_saqlanadi(manager: APIClient, world: World) -> None:
    policy = {"perDay": 1.5, "cap": 10, "graceDays": 3}
    body = create_draft(manager, [world.j1], latePolicy=policy)
    assert body["latePolicy"] == policy
    zero = {"perDay": 0, "cap": 0, "graceDays": 0}
    assert create_draft(manager, [world.j1], latePolicy=zero)["latePolicy"] == zero


def test_sarlavha_chetidagi_boshliqlarsiz_saqlanadi(manager: APIClient, world: World) -> None:
    assert create_draft(manager, [world.j1], title="   2026-yil 3-chorak   ")["title"] == "2026-yil 3-chorak"
    assert create_draft(manager, [world.j1], title="x" * 300)["title"] == "x" * 300


@pytest.mark.parametrize("period", ["2026-Q1", "2026-Q4", "2026-H1", "2026-H2", "2026-Y", "2000-Q1", "2100-Y"])
def test_davr_kalitlari(manager: APIClient, world: World, period: str) -> None:
    assert create_draft(manager, [world.j1], period=period)["period"] == period


def test_shakl_davriyligi_elon_davriga_mosligi_tekshirilmaydi(manager: APIClient, world: World) -> None:
    yearly = published_template("YL", periodicity="year")
    body = create_draft(manager, [yearly, world.j1], period="2026-Q3")
    assert [ref["code"] for ref in body["templateIds"]] == ["J1", "YL"]


def test_qamrovda_tashkilot_bor_yoqligi_saqlashda_tekshirilmaydi(manager: APIClient, world: World) -> None:
    """Toshkent shahrida hisobot topshiradigan tashkilot yo'q — qoralama baribir saqlanadi (e'lon qilishda tekshiriladi)."""
    body = create_draft(manager, [world.j1], audience={"levels": ["region", "district"], "regionIds": [world.tree.ts.pk]})
    assert body["audience"]["regionIds"] == [world.tree.ts.pk]
    assert create_draft(manager, [world.j2], audience={"levels": ["district"]})["status"] == "draft"


# ───────────── POST: tana tekshiruvi ─────────────


@pytest.mark.parametrize("key", ["title", "templateIds", "audience", "opensAt", "deadline"])
def test_majburiy_kalit_berilmasa_rad_etiladi(manager: APIClient, world: World, key: str) -> None:
    rejected(manager, without(campaign_body([world.j1]), key))


def test_davr_berilmasa_joriy_yil(manager: APIClient, world: World) -> None:
    """Davr UI'da tanlanmaydi (loyiha egasi qarori, 2026-12-04): `period` berilmasa — joriy yil, Toshkent vaqti (`YYYY-Y`)."""
    r = manager.post(URL, without(campaign_body([world.j1]), "period"), format="json")
    assert r.status_code == 201, r.content
    assert r.json()["period"] == f"{timezone.localdate().year}-Y"


@pytest.mark.parametrize(("moment", "expected"), [("2026-12-31T23:30:00+05:00", "2026-Y"), ("2026-12-31T19:30:00+00:00", "2027-Y")])
def test_standart_davr_toshkent_yili_boyicha(moment: str, expected: str) -> None:
    with time_machine.travel(moment, tick=False):
        assert default_period() == expected


def test_bosh_tana_rad_etiladi(manager: APIClient, world: World) -> None:
    rejected(manager, {})


@pytest.mark.parametrize(
    "extra",
    [
        {"id": 5},
        {"status": "published"},
        {"version": 1},
        {"scoringSnapshot": {"base": 100}},
        {"extensions": []},
        {"createdAt": "2026-01-01T00:00:00+05:00"},
        {"createdBy": {"id": 1}},
        {"publishedAt": "2026-01-01T00:00:00+05:00"},
        {"publish": True},
        {"nomalum": 1},
    ],
    ids=lambda extra: next(iter(extra)),
)
def test_nomalum_yoki_faqat_oqiladigan_kalit_rad_etiladi(manager: APIClient, world: World, extra: dict[str, Any]) -> None:
    rejected(manager, {**campaign_body([world.j1]), **extra})


@pytest.mark.parametrize("title", ["", "   ", "x" * 301, None, ["Nom"]], ids=["bosh", "boshliqlar", "301-belgi", "null", "royxat"])
def test_sarlavha_bosh_emas_va_300_belgigacha(manager: APIClient, world: World, title: Any) -> None:
    rejected(manager, campaign_body([world.j1], title=title))


@pytest.mark.parametrize(
    "period",
    ["2026-Q5", "2026-H3", "1999-Q1", "2101-Y", "2026", "2026-", "Q3-2026", "2026-q3", "2026-Q", "2026-M9", "26-Q3", "", None, 2026],
    ids=repr,
)
def test_notogri_davr_rad_etiladi(manager: APIClient, world: World, period: Any) -> None:
    rejected(manager, campaign_body([world.j1], period=period))


@pytest.mark.parametrize(
    ("opens_at", "deadline"),
    [
        (iso(OPENS_AT), iso(OPENS_AT)),
        (iso(DEADLINE), iso(OPENS_AT)),
        (iso(DEADLINE + DAY), iso(DEADLINE)),
    ],
    ids=["teng", "almashgan", "ochilish-muddatdan-keyin"],
)
def test_muddat_ochilishdan_keyin_bolishi_shart(manager: APIClient, world: World, opens_at: str, deadline: str) -> None:
    rejected(manager, campaign_body([world.j1], opensAt=opens_at, deadline=deadline))


@pytest.mark.parametrize("key", ["opensAt", "deadline"])
@pytest.mark.parametrize(
    "value", ["", "ertaga", None, 20261001, "2026-13-45T00:00:00+05:00"], ids=["bosh", "matn", "null", "son", "yoq-sana"]
)
def test_vaqtlar_iso_korinishida_bolishi_shart(manager: APIClient, world: World, key: str, value: Any) -> None:
    rejected(manager, campaign_body([world.j1], **{key: value}))


@pytest.mark.parametrize(
    "reminders",
    [[0], [61], [-1], [3, 0], [1.5], ["uch"], [None], "3,1", 3, {"days": [3, 1]}, list(range(1, 12))],
    ids=["nol", "61", "manfiy", "biri-nol", "kasr", "matn", "null", "satr", "son", "obyekt", "11-ta"],
)
def test_notogri_eslatma_kunlari_rad_etiladi(manager: APIClient, world: World, reminders: Any) -> None:
    rejected(manager, campaign_body([world.j1], reminders=reminders))


@pytest.mark.parametrize(
    "policy",
    [
        {},
        {"perDay": 2, "cap": 20},
        {"perDay": 2, "graceDays": 0},
        {"cap": 20, "graceDays": 0},
        {"perDay": -1, "cap": 20, "graceDays": 0},
        {"perDay": 2, "cap": -20, "graceDays": 0},
        {"perDay": 2, "cap": 20, "graceDays": -1},
        {"perDay": "ikki", "cap": 20, "graceDays": 0},
        {"perDay": None, "cap": 20, "graceDays": 0},
        {"perDay": 2, "cap": 20, "graceDays": 0, "nomalum": 1},
        [2, 20, 0],
        "2/20/0",
    ],
    ids=[
        "bosh",
        "graceDays-yoq",
        "cap-yoq",
        "perDay-yoq",
        "perDay-manfiy",
        "cap-manfiy",
        "graceDays-manfiy",
        "matn",
        "null-qiymat",
        "nomalum-kalit",
        "royxat",
        "satr",
    ],
)
def test_notogri_kechikish_siyosati_rad_etiladi(manager: APIClient, world: World, policy: Any) -> None:
    rejected(manager, campaign_body([world.j1], latePolicy=policy))


# ───────────── POST: `templateIds` (xato — `errors.templateIds`) ─────────────


def bad_templates(client: APIClient, body: dict[str, Any]) -> dict[str, Any]:
    error = rejected(client, body)
    assert "templateIds" in error["errors"], error
    return error


def test_shakllar_royxati_1_dan_50_tagacha(manager: APIClient, world: World) -> None:
    bad_templates(manager, campaign_body([]))
    many = [published_template(f"S{n}") for n in range(51)]
    bad_templates(manager, campaign_body(many))
    assert len(create_draft(manager, many[:50])["templateIds"]) == 50


@pytest.mark.parametrize("value", [None, 5, "J1", {"templateId": 1}], ids=["null", "son", "matn", "obyekt"])
def test_shakllar_royxat_bolishi_shart(manager: APIClient, world: World, value: Any) -> None:
    rejected(manager, campaign_body([world.j1], templateIds=value))


def test_mavjud_bolmagan_shakl_rad_etiladi(manager: APIClient, world: World) -> None:
    bad_templates(manager, campaign_body([world.j1, MISSING_ID]))


@pytest.mark.parametrize("status", ["draft", "archived"])
def test_faqat_elon_qilingan_shakl_versiyasi_tanlanadi(manager: APIClient, world: World, status: str) -> None:
    other = make_template("J3", status=status)
    error = bad_templates(manager, campaign_body([world.j1, other]))
    assert "faqat e'lon qilingan shakl versiyasi tanlanadi" in text_of(error["errors"]["templateIds"])


def test_arxivlangan_shakl_endi_tanlanmaydi(manager: APIClient, world: World) -> None:
    create_draft(manager, [world.j2])  # arxivlashdan oldin — mumkin edi
    archive_template(manager, world.j2.pk)
    error = bad_templates(manager, campaign_body([world.j2]))
    assert "faqat e'lon qilingan shakl versiyasi tanlanadi" in text_of(error["errors"]["templateIds"])


@pytest.mark.parametrize("version", [2, 0, 99])
def test_shakl_versiyasi_mos_kelmasa_rad_etiladi(manager: APIClient, world: World, version: int) -> None:
    bad_templates(manager, campaign_body([], templateIds=[{"templateId": world.j1.pk, "version": version}]))


def test_bir_shakl_ikki_marta_tanlanmaydi(manager: APIClient, world: World) -> None:
    error = bad_templates(manager, campaign_body([world.j1, world.j2, world.j1]))
    assert "shaklining bir nechta versiyasi tanlangan" in text_of(error["errors"]["templateIds"])


@pytest.mark.parametrize("item", [{}, {"version": 1}, {"templateId": None}, {"templateId": "J1"}], ids=["bosh", "id-yoq", "null", "matn"])
def test_shakl_elementi_template_id_ga_ega_bolishi_shart(manager: APIClient, world: World, item: dict[str, Any]) -> None:
    rejected(manager, campaign_body([], templateIds=[{"templateId": world.j1.pk}, item]))


# ───────────── POST: `audience` (xato — `errors.audience`) ─────────────


def bad_audience(client: APIClient, world: World, audience: Any) -> dict[str, Any]:
    error = rejected(client, campaign_body([world.j1], audience=audience))
    assert "audience" in error["errors"], error
    return error


@pytest.mark.parametrize(
    "levels",
    [["national"], ["region", "national"], ["viloyat"], ["region", ""], [1], "region", None],
    ids=["national", "region+national", "nomalum", "bosh-matn", "son", "satr", "null"],
)
def test_levels_faqat_region_va_district_dan_iborat(manager: APIClient, world: World, levels: Any) -> None:
    bad_audience(manager, world, {"levels": levels})


def test_levels_majburiy(manager: APIClient, world: World) -> None:
    bad_audience(manager, world, {})
    bad_audience(manager, world, {"regionIds": [world.tree.nm.pk]})
    bad_audience(manager, world, {"orgIds": [world.tree.kosonsoy.pk]})


def test_aniq_tashkilot_tanlanmasa_levels_bosh_bolmasligi_shart(manager: APIClient, world: World) -> None:
    bad_audience(manager, world, {"levels": []})
    bad_audience(manager, world, {"levels": [], "orgIds": []})
    bad_audience(manager, world, {"levels": [], "regionIds": [world.tree.nm.pk]})


def test_mavjud_bolmagan_hudud_rad_etiladi(manager: APIClient, world: World) -> None:
    bad_audience(manager, world, {"levels": ["region"], "regionIds": [world.tree.nm.pk, MISSING_ID]})


def test_mavjud_bolmagan_tashkilot_rad_etiladi(manager: APIClient, world: World) -> None:
    bad_audience(manager, world, {"levels": [], "orgIds": [world.tree.kosonsoy.pk, MISSING_ID]})


def test_milliy_kutubxona_qamrovga_tanlanmaydi(manager: APIClient, world: World) -> None:
    bad_audience(manager, world, {"levels": ["region"], "orgIds": [world.tree.national.pk]})


def test_arxivlangan_tashkilot_qamrovga_tanlanmaydi(manager: APIClient, world: World) -> None:
    archive_org(world.tree.kosonsoy)
    bad_audience(manager, world, {"levels": [], "orgIds": [world.tree.chust.pk, world.tree.kosonsoy.pk]})


@pytest.mark.parametrize(
    "extra", [{"nomalum": 1}, {"regions": []}, {"organizations": []}, {"orgs": [1]}], ids=lambda extra: next(iter(extra))
)
def test_qamrovda_nomalum_kalit_rad_etiladi(manager: APIClient, world: World, extra: dict[str, Any]) -> None:
    bad_audience(manager, world, {"levels": ["region", "district"], **extra})


@pytest.mark.parametrize("audience", [None, [], "hammasi", 5], ids=["null", "royxat", "satr", "son"])
def test_qamrov_obyekt_bolishi_shart(manager: APIClient, world: World, audience: Any) -> None:
    rejected(manager, campaign_body([world.j1], audience=audience))


@pytest.mark.parametrize("key", ["regionIds", "orgIds"])
@pytest.mark.parametrize("value", ["hammasi", 5, ["nm"], [None], {"id": 1}], ids=["satr", "son", "matnli-royxat", "null-element", "obyekt"])
def test_qamrov_idlari_sonlar_royxati_bolishi_shart(manager: APIClient, world: World, key: str, value: Any) -> None:
    bad_audience(manager, world, {"levels": ["region"], key: value})


# ───────────── GET /api/campaigns/<id> ─────────────


def test_bitta_elon_barcha_kalitlari_bilan_qaytadi(manager: APIClient, world: World) -> None:
    """Barcha kalitlar har doim bor — qoralamada ham, faol va yopilgan e'londa ham."""
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    active = extend(manager, create_published(manager, [world.j1, world.j2], period="2026-Q2")["id"], None, DEADLINE + DAY)
    closed = create_closed(manager, [world.j1], period="2026-Q3")
    for campaign in (draft, active, closed):
        r = manager.get(url_of(campaign["id"]))
        assert r.status_code == 200, r.content
        body = r.json()
        assert set(body) == CAMPAIGN_KEYS, campaign["status"]
        assert body == campaign
        assert set(body["audience"]) == AUDIENCE_KEYS
        assert all(set(ref) == TEMPLATE_REF_KEYS for ref in body["templateIds"])
    assert (closed["closedBy"], closed["publishedBy"], closed["createdBy"]) == (person(), person(), person())


def test_mavjud_bolmagan_elon_404(manager: APIClient, world: World) -> None:
    assert_error(manager.get(url_of(MISSING_ID)), 404, "not_found")


# ───────────── GET /api/campaigns ─────────────


def test_royxat_elementlari_bitta_elon_bilan_bir_xil(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    active = extend(
        manager, create_published(manager, [world.j1, world.j2], period="2026-Q2")["id"], world.tree.kosonsoy.pk, DEADLINE + DAY
    )
    closed = create_closed(manager, [world.j2], period="2026-Q3")

    r = manager.get(URL)
    assert r.status_code == 200, r.content
    assert set(r.json()) == {"results"}
    by_id = {item["id"]: item for item in r.json()["results"]}
    assert set(by_id) == {draft["id"], active["id"], closed["id"]}
    for campaign in (draft, active, closed):
        assert by_id[campaign["id"]] == fetch(manager, campaign["id"]) == campaign


def test_bosh_royxat(manager: APIClient, world: World) -> None:
    assert manager.get(URL).json() == {"results": []}


def test_royxat_tartibi_yangi_davr_birinchi(manager: APIClient, world: World) -> None:
    """Davr bo'yicha kamayish (`2026-H1` → `2026-Q2` → `2026-Q1`), bir xil davrda — `id` kamayish tartibida."""
    created = [
        create_draft(manager, [world.j1], period=period)
        for period in ("2026-Q1", "2026-H1", "2026-Q2", "2025-Y", "2026-Q3", "2026-Q2", "2025-Q4", "2026-Y", "2026-Q2")
    ]
    q2 = sorted((c["id"] for c in created if c["period"] == "2026-Q2"), reverse=True)
    result = listing(manager)
    assert [c["period"] for c in result] == [
        "2026-Y",
        "2026-Q3",
        "2026-H1",
        "2026-Q2",
        "2026-Q2",
        "2026-Q2",
        "2026-Q1",
        "2025-Y",
        "2025-Q4",
    ]
    assert [c["id"] for c in result if c["period"] == "2026-Q2"] == q2


def test_status_boyicha_filtr(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    active = create_published(manager, [world.j1], period="2026-Q2")
    closed = create_closed(manager, [world.j1], period="2026-Q3")
    assert [c["id"] for c in listing(manager, "?status=draft")] == [draft["id"]]
    assert [c["id"] for c in listing(manager, "?status=published")] == [active["id"]]
    assert [c["id"] for c in listing(manager, "?status=closed")] == [closed["id"]]


def test_davr_va_yil_boyicha_filtr(manager: APIClient, world: World) -> None:
    ids = {
        period: create_draft(manager, [world.j1], period=period)["id"] for period in ("2025-Q4", "2025-Y", "2026-Q1", "2026-H1", "2026-Y")
    }
    assert [c["id"] for c in listing(manager, "?period=2026-H1")] == [ids["2026-H1"]]
    assert [c["id"] for c in listing(manager, "?period=2024-Q1")] == []
    assert {c["id"] for c in listing(manager, "?year=2025")} == {ids["2025-Q4"], ids["2025-Y"]}
    assert {c["id"] for c in listing(manager, "?year=2026")} == {ids["2026-Q1"], ids["2026-H1"], ids["2026-Y"]}
    assert listing(manager, "?year=2030") == []
    assert [c["id"] for c in listing(manager, "?year=2026&period=2026-Y&status=draft")] == [ids["2026-Y"]]
    assert listing(manager, "?year=2025&period=2026-Y") == []


@pytest.mark.parametrize(
    "query",
    ["?status=yoq", "?status=archived", "?period=2026-Q5", "?period=yoq", "?year=1999", "?year=2101", "?year=abc", "?year=2026.5"],
)
def test_notogri_filtr_qiymati_400(manager: APIClient, world: World, query: str) -> None:
    create_draft(manager, [world.j1])
    assert_error(manager.get(URL + query), 400, "validation_error")


def test_nomalum_sorov_parametrlari_etiborga_olinmaydi(manager: APIClient, world: World) -> None:
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    create_published(manager, [world.j1], period="2026-Q2")
    assert listing(manager, "?nomalum=1&page=7&q=hisobot&sort=title") == listing(manager)
    assert [c["id"] for c in listing(manager, "?nomalum=1&status=draft")] == [draft["id"]]


def test_oqish_hech_narsani_ozgartirmaydi(manager: APIClient, world: World) -> None:
    campaign = close(manager, create_published(manager, [world.j1])["id"])
    before = database_state()
    listing(manager)
    listing(manager, "?status=closed&year=2026")
    fetch(manager, campaign["id"])
    assert database_state() == before
