"""Global ball sozlamalari: `GET /api/settings/scoring`, `PUT /api/settings/scoring`, `scoring_settings.current()`.

Spetsifikatsiya: docs/campaigns-spec.md — 4-bo'lim (bitta yozuv, `pk = 1`; to'qqiz kalit jadvali; «Prototipdagi
`settingsProblems` qoidalari»; vaznlar yig'indisi), 4.1 (`GET`), 4.2 (`PUT`: to'liq almashtirish, ruxsat → tana → `version`,
audit `settings.scoring_update`), 8 (audit). Sozlamalarning e'longa ta'siri (`scoringSnapshot`) —
`apps/campaigns/tests/test_publish.py` da.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.test import APIClient

from apps.core.models import AuditLog, User
from apps.organizations.tests.utils import client_as
from apps.templates import scoring_settings, services
from apps.templates.models import ScoringSettings
from engine.seed import seed_scoring_settings

from .utils import MANAGER_LOGIN, archive, assert_error, make_template, text_of

pytestmark = pytest.mark.django_db

URL = "/api/settings/scoring"
SETTINGS_TYPE = "report_templates.scoringsettings"
#: to'qqiz kalit (4-bo'lim jadvali)
NINE = (
    "base",
    "severity",
    "perRuleCap",
    "emptyRequiredCell",
    "late",
    "returnedForRevision",
    "justification",
    "templateWeights",
    "qualityIndex",
)
DROP: Any = object()  # `changed()` da: kalitni olib tashlash belgisi


def read(client: APIClient) -> dict[str, Any]:
    r = client.get(URL)
    assert r.status_code == 200, r.content
    return r.json()


def body_of(current: dict[str, Any], **over: Any) -> dict[str, Any]:
    """`PUT` tanasi: joriy to'qqiz kalit (nusxasi) + `version`; `over` — almashtiriladigan yuqori darajadagi kalitlar."""
    body = {key: copy.deepcopy(current[key]) for key in NINE}
    body["version"] = current["version"]
    body.update(over)
    return body


def changed(current: dict[str, Any], path: str, value: Any) -> dict[str, Any]:
    """Joriy sozlamalardan `PUT` tanasi, `path` («severity.error.penalty») dagi qiymat almashtirilgan (yoki olib tashlangan)."""
    body = body_of(current)
    *parents, last = path.split(".")
    node = body
    for key in parents:
        node = node[key]
    if value is DROP:
        del node[last]
    else:
        node[last] = value
    return body


def put(client: APIClient, body: dict[str, Any]) -> Response:
    return client.put(URL, body, format="json")


def saved(client: APIClient, body: dict[str, Any]) -> dict[str, Any]:
    r = put(client, body)
    assert r.status_code == 200, r.content
    return r.json()


def nine(settings: dict[str, Any]) -> dict[str, Any]:
    return {key: settings[key] for key in NINE}


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def settings_audit() -> list[AuditLog]:
    return list(AuditLog.objects.filter(action="settings.scoring_update").order_by("id"))


