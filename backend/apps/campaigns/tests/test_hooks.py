"""Ilgaklar (6- va 8-bosqich ulanadigan joy): `apps/campaigns/hooks.py`.

Spetsifikatsiya: docs/campaigns-spec.md — 7-bo'lim (ilgaklar jadvali: modul orqali, amal tranzaksiyasi ichida, holat
o'zgarganidan keyin, har amalda bir marta chaqiriladi), 5.5 (`on_published(campaign, plan)`; ilgak xato bersa butun amal
bekor bo'ladi), 5.6 (`on_extended(campaign, extension)`), 5.8 (`on_closed(campaign)`), 5.9 (`on_reminded` → `delivered`;
`count = 0` da chaqirilmaydi), 5.7 / 5.9 (`remaining_org_ids` — «ishi qolgan» tashkilotlar), 0-bo'lim jadvali.

Ilgaklar `monkeypatch.setattr(hooks, "…", …)` bilan almashtiriladi — servislar ularni modul orqali chaqirgani uchun.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.campaigns import coverage, hooks

from .utils import (
    DAY,
    DEADLINE,
    MISSING_ID,
    World,
    assert_error,
    audit_actions,
    campaign_audit,
    campaign_obj,
    close,
    close_preview,
    create_draft,
    create_published,
    database_state,
    extend,
    extension_body,
    fetch,
    iso,
    patch,
    post_close,
    post_extend,
    post_remind,
    publish,
    url_of,
)

pytestmark = pytest.mark.django_db

ACTION_HOOKS = ("on_published", "on_extended", "on_closed", "on_reminded")


class HookFailed(Exception):
    """Keyingi bosqich kodi (hisobotlar, bildirishnomalar) xato berganini taqlid qiladi."""


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Beshala ilgakni yozib boruvchi nusxalar bilan almashtiradi; chaqiruvlar tartib bilan shu ro'yxatga tushadi."""
    log: list[dict[str, Any]] = []

    def on_published(campaign: Any, plan: Any) -> None:
        log.append(
            {
                "hook": "on_published",
                "campaign": campaign.pk,
                "status": campaign.status,
                "snapshot": campaign.scoring_snapshot,
                "pairs": list(plan.pairs),
                "org_ids": list(plan.org_ids),
                "reports": plan.reports,
            }
        )

    def on_extended(campaign: Any, extension: Any) -> None:
        log.append(
            {
                "hook": "on_extended",
                "campaign": campaign.pk,
                "status": campaign.status,
                "campaign_deadline": campaign.deadline,
                "extension": extension.pk,
                "extension_campaign": extension.campaign_id,
                "org_id": extension.organization_id,
                "deadline": extension.deadline,
                "previous_deadline": extension.previous_deadline,
                "reason": extension.reason,
            }
        )

    def on_closed(campaign: Any) -> None:
        log.append({"hook": "on_closed", "campaign": campaign.pk, "status": campaign.status, "closed_at": campaign.closed_at})

    def on_reminded(campaign: Any, org_ids: Any) -> bool:
        log.append({"hook": "on_reminded", "campaign": campaign.pk, "status": campaign.status, "org_ids": list(org_ids)})
        return False

    def remaining_org_ids(campaign: Any, org_ids: Any) -> list[int]:
        log.append({"hook": "remaining_org_ids", "campaign": campaign.pk, "org_ids": list(org_ids)})
        return list(org_ids)

    for fake in (on_published, on_extended, on_closed, on_reminded, remaining_org_ids):
        monkeypatch.setattr(hooks, fake.__name__, fake)
    return log


