"""Ball sozlamalari bo'yicha aniqlashtirishlar (testlar yozilayotganda topilgan noaniq joylar bo'yicha qarorlar).

Spetsifikatsiya: docs/campaigns-spec.md 10-bo'lim, «Ball sozlamalari (4)» xatboshisi: `errors.base`, `errors.version`;
matn maydoniga (`label`, `acceptedBy`) son → matn, mantiqiy qiymat → `400`; ixtiyoriy kalitlar sxemada «majburiy emas»;
«Yozuv o'chirilmaydi» — `ScoringSettingsNotDeletable`; e'lon oldi tekshiruvi joriy sozlamalar bilan o'tadi;
`/api/engine/meta` dagi `defaultSettings` seed qiymatlari bo'lib qoladi. Qolgan qarorlar (ixtiyoriy kalitlar yuborilmasa
javobda yo'q, o'zgarishsiz saqlashda `updatedAt` o'zgarmaydi, `DELETE` → `405`) — `test_scoring_settings.py` da.
"""

from __future__ import annotations

import copy
import inspect
from typing import Any

import pytest
from django.db import transaction
from rest_framework.response import Response
from rest_framework.test import APIClient

import engine
from apps.core.models import AuditLog
from apps.templates import services
from apps.templates.models import ScoringSettings, ScoringSettingsNotDeletable
from engine.seed import seed_scoring_settings

from .utils import assert_error, create_draft, publish, save, url_of

pytestmark = pytest.mark.django_db

URL = "/api/settings/scoring"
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
OPTIONAL_SEVERITY_KEYS = {"label", "blocksSubmit", "justifiable"}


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


def put(client: APIClient, body: dict[str, Any]) -> Response:
    return client.put(URL, body, format="json")


def saved(client: APIClient, body: dict[str, Any]) -> dict[str, Any]:
    r = put(client, body)
    assert r.status_code == 200, r.content
    return r.json()


def nine(settings: dict[str, Any]) -> dict[str, Any]:
    return {key: settings[key] for key in NINE}