def assert_rejected(client: APIClient, current: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """`400 validation_error`; hech narsa saqlanmagan va audit yozilmagan."""
    error = assert_error(put(client, body), 400, "validation_error")
    assert read(client) == current
    assert settings_audit() == []
    return error


# ───────────── GET /api/settings/scoring ─────────────


def test_birinchi_murojaatda_seed_qiymatlari_qaytadi(manager: APIClient) -> None:
    r = manager.get(URL)
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == {*NINE, "updatedAt", "version"}
    seed = seed_scoring_settings()
    for key in NINE:
        assert body[key] == seed[key], key
    assert body["version"] == 1
    parse_time(body["updatedAt"])


def test_bazada_bitta_yozuv_pk_1(manager: APIClient) -> None:
    for _ in range(3):
        read(manager)
    assert list(ScoringSettings.objects.values_list("pk", flat=True)) == [1]
    assert ScoringSettings.objects.get().version == 1


def test_updated_at_yozuvning_ozgartirilgan_vaqti(manager: APIClient) -> None:
    body = read(manager)
    stored = ScoringSettings.objects.get()
    assert parse_time(body["updatedAt"]) == stored.updated_at  # seed faylidagi sana emas


def test_oqish_hech_narsani_ozgartirmaydi_va_auditga_yozilmaydi(manager: APIClient) -> None:
    first = read(manager)
    before = AuditLog.objects.count()
    assert read(manager) == first
    assert read(manager) == first
    assert AuditLog.objects.count() == before
    assert ScoringSettings.objects.count() == 1


def test_barcha_rollar_oqiy_oladi(manager: APIClient, leader: APIClient, akm: APIClient) -> None:
    expected = read(manager)
    for client in (leader, akm):
        r = client.get(URL)
        assert r.status_code == 200, r.content
        assert r.json() == expected


def test_tizimga_kirmagan_mijoz_401(anonymous: APIClient) -> None:
    assert_error(anonymous.get(URL), 401, "not_authenticated")
    assert_error(anonymous.put(URL, {}, format="json"), 401, "not_authenticated")


def test_rol_tanlanmagan_bolsa_role_required() -> None:
    client = client_as("kopqirrali", ["manager", "leader"])  # ikki rol, hali tanlanmagan
    assert_error(client.get(URL), 403, "role_required")
    assert_error(client.put(URL, {}, format="json"), 403, "role_required")


# ───────────── PUT: muvaffaqiyat ─────────────


def test_boshqaruvchi_sozlamalarni_toliq_almashtiradi(manager: APIClient, leader: APIClient) -> None:
    current = read(manager)
    body = {
        "base": 120,
        "severity": {
            "block": {"penalty": 0, "label": "To'xtatuvchi", "blocksSubmit": True},
            "error": {"penalty": 6, "label": "Xato"},
            "warning": {"penalty": 1.5, "label": "Ogohlantirish", "justifiable": True},
            "info": {"penalty": 0},
        },
        "perRuleCap": 12,
        "emptyRequiredCell": {"penalty": 0.5, "cap": 8},
        "late": {"perDay": 3, "cap": 30, "graceDays": 1},
        "returnedForRevision": {"penalty": 4},
        "justification": {"restoresPenaltyWhenAccepted": False},
        "templateWeights": {"J1": 20, "J2": 0, "IR": 7.5},
        "qualityIndex": {"completeness": 0.25, "consistency": 0.5, "timeliness": 0.25},
        "version": current["version"],
    }
    r = put(manager, body)
    assert r.status_code == 200, r.content
    result = r.json()
    assert set(result) == {*NINE, "updatedAt", "version"}
    assert nine(result) == nine(body)  # to'liq almashtirildi: eski kalitlar (masalan boshqa shakl vaznlari) qolmagan
    assert result["version"] == current["version"] + 1
    assert parse_time(result["updatedAt"]) > parse_time(current["updatedAt"])
    assert timezone.now() - parse_time(result["updatedAt"]) < timedelta(minutes=1)

    assert read(manager) == result
    assert read(leader) == result
    assert ScoringSettings.objects.get().version == result["version"]
    assert ScoringSettings.objects.count() == 1


def test_butun_son_butunligicha_kasr_kasrligicha_qaytadi(manager: APIClient) -> None:
    current = read(manager)
    result = saved(manager, body_of(current, base=150, perRuleCap=12.5, late={"perDay": 1.5, "cap": 20, "graceDays": 0}))
    for value in (result["base"], result["late"]["cap"], result["late"]["graceDays"]):
        assert isinstance(value, int) and not isinstance(value, bool)
    assert (result["base"], result["perRuleCap"], result["late"]["perDay"]) == (150, 12.5, 1.5)
    again = read(manager)
    assert isinstance(again["base"], int) and isinstance(again["perRuleCap"], float)


def test_ketma_ket_saqlashlar_versionni_bittadan_oshiradi(manager: APIClient) -> None:
    current = read(manager)
    first = saved(manager, body_of(current, perRuleCap=20))
    second = saved(manager, body_of(first, perRuleCap=25))
    assert (first["version"], second["version"]) == (current["version"] + 1, current["version"] + 2)
    assert read(manager)["perRuleCap"] == 25


def test_ozgarishsiz_saqlash_versionni_oshirmaydi_va_auditga_yozilmaydi(manager: APIClient) -> None:
    current = read(manager)
    r = put(manager, body_of(current))
    assert r.status_code == 200, r.content
    assert r.json() == current  # `version` ham, `updatedAt` ham o'sha
    assert read(manager) == current
    assert settings_audit() == []


def test_nol_qiymatlar_qabul_qilinadi(manager: APIClient) -> None:
    current = read(manager)
    zeros = body_of(
        current,
        perRuleCap=0,
        emptyRequiredCell={"penalty": 0, "cap": 0},
        late={"perDay": 0, "cap": 0, "graceDays": 0},
        returnedForRevision={"penalty": 0},
        qualityIndex={"completeness": 0, "consistency": 1, "timeliness": 0},
    )
    for name in zeros["severity"]:
        zeros["severity"][name]["penalty"] = 0
    result = saved(manager, zeros)
    assert nine(result) == nine(zeros)


@pytest.mark.parametrize(
    "shares",
    [
        {"completeness": 0.3334, "consistency": 0.3333, "timeliness": 0.3333},
        {"completeness": 0.3, "consistency": 0.5, "timeliness": 0.2005},
        {"completeness": 0.3, "consistency": 0.5, "timeliness": 0.1995},
        {"completeness": 1, "consistency": 0, "timeliness": 0},
    ],
    ids=["uchdan-bir", "1.0005", "0.9995", "bitta-ulush"],
)
def test_sifat_indeksi_yigindisi_mingdan_bir_aniqlikda_1(manager: APIClient, shares: dict[str, float]) -> None:
    current = read(manager)
    assert saved(manager, body_of(current, qualityIndex=shares))["qualityIndex"] == shares


# ───────────── PUT: version va tekshiruvlar tartibi ─────────────


def test_eskirgan_version_toqnashuv_hech_narsa_saqlanmaydi(manager: APIClient) -> None:
    original = read(manager)
    current = saved(manager, body_of(original, perRuleCap=20))
    audit_before = len(settings_audit())

    for version in (original["version"], current["version"] + 1, current["version"] + 40):
        assert_error(put(manager, {**body_of(current, perRuleCap=30), "version": version}), 409, "conflict")
    assert read(manager) == current
    assert len(settings_audit()) == audit_before


def test_eskirgan_version_qiymatlar_bir_xil_bolsa_ham_toqnashuv(manager: APIClient) -> None:
    """Versiya tekshiruvi o'zgarishni aniqlashdan oldin: «o'zgarmagan → 200» eskirgan nusxaga tegishli emas."""
    original = read(manager)
    current = saved(manager, body_of(original, perRuleCap=20))
    assert_error(put(manager, {**body_of(current), "version": original["version"]}), 409, "conflict")
    assert read(manager) == current


def test_version_majburiy(manager: APIClient) -> None:
    current = read(manager)
    body = body_of(current, perRuleCap=20)
    del body["version"]
    assert_rejected(manager, current, body)


@pytest.mark.parametrize("version", [None, 1.5, "bir", [1]], ids=["null", "kasr", "matn", "royxat"])
def test_version_butun_son_bolishi_shart(manager: APIClient, version: Any) -> None:
    current = read(manager)
    assert_rejected(manager, current, {**body_of(current, perRuleCap=20), "version": version})


def test_tartib_tana_versiondan_oldin_tekshiriladi(manager: APIClient) -> None:
    """Noto'g'ri tana + eskirgan version → `400` (`409` emas)."""
    current = read(manager)
    stale = {"version": current["version"] + 5}
    assert_rejected(manager, current, {**body_of(current, perRuleCap=-1), **stale})
    assert_rejected(manager, current, {**body_of(current), "nomalum": 1, **stale})
    missing = {**body_of(current), **stale}
    del missing["late"]
    assert_rejected(manager, current, missing)


@pytest.mark.parametrize("role", ["leader", "akm"])
def test_rahbar_va_akm_ozgartira_olmaydi(request: pytest.FixtureRequest, manager: APIClient, role: str) -> None:
    client: APIClient = request.getfixturevalue(role)
    current = read(manager)
    assert_error(put(client, body_of(current, perRuleCap=99)), 403, "permission_denied")
    # ruxsat tanadan oldin tekshiriladi: noto'g'ri tana ham, eskirgan version ham — o'sha 403
    assert_error(put(client, {}), 403, "permission_denied")
    assert_error(put(client, {**body_of(current), "version": 99}), 403, "permission_denied")
    assert read(manager) == current
    assert settings_audit() == []


@pytest.mark.parametrize("method", ["post", "patch", "delete"])
def test_faqat_get_va_put(manager: APIClient, method: str) -> None:
    """5-bo'lim jadvali: sozlamalar yaratilmaydi, qisman o'zgartirilmaydi va o'chirilmaydi."""
    current = read(manager)
    r = getattr(manager, method)(URL, body_of(current, perRuleCap=99), format="json")
    assert r.status_code == 405, r.content
    assert read(manager) == current
    assert ScoringSettings.objects.count() == 1


# ───────────── PUT: tana tuzilmasi ─────────────


@pytest.mark.parametrize("key", NINE)
def test_toqqiz_kalitning_har_biri_majburiy(manager: APIClient, key: str) -> None:
    current = read(manager)
    body = body_of(current)
    del body[key]
    assert_rejected(manager, current, body)


def test_bosh_tana_rad_etiladi(manager: APIClient) -> None:
    current = read(manager)
    assert_rejected(manager, current, {})
    assert_rejected(manager, current, {"version": current["version"]})


@pytest.mark.parametrize(
    "extra",
    [{"updatedAt": "2026-01-10T09:00:00+05:00"}, {"nomalum": 1}, {"id": 1}, {"weights": {}}, {"scoring": {}}],
    ids=["updatedAt", "nomalum", "id", "weights", "scoring"],
)
def test_yuqori_darajadagi_nomalum_kalit_rad_etiladi(manager: APIClient, extra: dict[str, Any]) -> None:
    current = read(manager)
    assert_rejected(manager, current, {**body_of(current, perRuleCap=20), **extra})


@pytest.mark.parametrize(
    "path",
    [
        "severity.fatal",
        "severity.error.nomalum",
        "severity.block.enabled",
        "emptyRequiredCell.nomalum",
        "late.perHour",
        "returnedForRevision.cap",
        "justification.nomalum",
        "qualityIndex.accuracy",
    ],
)
def test_ichki_darajadagi_nomalum_kalit_rad_etiladi(manager: APIClient, path: str) -> None:
    """Jadvalda ko'rsatilmagan kalit (har qanday darajada) → `400`."""
    current = read(manager)
    value: Any = {"penalty": 1} if path == "severity.fatal" else 1
    assert_rejected(manager, current, changed(current, path, value))


@pytest.mark.parametrize(
    "path",
    [
        "severity.block",
        "severity.error",
        "severity.warning",
        "severity.info",
        "severity.error.penalty",
        "emptyRequiredCell.penalty",
        "emptyRequiredCell.cap",
        "late.perDay",
        "late.cap",
        "late.graceDays",
        "returnedForRevision.penalty",
        "justification.restoresPenaltyWhenAccepted",
        "qualityIndex.completeness",
        "qualityIndex.consistency",
        "qualityIndex.timeliness",
    ],
)
def test_ichki_majburiy_kalit_tushib_qolsa_rad_etiladi(manager: APIClient, path: str) -> None:
    current = read(manager)
    assert_rejected(manager, current, changed(current, path, DROP))


def test_ixtiyoriy_kalitlarsiz_ham_saqlanadi(manager: APIClient) -> None:
    """`label`, `blocksSubmit`, `justifiable`, `acceptedBy` — ixtiyoriy (jadvalda `?` bilan)."""
    current = read(manager)
    body = body_of(
        current,
        severity={name: {"penalty": 1} for name in ("block", "error", "warning", "info")},
        justification={"restoresPenaltyWhenAccepted": True},
    )
    result = saved(manager, body)
    assert result["severity"] == body["severity"]
    assert result["justification"] == body["justification"]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("base", "100"),
        ("base", True),
        ("base", None),
        ("base", [100]),
        ("perRuleCap", "15"),
        ("perRuleCap", False),
        ("perRuleCap", None),
        ("perRuleCap", {"value": 15}),
        ("severity", [1, 2, 3, 4]),
        ("severity.error", 5),
        ("severity.error.penalty", "5"),
        ("severity.error.penalty", True),
        ("severity.warning.penalty", None),
        ("severity.error.label", ["Xato"]),
        ("severity.error.label", "x" * 101),
        ("severity.block.blocksSubmit", "balki"),
        ("severity.warning.justifiable", "balki"),
        ("emptyRequiredCell", 1),
        ("emptyRequiredCell.penalty", "1"),
        ("emptyRequiredCell.cap", True),
        ("late", [2, 20, 0]),
        ("late.perDay", "2"),
        ("late.graceDays", None),
        ("returnedForRevision", 5),
        ("returnedForRevision.penalty", "5"),
        ("justification", True),
        ("justification.restoresPenaltyWhenAccepted", "balki"),
        ("justification.acceptedBy", {"role": "manager"}),
        ("justification.acceptedBy", "x" * 101),
        ("templateWeights", [15, 15]),
        ("templateWeights.J1", "15"),
        ("templateWeights.J1", True),
        ("templateWeights.J1", None),
        ("qualityIndex", 1),
        ("qualityIndex.completeness", "0.3"),
        ("qualityIndex.timeliness", False),
    ],
)
def test_notogri_turdagi_qiymat_rad_etiladi(manager: APIClient, path: str, value: Any) -> None:
    """«Son» — JSON soni (matn yoki `true`/`false` emas); `label`/`acceptedBy` — ≤ 100 belgili matn; bayroqlar — mantiqiy."""
    current = read(manager)
    assert_rejected(manager, current, changed(current, path, value))