def action_calls(log: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Amal ilgaklari chaqiruvlari (`remaining_org_ids` — so'rov, amal emas — bundan mustasno)."""
    return [call for call in log if call["hook"] in ACTION_HOOKS]


def far_deadline() -> datetime:
    """Hozirgi (haqiqiy) vaqtdan ancha keyingi muddat — «muddati hali tugamagan» holatlar uchun."""
    return timezone.now().replace(microsecond=0) + 30 * DAY


def pending_campaign(manager: APIClient, world: World) -> tuple[dict[str, Any], datetime]:
    """Faol e'lon, umumiy muddati 30 kundan keyin; qaytaradi: (e'lon, umumiy muddat)."""
    deadline = far_deadline()
    campaign = create_published(manager, [world.j1, world.j2], opensAt=iso(deadline - 40 * DAY), deadline=iso(deadline))
    return campaign, deadline


# ───────────── standart ilgaklar (hozircha hech narsa qilmaydi) ─────────────


def test_standart_ilgaklar_takror_chaqirilsa_hech_narsani_buzmaydi(manager: APIClient, world: World) -> None:
    """Hisobotlar qismi ulangan (6-bosqich): `on_published` bor juftlikni qayta yaratmaydi, `on_extended` — `missed` yo'q
    bo'lsa hech narsa qilmaydi; bildirishnoma qismi hali yo'q (`on_reminded` → False)."""
    campaign = extend(manager, create_published(manager, [world.j1, world.j2])["id"], world.tree.kosonsoy.pk, DEADLINE + DAY)
    obj = campaign_obj(campaign["id"])
    org_ids = [world.tree.kosonsoy.pk, world.tree.chust.pk, world.tree.namangan.pk]
    before = database_state()

    assert hooks.on_published(obj, coverage.plan(obj)) is None
    assert hooks.on_extended(obj, obj.extensions.get()) is None
    assert hooks.on_reminded(obj, org_ids) is False  # bildirishnomalar moduli yo'q — hech narsa yozilmagan
    assert list(hooks.remaining_org_ids(obj, org_ids)) == org_ids  # hammasining yuborilmagan hisoboti bor
    assert len(hooks.report_rows(obj)) == 8
    assert list(hooks.remaining_org_ids(obj, [])) == []

    assert database_state() == before
    assert fetch(manager, campaign["id"]) == campaign


# ───────────── on_published ─────────────


def test_on_published_bir_marta_elon_va_reja_bilan_chaqiriladi(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    t = world.tree
    draft = create_draft(manager, [world.j1, world.j2], audience={"levels": ["region", "district"], "regionIds": [t.nm.pk]})
    assert action_calls(calls) == []  # yaratish ilgak chaqirmaydi

    assert publish(manager, draft["id"])["status"] == "published"
    (call,) = action_calls(calls)
    assert (call["hook"], call["campaign"]) == ("on_published", draft["id"])
    assert call["status"] == "published"  # holat o'zgarganidan keyin
    assert call["snapshot"] is not None  # sozlamalar ham allaqachon qotirilgan
    assert call["pairs"] == [
        (t.namangan.pk, world.j1.pk),
        (t.namangan.pk, world.j2.pk),
        (t.chust.pk, world.j1.pk),
        (t.kosonsoy.pk, world.j1.pk),
    ]
    assert call["org_ids"] == [t.namangan.pk, t.chust.pk, t.kosonsoy.pk]
    assert call["reports"] == 4


def test_on_published_rejasi_coverage_plan_bilan_bir_xil(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    draft = create_draft(manager, [world.j1, world.j2])
    publish(manager, draft["id"])
    (call,) = action_calls(calls)
    plan = coverage.plan(campaign_obj(draft["id"]))
    assert (call["pairs"], call["org_ids"], call["reports"]) == (list(plan.pairs), list(plan.org_ids), plan.reports)
    assert call["reports"] == 8


def test_on_published_xato_bersa_elon_qoralamaligicha_qoladi_va_audit_yozilmaydi(
    manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ilgak amal tranzaksiyasi ichida: u xato bersa butun e'lon qilish bekor bo'ladi (5.5)."""
    draft = create_draft(manager, [world.j1, world.j2])
    before = database_state()
    seen: list[int] = []

    def failing(campaign: Any, plan: Any) -> None:
        seen.append(campaign.pk)
        raise HookFailed("hisobotlarni yaratib bo'lmadi")

    monkeypatch.setattr(hooks, "on_published", failing)
    manager.raise_request_exception = False  # kutilmagan xato — 500 javob sifatida
    r = manager.post(url_of(draft["id"], "publish"))
    assert r.status_code >= 400, r.content
    assert seen == [draft["id"]]

    assert fetch(manager, draft["id"]) == draft  # `status`, `version`, `scoringSnapshot`, `publishedAt` — hammasi avvalgidek
    assert database_state() == before
    assert "campaign.publish" not in audit_actions()

    # ilgak tuzalgach — o'sha qoralama e'lon qilinadi
    monkeypatch.setattr(hooks, "on_published", lambda campaign, plan: None)
    assert publish(manager, draft["id"])["status"] == "published"
    assert audit_actions(draft["id"]) == ["campaign.create", "campaign.publish"]


def test_rad_etilgan_elon_qilishda_ilgak_chaqirilmaydi(
    manager: APIClient, leader: APIClient, world: World, calls: list[dict[str, Any]]
) -> None:
    empty = create_draft(manager, [world.j2], period="2026-Q1", audience={"levels": ["district"]})  # qamrov bo'sh
    taken = create_draft(manager, [world.j1], period="2026-Q2")
    holder = create_published(manager, [world.j1], period="2026-Q2")
    fresh = create_draft(manager, [world.j1], period="2026-Q3")
    calls.clear()

    assert_error(manager.post(url_of(empty["id"], "publish")), 409, "invalid_state")
    assert_error(manager.post(url_of(taken["id"], "publish")), 409, "invalid_state")
    assert_error(manager.post(url_of(holder["id"], "publish")), 409, "invalid_state")
    assert_error(manager.post(url_of(fresh["id"], "publish"), {"version": 99}, format="json"), 409, "conflict")
    assert_error(manager.post(url_of(fresh["id"], "publish"), {"nomalum": 1}, format="json"), 400, "validation_error")
    assert_error(manager.post(url_of(MISSING_ID, "publish")), 404, "not_found")
    assert_error(leader.post(url_of(fresh["id"], "publish")), 403, "permission_denied")
    assert action_calls(calls) == []


# ───────────── on_extended ─────────────


def test_on_extended_umumiy_uzaytirishda(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    campaign = create_published(manager, [world.j1])
    calls.clear()
    body = extend(manager, campaign["id"], None, DEADLINE + 5 * DAY, "Bayram kunlari tufayli")

    (call,) = action_calls(calls)
    (extension,) = body["extensions"]
    assert (call["hook"], call["campaign"], call["status"]) == ("on_extended", campaign["id"], "published")
    assert (call["extension"], call["extension_campaign"]) == (extension["id"], campaign["id"])
    assert (call["org_id"], call["deadline"], call["previous_deadline"]) == (None, DEADLINE + 5 * DAY, DEADLINE)
    assert call["reason"] == "Bayram kunlari tufayli"
    assert call["campaign_deadline"] == DEADLINE + 5 * DAY  # umumiy muddat allaqachon yangilangan


def test_on_extended_alohida_uzaytirishda(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    org = world.tree.kosonsoy
    campaign = create_published(manager, [world.j1])
    calls.clear()
    first = extend(manager, campaign["id"], org.pk, DEADLINE + 3 * DAY)
    second = extend(manager, campaign["id"], org.pk, DEADLINE + 6 * DAY)

    one, two = action_calls(calls)  # har uzaytirishda bir marta
    assert (one["hook"], two["hook"]) == ("on_extended", "on_extended")
    assert (one["extension"], two["extension"]) == (first["extensions"][0]["id"], second["extensions"][1]["id"])
    assert (one["org_id"], one["deadline"], one["previous_deadline"]) == (org.pk, DEADLINE + 3 * DAY, DEADLINE)
    assert (two["org_id"], two["deadline"], two["previous_deadline"]) == (org.pk, DEADLINE + 6 * DAY, DEADLINE + 3 * DAY)
    assert one["campaign_deadline"] == two["campaign_deadline"] == DEADLINE  # alohida uzaytirish umumiy muddatga tegmaydi


def test_rad_etilgan_uzaytirishda_ilgak_chaqirilmaydi(
    manager: APIClient, leader: APIClient, world: World, calls: list[dict[str, Any]]
) -> None:
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    active = create_published(manager, [world.j1], period="2026-Q2")
    closed = close(manager, create_published(manager, [world.j1], period="2026-Q3")["id"])
    calls.clear()

    assert_error(post_extend(manager, draft["id"], None, DEADLINE + DAY), 409, "invalid_state")
    assert_error(post_extend(manager, closed["id"], None, DEADLINE + DAY), 409, "invalid_state")
    assert_error(post_extend(manager, active["id"], None, DEADLINE), 400, "validation_error")
    assert_error(post_extend(manager, active["id"], MISSING_ID, DEADLINE + DAY), 400, "validation_error")
    assert_error(post_extend(manager, active["id"], None, DEADLINE + DAY, "ab"), 400, "validation_error")
    assert_error(post_extend(manager, MISSING_ID, None, DEADLINE + DAY), 404, "not_found")
    assert_error(post_extend(leader, active["id"], None, DEADLINE + DAY), 403, "permission_denied")
    assert action_calls(calls) == []


def test_on_extended_xato_bersa_uzaytirish_saqlanmaydi(manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ilgak amal tranzaksiyasi ichida chaqiriladi (7-bo'lim): xato bo'lsa yozuv ham, yangi muddat ham, audit ham qolmaydi."""
    campaign = create_published(manager, [world.j1])
    before = database_state()

    def failing(campaign: Any, extension: Any) -> None:
        raise HookFailed("hisobotlarni qayta ochib bo'lmadi")

    monkeypatch.setattr(hooks, "on_extended", failing)
    manager.raise_request_exception = False
    for org_id in (None, world.tree.kosonsoy.pk):
        r = manager.post(url_of(campaign["id"], "extend"), extension_body(org_id, DEADLINE + 5 * DAY), format="json")
        assert r.status_code >= 400, r.content
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before


# ───────────── on_closed ─────────────


def test_on_closed_bir_marta_yopilgan_elon_bilan_chaqiriladi(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    campaign = create_published(manager, [world.j1])
    calls.clear()
    closed = close(manager, campaign["id"])
    (call,) = action_calls(calls)
    assert (call["hook"], call["campaign"]) == ("on_closed", campaign["id"])
    assert call["status"] == "closed"  # holat o'zgarganidan keyin
    assert call["closed_at"] is not None
    assert closed["status"] == "closed"


def test_rad_etilgan_yopishda_ilgak_chaqirilmaydi(manager: APIClient, leader: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    closed = close(manager, create_published(manager, [world.j1], period="2026-Q2")["id"])
    active = create_published(manager, [world.j1], period="2026-Q3")
    calls.clear()

    assert_error(post_close(manager, draft["id"]), 409, "invalid_state")
    assert_error(post_close(manager, closed["id"]), 409, "invalid_state")
    assert_error(post_close(manager, active["id"], {"version": 99}), 409, "conflict")
    assert_error(post_close(manager, active["id"], {"nomalum": 1}), 400, "validation_error")
    assert_error(post_close(manager, MISSING_ID), 404, "not_found")
    assert_error(post_close(leader, active["id"]), 403, "permission_denied")
    assert action_calls(calls) == []
    assert fetch(manager, active["id"]) == active


def test_tasdiq_soralganda_on_closed_chaqirilmaydi(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    campaign, deadline = pending_campaign(manager, world)
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, deadline + 5 * DAY)
    calls.clear()

    assert_error(post_close(manager, campaign["id"]), 409, "confirmation_required")
    assert action_calls(calls) == []

    close(manager, campaign["id"], includeExtended=True)
    assert [call["hook"] for call in action_calls(calls)] == ["on_closed"]


def test_on_closed_xato_bersa_elon_faolligicha_qoladi(manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    campaign = create_published(manager, [world.j1])
    before = database_state()

    def failing(campaign: Any) -> None:
        raise HookFailed("hisobotlarni «topshirilmagan» qilib bo'lmadi")

    monkeypatch.setattr(hooks, "on_closed", failing)
    manager.raise_request_exception = False
    r = manager.post(url_of(campaign["id"], "close"))
    assert r.status_code >= 400, r.content
    assert fetch(manager, campaign["id"]) == campaign
    assert database_state() == before
    assert "campaign.close" not in audit_actions()


# ───────────── on_reminded ─────────────


def test_on_reminded_nishonlar_bilan_bir_marta_chaqiriladi(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    t = world.tree
    campaign = create_published(manager, [world.j1])
    calls.clear()
    r = post_remind(manager, campaign["id"], [t.olot.pk, t.national.pk, t.kosonsoy.pk, MISSING_ID, t.olot.pk])
    assert r.status_code == 200, r.content
    assert r.json() == {"count": 2, "orgIds": sorted([t.kosonsoy.pk, t.olot.pk]), "delivered": False}

    (call,) = action_calls(calls)
    assert (call["hook"], call["campaign"], call["status"]) == ("on_reminded", campaign["id"], "published")
    assert sorted(call["org_ids"]) == sorted([t.kosonsoy.pk, t.olot.pk])  # faqat nishonlar, takrorsiz


def test_delivered_on_reminded_natijasidan_olinadi(manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """8-bosqichda ilgak bildirishnomalarni yozib `True` qaytaradi — javob ham, audit ham shuni ko'rsatadi."""
    kosonsoy = world.tree.kosonsoy.pk
    campaign = create_published(manager, [world.j1])

    monkeypatch.setattr(hooks, "on_reminded", lambda campaign, org_ids: True)
    r = post_remind(manager, campaign["id"], [kosonsoy])
    assert r.status_code == 200, r.content
    assert r.json() == {"count": 1, "orgIds": [kosonsoy], "delivered": True}
    entry = campaign_audit()[-1]
    assert (entry.action, entry.after) == ("campaign.remind", {"orgIds": [kosonsoy], "delivered": True})

    monkeypatch.setattr(hooks, "on_reminded", lambda campaign, org_ids: False)
    assert post_remind(manager, campaign["id"], [kosonsoy]).json()["delivered"] is False
    entry = campaign_audit()[-1]
    assert (entry.action, entry.after) == ("campaign.remind", {"orgIds": [kosonsoy], "delivered": False})


def test_nishon_bolmasa_on_reminded_chaqirilmaydi(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    campaign = create_published(manager, [world.j1], audience={"levels": ["district"], "regionIds": [world.tree.nm.pk]})
    calls.clear()
    before = database_state()
    r = post_remind(manager, campaign["id"], [world.tree.national.pk, world.tree.buxoro.pk, world.tree.kogon.pk, MISSING_ID])
    assert r.status_code == 200, r.content
    assert r.json() == {"count": 0, "orgIds": [], "delivered": False}
    assert action_calls(calls) == []
    assert database_state() == before


def test_rad_etilgan_eslatmada_ilgak_chaqirilmaydi(
    manager: APIClient, leader: APIClient, world: World, calls: list[dict[str, Any]]
) -> None:
    kosonsoy = world.tree.kosonsoy.pk
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    closed = close(manager, create_published(manager, [world.j1], period="2026-Q2")["id"])
    active = create_published(manager, [world.j1], period="2026-Q3")
    calls.clear()

    assert_error(post_remind(manager, draft["id"], [kosonsoy]), 409, "invalid_state")
    assert_error(post_remind(manager, closed["id"], [kosonsoy]), 409, "invalid_state")
    assert_error(post_remind(manager, active["id"], []), 400, "validation_error")
    assert_error(post_remind(manager, MISSING_ID, [kosonsoy]), 404, "not_found")
    assert_error(post_remind(leader, active["id"], [kosonsoy]), 403, "permission_denied")
    assert action_calls(calls) == []


# ───────────── remaining_org_ids — «ishi qolgan» tashkilotlar ─────────────


def test_eslatma_faqat_ishi_qolgan_tashkilotlarga(manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """6-bosqichda ilgak hisobotini topshirib bo'lganlarni chiqarib tashlaydi — nishonlar shunga qarab torayadi."""
    t = world.tree
    campaign = create_published(manager, [world.j1])
    done = {t.kosonsoy.pk, t.buxoro.pk}  # ishi tugagan tashkilotlar
    asked: list[tuple[int, list[int]]] = []
    reminded: list[list[int]] = []

    def remaining(campaign: Any, org_ids: Any) -> list[int]:
        asked.append((campaign.pk, list(org_ids)))
        return [org_id for org_id in org_ids if org_id not in done]

    def on_reminded(campaign: Any, org_ids: Any) -> bool:
        reminded.append(sorted(org_ids))
        return False

    monkeypatch.setattr(hooks, "remaining_org_ids", remaining)
    monkeypatch.setattr(hooks, "on_reminded", on_reminded)

    r = post_remind(manager, campaign["id"], [t.kosonsoy.pk, t.chust.pk, t.buxoro.pk, t.olot.pk])
    assert r.status_code == 200, r.content
    assert r.json() == {"count": 2, "orgIds": sorted([t.chust.pk, t.olot.pk]), "delivered": False}
    assert reminded == [sorted([t.chust.pk, t.olot.pk])]
    assert asked and all(pk == campaign["id"] for pk, _ in asked)

    # hammasi ishini tugatgan — nishon yo'q, ilgak ham, audit ham yo'q
    reminded.clear()
    before = database_state()
    assert post_remind(manager, campaign["id"], [t.kosonsoy.pk, t.buxoro.pk]).json() == {"count": 0, "orgIds": [], "delivered": False}
    assert reminded == []
    assert database_state() == before


def test_yopish_oldi_xulosasida_faqat_ishi_qolgan_uzaytirilgan_tashkilotlar(
    manager: APIClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = world.tree
    campaign, deadline = pending_campaign(manager, world)
    extend(manager, campaign["id"], t.kosonsoy.pk, deadline + 3 * DAY)
    extend(manager, campaign["id"], t.chust.pk, deadline + 4 * DAY)
    # 6-bosqichgacha qamrovdagi har bir tashkilot «ishi qolgan» hisoblanadi
    assert [item["orgId"] for item in close_preview(manager, campaign["id"])["extendedOrgs"]] == [t.chust.pk, t.kosonsoy.pk]

    monkeypatch.setattr(hooks, "remaining_org_ids", lambda campaign, org_ids: [org_id for org_id in org_ids if org_id != t.chust.pk])
    preview = close_preview(manager, campaign["id"])
    assert [item["orgId"] for item in preview["extendedOrgs"]] == [t.kosonsoy.pk]
    assert (preview["organizations"], preview["expectedReports"]) == (6, 8)  # qamrov sonlari ilgakka bog'liq emas

    # hech kimning ishi qolmagan — yopishda tasdiq so'ralmaydi
    monkeypatch.setattr(hooks, "remaining_org_ids", lambda campaign, org_ids: [])
    assert close_preview(manager, campaign["id"])["extendedOrgs"] == []
    assert close(manager, campaign["id"])["status"] == "closed"


# ───────────── boshqa amallar ilgak chaqirmaydi ─────────────


def test_yaratish_tahrirlash_ochirish_va_oqish_amal_ilgaklarini_chaqirmaydi(
    manager: APIClient, leader: APIClient, world: World, calls: list[dict[str, Any]]
) -> None:
    draft = create_draft(manager, [world.j1], period="2026-Q1")
    assert patch(manager, draft["id"], {"version": draft["version"], "title": "Yangi nom"}).status_code == 200
    assert manager.delete(url_of(draft["id"])).status_code == 204
    active = create_published(manager, [world.j1], period="2026-Q2")
    calls.clear()

    for client in (manager, leader):
        assert client.get("/api/campaigns").status_code == 200
        assert client.get(url_of(active["id"])).status_code == 200
        assert client.get(url_of(active["id"], "monitoring")).status_code == 200
    assert manager.get(url_of(active["id"], "close-preview")).status_code == 200
    assert action_calls(calls) == []


def test_har_bir_amal_faqat_oz_ilgagini_chaqiradi(manager: APIClient, world: World, calls: list[dict[str, Any]]) -> None:
    kosonsoy = world.tree.kosonsoy.pk
    draft = create_draft(manager, [world.j1])
    publish(manager, draft["id"])
    extend(manager, draft["id"], None, DEADLINE + DAY)
    extend(manager, draft["id"], kosonsoy, DEADLINE + 2 * DAY)
    assert post_remind(manager, draft["id"], [kosonsoy]).status_code == 200
    close(manager, draft["id"], includeExtended=True)

    assert [call["hook"] for call in action_calls(calls)] == ["on_published", "on_extended", "on_extended", "on_reminded", "on_closed"]
    assert {call["campaign"] for call in calls} == {draft["id"]}