def assert_rejected(client: APIClient, current: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """`400 validation_error`; hech narsa saqlanmagan va audit yozilmagan."""
    error = assert_error(put(client, body), 400, "validation_error")
    assert read(client) == current
    assert not AuditLog.objects.filter(action="settings.scoring_update").exists()
    return error


# ───────────── `errors` kalitlari ─────────────


@pytest.mark.parametrize("value", [0, -1, -0.5, "100", True, None, [100]], ids=repr)
def test_base_notogri_bolsa_errors_base(manager: APIClient, value: Any) -> None:
    current = read(manager)
    error = assert_rejected(manager, current, body_of(current, base=value))
    assert "base" in error["errors"], error


def test_version_yuborilmasa_errors_version(manager: APIClient) -> None:
    current = read(manager)
    body = body_of(current, perRuleCap=current["perRuleCap"] + 1)
    del body["version"]
    error = assert_rejected(manager, current, body)
    assert "version" in error["errors"], error


# ───────────── matn maydonlari: son → matn, mantiqiy → 400 ─────────────


@pytest.mark.parametrize(("value", "text"), [(5, "5"), (0, "0"), (1.5, "1.5")])
def test_label_ga_son_yuborilsa_matnga_aylantiriladi(manager: APIClient, value: Any, text: str) -> None:
    current = read(manager)
    body = body_of(current)
    body["severity"]["error"]["label"] = value
    result = saved(manager, body)
    assert result["severity"]["error"]["label"] == text
    assert read(manager)["severity"]["error"]["label"] == text


def test_accepted_by_ga_son_yuborilsa_matnga_aylantiriladi(manager: APIClient) -> None:
    current = read(manager)
    result = saved(manager, body_of(current, justification={"restoresPenaltyWhenAccepted": True, "acceptedBy": 7}))
    assert result["justification"] == {"restoresPenaltyWhenAccepted": True, "acceptedBy": "7"}


@pytest.mark.parametrize("value", [True, False])
def test_matn_maydoniga_mantiqiy_qiymat_rad_etiladi(manager: APIClient, value: bool) -> None:
    current = read(manager)
    with_label = body_of(current)
    with_label["severity"]["warning"]["label"] = value
    assert_rejected(manager, current, with_label)
    assert_rejected(manager, current, body_of(current, justification={"restoresPenaltyWhenAccepted": True, "acceptedBy": value}))


# ───────────── ixtiyoriy kalitlar sxemada «majburiy emas» ─────────────


def resolve(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in node or "allOf" in node:
        node = schema["components"]["schemas"][node["$ref"].split("/")[-1]] if "$ref" in node else node["allOf"][0]
    return node


@pytest.mark.parametrize("method", ["get", "put"])
def test_ixtiyoriy_kalitlar_javob_sxemasida_majburiy_emas(method: str) -> None:
    schema = APIClient().get("/api/schema", HTTP_ACCEPT="application/json").json()
    response = schema["paths"]["/api/settings/scoring"][method]["responses"]["200"]["content"]["application/json"]["schema"]
    settings = resolve(schema, response)

    severity = resolve(schema, settings["properties"]["severity"])
    assert set(severity["properties"]) == {"block", "error", "warning", "info"}
    for name in ("block", "error", "warning", "info"):
        level = resolve(schema, severity["properties"][name])
        assert set(level["properties"]) >= OPTIONAL_SEVERITY_KEYS, name
        assert not OPTIONAL_SEVERITY_KEYS & set(level.get("required", [])), name
        assert "penalty" in level.get("required", []), name

    justification = resolve(schema, settings["properties"]["justification"])
    assert "acceptedBy" in justification["properties"]
    assert "acceptedBy" not in justification.get("required", [])
    assert "restoresPenaltyWhenAccepted" in justification.get("required", [])


# ───────────── «Yozuv o'chirilmaydi» — model darajasida ham ─────────────


def test_sozlamalar_yozuvi_model_orqali_ham_ochirilmaydi(manager: APIClient) -> None:
    """`ScoringSettings.delete()` va queryset `delete()` → `ScoringSettingsNotDeletable` (`RuntimeError`)."""
    assert issubclass(ScoringSettingsNotDeletable, RuntimeError)
    current = saved(manager, body_of(read(manager), perRuleCap=21))

    with pytest.raises(ScoringSettingsNotDeletable), transaction.atomic():
        ScoringSettings.objects.get().delete()
    with pytest.raises(ScoringSettingsNotDeletable), transaction.atomic():
        ScoringSettings.objects.all().delete()
    with pytest.raises(ScoringSettingsNotDeletable), transaction.atomic():
        ScoringSettings.objects.filter(pk=1).delete()

    assert list(ScoringSettings.objects.values_list("pk", flat=True)) == [1]
    assert read(manager) == current  # o'zgartirilgan qiymatlar joyida (seed'ga qaytmagan)


# ───────────── e'lon oldi tekshiruvi joriy sozlamalar bilan ─────────────


@pytest.fixture
def precheck_settings(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """`engine.template_precheck` ni kuzatadi: har chaqiruvda unga uzatilgan `settings` shu ro'yxatga tushadi."""
    original = engine.template_precheck
    signature = inspect.signature(original)
    seen: list[dict[str, Any]] = []

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.append(signature.bind(*args, **kwargs).arguments.get("settings"))
        return original(*args, **kwargs)

    monkeypatch.setattr(engine, "template_precheck", spy)
    # servis funksiyani nomi bilan import qilgan bo'lsa — o'sha havola ham almashtiriladi
    monkeypatch.setattr(services, "template_precheck", spy, raising=False)
    return seen


def changed_settings(manager: APIClient) -> dict[str, Any]:
    """Global sozlamalarni seed'dan farqli qilib saqlaydi va yangi obyektni qaytaradi."""
    current = read(manager)
    severity = copy.deepcopy(current["severity"])
    severity["error"]["penalty"] = current["severity"]["error"]["penalty"] + 3
    result = saved(manager, body_of(current, perRuleCap=current["perRuleCap"] + 9, severity=severity))
    assert nine(result) != nine(seed_scoring_settings())
    return result


def assert_all_current(seen: list[dict[str, Any]], current: dict[str, Any]) -> None:
    assert seen, "e'lon oldi tekshiruvi `engine.template_precheck` ni chaqirmadi"
    for settings in seen:
        assert settings is not None
        assert nine(settings) == nine(current)


def test_precheck_endpointi_joriy_sozlamalar_bilan_otadi(manager: APIClient, precheck_settings: list[dict[str, Any]]) -> None:
    draft = create_draft(manager, "T1")
    current = changed_settings(manager)
    precheck_settings.clear()

    r = manager.get(url_of(draft["id"], "precheck"))
    assert r.status_code == 200, r.content
    assert_all_current(precheck_settings, current)


def test_saqlash_va_elon_qilishdagi_tekshiruv_ham_joriy_sozlamalar_bilan(
    manager: APIClient, precheck_settings: list[dict[str, Any]]
) -> None:
    draft = create_draft(manager, "T1")
    current = changed_settings(manager)
    precheck_settings.clear()

    saved_draft = save(manager, draft, title="Tahrirlangan shakl")["template"]  # javobdagi `precheck`
    assert_all_current(precheck_settings, current)

    precheck_settings.clear()
    assert publish(manager, draft["id"], revision=saved_draft["revision"])["status"] == "published"
    assert_all_current(precheck_settings, current)


def test_sozlamalar_qayta_ozgarsa_keyingi_tekshiruv_yangi_qiymatlarni_oladi(
    manager: APIClient, precheck_settings: list[dict[str, Any]]
) -> None:
    """Sozlamalar keshlanmaydi: har tekshiruv o'sha paytdagi yozuvdan o'qiydi."""
    draft = create_draft(manager, "T1")
    first = changed_settings(manager)
    assert manager.get(url_of(draft["id"], "precheck")).status_code == 200
    assert nine(precheck_settings[-1]) == nine(first)

    second = saved(manager, body_of(first, perRuleCap=first["perRuleCap"] + 1))
    assert manager.get(url_of(draft["id"], "precheck")).status_code == 200
    assert nine(precheck_settings[-1]) == nine(second)
    assert precheck_settings[-1]["perRuleCap"] == first["perRuleCap"] + 1


# ───────────── /api/engine/meta — seed standarti ─────────────


def test_engine_meta_default_settings_global_sozlama_ozgarsa_ham_seed_qiymatida(manager: APIClient) -> None:
    """`apps/engine_api` holatsiz: `defaultSettings` — seed qiymatlari, bazadagi global sozlamalar emas."""
    seed = seed_scoring_settings()
    before = manager.get("/api/engine/meta")
    assert before.status_code == 200, before.content
    assert nine(before.json()["defaultSettings"]) == nine(seed)

    current = changed_settings(manager)
    after = manager.get("/api/engine/meta")
    assert after.status_code == 200, after.content
    assert nine(after.json()["defaultSettings"]) == nine(seed)
    assert after.json()["defaultSettings"]["perRuleCap"] != current["perRuleCap"]
    assert after.json() == before.json()