@pytest.mark.parametrize("value", [0, -1, -0.5])
def test_base_musbat_bolishi_shart(manager: APIClient, value: float) -> None:
    current = read(manager)
    assert_rejected(manager, current, body_of(current, base=value))
    assert saved(manager, body_of(current, base=0.5))["base"] == 0.5


def test_label_va_accepted_by_100_belgigacha(manager: APIClient) -> None:
    current = read(manager)
    body = changed(current, "severity.error.label", "x" * 100)
    body["justification"] = {"restoresPenaltyWhenAccepted": True, "acceptedBy": "y" * 100}
    result = saved(manager, body)
    assert result["severity"]["error"]["label"] == "x" * 100
    assert result["justification"]["acceptedBy"] == "y" * 100


@pytest.mark.parametrize("code", ["j1", "1J", "J-1", "J 1", "", "A234567890123", "Ж1"], ids=repr)
def test_shakl_vazni_kaliti_shakl_kodi_formatida_bolishi_shart(manager: APIClient, code: str) -> None:
    current = read(manager)
    assert_rejected(manager, current, body_of(current, templateWeights={"J1": 15, code: 10}))


def test_shakl_vaznlari_200_tagacha(manager: APIClient) -> None:
    current = read(manager)
    assert_rejected(manager, current, body_of(current, templateWeights={f"A{n}": 1 for n in range(201)}))
    exactly = {f"A{n}": 1 for n in range(200)}
    assert saved(manager, body_of(current, templateWeights=exactly))["templateWeights"] == exactly


def test_shakl_vazni_kaliti_12_belgigacha(manager: APIClient) -> None:
    current = read(manager)
    weights = {"A23456789012": 3, "Z": 1}
    assert saved(manager, body_of(current, templateWeights=weights))["templateWeights"] == weights


# ───────────── PUT: prototipdagi `settingsProblems` qoidalari ─────────────

NEGATIVE_PENALTY = "Cheklov va jarimalar manfiy bo'lishi mumkin emas"

PROBLEMS: list[tuple[str, Any, str, str]] = [
    # (yo'l, qiymat, `errors` kaliti, xabar bo'lagi)
    ("severity.block.penalty", -1, "severity", "Jiddiylik ayirmalari manfiy bo'lishi mumkin emas"),
    ("severity.error.penalty", -0.5, "severity", "Jiddiylik ayirmalari manfiy bo'lishi mumkin emas"),
    ("severity.warning.penalty", -2, "severity", "Jiddiylik ayirmalari manfiy bo'lishi mumkin emas"),
    ("severity.info.penalty", -1, "severity", "Jiddiylik ayirmalari manfiy bo'lishi mumkin emas"),
    ("perRuleCap", -1, "perRuleCap", NEGATIVE_PENALTY),
    ("emptyRequiredCell.penalty", -1, "emptyRequiredCell", NEGATIVE_PENALTY),
    ("emptyRequiredCell.cap", -0.1, "emptyRequiredCell", NEGATIVE_PENALTY),
    ("late.perDay", -2, "late", NEGATIVE_PENALTY),
    ("late.cap", -20, "late", NEGATIVE_PENALTY),
    ("late.graceDays", -1, "late", NEGATIVE_PENALTY),
    ("returnedForRevision.penalty", -5, "returnedForRevision", NEGATIVE_PENALTY),
    ("templateWeights.J1", -1, "templateWeights", "Shakl vazni manfiy bo'lishi mumkin emas"),
    (
        "qualityIndex",
        {"completeness": -0.1, "consistency": 0.6, "timeliness": 0.5},
        "qualityIndex",
        "Sifat indeksi ulushlari manfiy bo'lishi mumkin emas",
    ),
    (
        "qualityIndex",
        {"completeness": 0.3, "consistency": 0.45, "timeliness": 0.2},
        "qualityIndex",
        "Sifat indeksi ulushlari yig'indisi 1 bo'lishi kerak",
    ),
    (
        "qualityIndex",
        {"completeness": 0.3, "consistency": 0.5, "timeliness": 0.202},
        "qualityIndex",
        "Sifat indeksi ulushlari yig'indisi 1 bo'lishi kerak",
    ),
    (
        "qualityIndex",
        {"completeness": 0.3, "consistency": 0.5, "timeliness": 0.198},
        "qualityIndex",
        "Sifat indeksi ulushlari yig'indisi 1 bo'lishi kerak",
    ),
    (
        "qualityIndex",
        {"completeness": 0, "consistency": 0, "timeliness": 0},
        "qualityIndex",
        "Sifat indeksi ulushlari yig'indisi 1 bo'lishi kerak",
    ),
]


@pytest.mark.parametrize(("path", "value", "key", "message"), PROBLEMS, ids=[f"{p[0]}={p[1]}" for p in PROBLEMS])
def test_sozlama_qoidasi_buzilsa_400_va_errors_kaliti_maydon_nomi(
    manager: APIClient, path: str, value: Any, key: str, message: str
) -> None:
    current = read(manager)
    error = assert_rejected(manager, current, changed(current, path, value))
    assert key in error["errors"], error
    assert message in text_of(error["errors"][key])


def test_sifat_indeksi_xabarida_joriy_yigindi(manager: APIClient) -> None:
    """«Sifat indeksi ulushlari yig'indisi 1 bo'lishi kerak (hozir 0.95)»."""
    current = read(manager)
    body = body_of(current, qualityIndex={"completeness": 0.3, "consistency": 0.45, "timeliness": 0.2})
    error = assert_rejected(manager, current, body)
    assert "(hozir 0.95)" in text_of(error["errors"]["qualityIndex"])


# ───────────── PUT: e'lon qilingan shakllar vaznlari yig'indisi ─────────────

ZERO_SUM = "Shakllar vaznlari yig'indisi 0 dan katta bo'lishi kerak"


def test_elon_qilingan_shakllar_vaznlari_yigindisi_nol_bolsa_rad_etiladi(manager: APIClient) -> None:
    make_template("T1", status="published")
    make_template("T2", status="published")
    current = read(manager)
    error = assert_rejected(manager, current, body_of(current, templateWeights={"T1": 0, "T2": 0}))
    assert ZERO_SUM in text_of(error["errors"]["templateWeights"])


def test_vazni_berilmagan_elon_qilingan_shakl_standart_10_bilan_hisoblanadi(manager: APIClient) -> None:
    make_template("T1", status="published")
    make_template("T2", status="published")
    current = read(manager)
    weights = {"T1": 0}  # T2 vazni berilmagan — standart 10, yig'indi 10
    assert saved(manager, body_of(current, templateWeights=weights))["templateWeights"] == weights


def test_bosh_vaznlar_elon_qilingan_shakllar_bolsa_ham_qabul_qilinadi(manager: APIClient) -> None:
    make_template("T1", status="published")
    current = read(manager)
    assert saved(manager, body_of(current, templateWeights={}))["templateWeights"] == {}


def test_yigindiga_faqat_elon_qilingan_shakllar_kiradi(manager: APIClient) -> None:
    """Qoralama va arxiv shakllarning (yoki bazada yo'q kodlarning) vazni yig'indini qutqarmaydi."""
    make_template("T1", status="published")
    make_template("T2", status="draft")
    make_template("T3", status="archived")
    current = read(manager)
    error = assert_rejected(manager, current, body_of(current, templateWeights={"T1": 0, "T2": 50, "T3": 50, "T9": 50}))
    assert ZERO_SUM in text_of(error["errors"]["templateWeights"])

    weights = {"T1": 0.5, "T2": 0, "T3": 0}
    assert saved(manager, body_of(current, templateWeights=weights))["templateWeights"] == weights


def test_bir_kodning_arxiv_va_elon_qilingan_versiyalari_bir_marta_hisoblanadi(manager: APIClient) -> None:
    make_template("T1", status="archived", number=1)
    make_template("T1", status="published", number=2)
    current = read(manager)
    error = assert_rejected(manager, current, body_of(current, templateWeights={"T1": 0}))
    assert ZERO_SUM in text_of(error["errors"]["templateWeights"])


@pytest.mark.parametrize(
    "statuses", [(), ("draft",), ("archived",), ("draft", "archived")], ids=["shakl-yoq", "qoralama", "arxiv", "qoralama+arxiv"]
)
def test_elon_qilingan_shakl_bolmasa_yigindi_tekshirilmaydi(manager: APIClient, statuses: tuple[str, ...]) -> None:
    for index, status in enumerate(statuses, start=1):
        make_template(f"T{index}", status=status)
    current = read(manager)
    weights = {"T1": 0, "T2": 0}
    assert saved(manager, body_of(current, templateWeights=weights))["templateWeights"] == weights


def test_shakl_arxivlangach_nol_vaznlar_qabul_qilinadi(manager: APIClient) -> None:
    only = make_template("T1", status="published")
    current = read(manager)
    assert_rejected(manager, current, body_of(current, templateWeights={"T1": 0}))
    archive(manager, only.pk)
    assert saved(manager, body_of(current, templateWeights={"T1": 0}))["templateWeights"] == {"T1": 0}


# ───────────── audit ─────────────


def test_ozgarish_auditga_faqat_ozgargan_kalitlar_bilan_yoziladi(manager: APIClient) -> None:
    current = read(manager)
    late = {"perDay": 3, "cap": 30, "graceDays": 2}
    saved(manager, body_of(current, perRuleCap=current["perRuleCap"] + 5, late=late))

    (entry,) = settings_audit()
    assert (entry.object_type, entry.object_id) == (SETTINGS_TYPE, "1")
    assert entry.actor_id == User.objects.get(login=MANAGER_LOGIN).pk
    assert entry.role == "manager"
    assert entry.before == {"perRuleCap": current["perRuleCap"], "late": current["late"]}
    assert entry.after == {"perRuleCap": current["perRuleCap"] + 5, "late": late}


def test_har_bir_ozgarish_alohida_audit_yozuvi(manager: APIClient) -> None:
    current = read(manager)
    first = saved(manager, body_of(current, base=110))
    saved(manager, body_of(first))  # o'zgarishsiz — yozuv yo'q
    saved(manager, body_of(first, base=120, returnedForRevision={"penalty": 1}))

    entries = settings_audit()
    assert [(e.before, e.after) for e in entries] == [
        ({"base": current["base"]}, {"base": 110}),
        ({"base": 110, "returnedForRevision": current["returnedForRevision"]}, {"base": 120, "returnedForRevision": {"penalty": 1}}),
    ]


def test_rad_etilgan_ozgarish_auditga_yozilmaydi(manager: APIClient, leader: APIClient) -> None:
    current = read(manager)
    before = AuditLog.objects.count()
    assert put(manager, body_of(current, perRuleCap=-1)).status_code == 400
    assert put(manager, {**body_of(current, perRuleCap=20), "version": current["version"] + 1}).status_code == 409
    assert put(leader, body_of(current, perRuleCap=20)).status_code == 403
    assert AuditLog.objects.count() == before
    assert read(manager) == current


# ───────────── Python shartnomasi: `scoring_settings.current()`, `services.default_settings()` ─────────────


def test_current_toqqiz_kalit_va_updated_at_qaytaradi(manager: APIClient) -> None:
    api = read(manager)
    current = scoring_settings.current()
    assert set(current) == {*NINE, "updatedAt"}
    assert nine(current) == nine(api)


def test_current_yozuv_bolmasa_seed_qiymatlari_bilan_yaratadi(db: None) -> None:
    current = scoring_settings.current()
    assert nine(current) == nine(seed_scoring_settings())
    assert list(ScoringSettings.objects.values_list("pk", "version")) == [(1, 1)]
    assert nine(scoring_settings.current()) == nine(current)
    assert ScoringSettings.objects.count() == 1


def test_current_saqlangan_ozgarishni_korsatadi(manager: APIClient) -> None:
    before = read(manager)
    late = {"perDay": 4, "cap": 40, "graceDays": 2}
    result = saved(manager, body_of(before, perRuleCap=33, late=late))
    current = scoring_settings.current()
    assert (current["perRuleCap"], current["late"]) == (33, late)
    assert nine(current) == nine(result)


def test_default_settings_joriy_yozuvdan_oqiydi(manager: APIClient) -> None:
    """E'lon oldi tekshiruvi joriy sozlamalar bilan ishlaydi: `services.default_settings()` endi seed'dan emas, bazadan."""
    before = read(manager)
    assert nine(services.default_settings()) == nine(before)

    severity = copy.deepcopy(before["severity"])
    severity["error"]["penalty"] = before["severity"]["error"]["penalty"] + 3
    saved(manager, body_of(before, perRuleCap=before["perRuleCap"] + 9, severity=severity))

    after = services.default_settings()
    assert after["perRuleCap"] == before["perRuleCap"] + 9
    assert after["severity"]["error"]["penalty"] == before["severity"]["error"]["penalty"] + 3
    assert nine(after) == nine(read(manager))


# ───────────── baza cheklovi ─────────────


def test_baza_ikkinchi_yozuvga_yol_qoymaydi(manager: APIClient) -> None:
    """Bitta yozuv (`pk = 1`) — baza cheklovi bilan: menejer va `save()` ni chetlab o'tgan `INSERT` ham rad etiladi."""
    read(manager)
    stored = ScoringSettings.objects.get()
    values = {field.attname: getattr(stored, field.attname) for field in ScoringSettings._meta.concrete_fields}
    values[ScoringSettings._meta.pk.attname] = 2
    with pytest.raises(IntegrityError), transaction.atomic():
        QuerySet(model=ScoringSettings).bulk_create([ScoringSettings(**values)])
    assert list(ScoringSettings.objects.values_list("pk", flat=True)) == [1]
