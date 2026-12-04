"""Faol e'londa ishlatilayotgan shakl versiyasini arxivlash cheklovi (`POST /api/templates/<id>/archive`).

Spetsifikatsiya: docs/campaigns-spec.md — 6-bo'lim: «19 (shakllar bilan bog'liq cheklov)» (faol e'londagi shakl → `409
invalid_state`, xabarda e'lon nomi; qoralama yoki yopilgan e'londagi shaklni arxivlash mumkin) va uning «Qaror»i (yangi
versiyani e'lon qilish cheklanmaydi — avvalgi versiya avtomatik arxivga o'tadi, faol e'lon u bilan davom etadi); 5.5-3
(arxivlangan shaklli qoralama e'lon e'lon qilinmaydi). Arxivlashning o'zi — docs/templates-spec.md 4.4, 4.7.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.campaigns.tests.utils import close as close_campaign
from apps.campaigns.tests.utils import create_draft as create_campaign_draft
from apps.campaigns.tests.utils import create_published as create_published_campaign
from apps.campaigns.tests.utils import fetch as fetch_campaign
from apps.campaigns.tests.utils import publish as publish_campaign
from apps.campaigns.tests.utils import url_of as campaign_url
from apps.core.models import AuditLog
from apps.organizations.tests.utils import Tree, make_tree
from apps.templates.models import Template

from .utils import archive, assert_error, audit_actions, create_published, fetch, new_version, publish, url_of

pytestmark = pytest.mark.django_db

CAMPAIGN_TITLE = "2026-yil 3-chorak yig'ma hisoboti"


@pytest.fixture
def tree(db: None) -> Tree:
    """Tashkilotlar daraxti — e'lon qamrovi bo'sh bo'lmasligi uchun (shakllarni viloyat AKMlari to'ldiradi)."""
    return make_tree()


@pytest.fixture
def form(manager: APIClient, tree: Tree) -> dict[str, Any]:
    """E'lon qilingan shakl (T1, v1)."""
    return create_published(manager, "T1", appliesTo=["region", "district"])


def state() -> tuple[list[tuple[Any, ...]], int]:
    rows = sorted(Template.objects.values_list("pk", "code", "status", "number", "version"))
    return rows, AuditLog.objects.count()


def refs_of(campaign: dict[str, Any]) -> list[tuple[int, int, str]]:
    return [(ref["templateId"], ref["version"], ref["status"]) for ref in campaign["templateIds"]]


# ───────────── 19: faol e'londagi shakl arxivlanmaydi ─────────────


def test_invariant_19_faol_elonda_ishlatilayotgan_shakl_arxivlanmaydi(manager: APIClient, form: dict[str, Any]) -> None:
    """`409 invalid_state`, xabarda e'lon nomi; shakl `published` qoladi va hech narsa yozilmaydi."""
    campaign = create_published_campaign(manager, [form["id"]], title=CAMPAIGN_TITLE)
    before = state()

    error = assert_error(manager.post(url_of(form["id"], "archive")), 409, "invalid_state")
    assert CAMPAIGN_TITLE in error["detail"]  # qaysi e'lon to'sqinlik qilayotgani ko'rinadi
    assert fetch(manager, form["id"]) == form  # shakl e'lon qilinganicha qoldi
    assert state() == before
    assert "template.archive" not in audit_actions(form["id"])
    assert fetch_campaign(manager, campaign["id"]) == campaign


def test_takroriy_urinish_ham_rad_etiladi(manager: APIClient, form: dict[str, Any]) -> None:
    create_published_campaign(manager, [form["id"]], title=CAMPAIGN_TITLE)
    for _ in range(2):
        assert_error(manager.post(url_of(form["id"], "archive")), 409, "invalid_state")
    assert fetch(manager, form["id"])["status"] == "published"


def test_faol_elondagi_har_bir_shakl_himoyalangan_boshqalari_emas(manager: APIClient, form: dict[str, Any]) -> None:
    second = create_published(manager, "T2")
    unused = create_published(manager, "T3")
    create_published_campaign(manager, [form["id"], second["id"]], title=CAMPAIGN_TITLE)

    for used in (form, second):
        error = assert_error(manager.post(url_of(used["id"], "archive")), 409, "invalid_state")
        assert CAMPAIGN_TITLE in error["detail"]
        assert fetch(manager, used["id"]) == used
    # e'londa ishlatilmagan shakl — avvalgidek arxivlanadi
    assert archive(manager, unused["id"])["status"] == "archived"


# ───────────── qoralama va yopilgan e'lon cheklamaydi ─────────────


def test_invariant_19_qoralama_elondagi_shaklni_arxivlash_mumkin(manager: APIClient, form: dict[str, Any]) -> None:
    draft = create_campaign_draft(manager, [form["id"]], title=CAMPAIGN_TITLE)

    archived = archive(manager, form["id"])
    assert archived["status"] == "archived" and archived["archivedAt"] is not None
    assert audit_actions(form["id"])[-1] == "template.archive"

    # qoralama e'lon shaklga bog'langanicha qoladi, lekin endi e'lon qilinmaydi (5.5-3)
    after = fetch_campaign(manager, draft["id"])
    assert refs_of(after) == [(form["id"], 1, "archived")]
    assert (after["status"], after["version"]) == ("draft", draft["version"])
    assert_error(manager.post(campaign_url(draft["id"], "publish")), 409, "invalid_state")
    assert fetch_campaign(manager, draft["id"])["status"] == "draft"


def test_invariant_19_yopilgan_elondagi_shaklni_arxivlash_mumkin(manager: APIClient, form: dict[str, Any]) -> None:
    closed = close_campaign(manager, create_published_campaign(manager, [form["id"]], title=CAMPAIGN_TITLE)["id"])

    assert archive(manager, form["id"])["status"] == "archived"
    after = fetch_campaign(manager, closed["id"])
    assert refs_of(after) == [(form["id"], 1, "archived")]
    assert {key: value for key, value in after.items() if key != "templateIds"} == {
        key: value for key, value in closed.items() if key != "templateIds"
    }


def test_elon_yopilgach_cheklov_olib_tashlanadi(manager: APIClient, form: dict[str, Any]) -> None:
    campaign = create_published_campaign(manager, [form["id"]], title=CAMPAIGN_TITLE)
    assert_error(manager.post(url_of(form["id"], "archive")), 409, "invalid_state")

    close_campaign(manager, campaign["id"])
    assert archive(manager, form["id"])["status"] == "archived"


def test_qoralama_elon_qilingach_cheklov_boshlanadi(manager: APIClient, form: dict[str, Any]) -> None:
    draft = create_campaign_draft(manager, [form["id"]], title=CAMPAIGN_TITLE)
    publish_campaign(manager, draft["id"])
    error = assert_error(manager.post(url_of(form["id"], "archive")), 409, "invalid_state")
    assert CAMPAIGN_TITLE in error["detail"]


def test_yopilgan_va_faol_elonlardan_faoli_cheklaydi(manager: APIClient, form: dict[str, Any]) -> None:
    """Shakl ikki davr e'lonida: biri yopilgan, ikkinchisi faol — arxivlab bo'lmaydi, xabarda faol e'lon nomi."""
    close_campaign(manager, create_published_campaign(manager, [form["id"]], period="2026-Q2", title="2-chorak (yopilgan)")["id"])
    create_campaign_draft(manager, [form["id"]], period="2026-Q4", title="4-chorak (qoralama)")
    create_published_campaign(manager, [form["id"]], period="2026-Q3", title=CAMPAIGN_TITLE)

    error = assert_error(manager.post(url_of(form["id"], "archive")), 409, "invalid_state")
    assert CAMPAIGN_TITLE in error["detail"]
    assert fetch(manager, form["id"]) == form


def test_faqat_yopilgan_va_qoralama_elonlarda_bolsa_arxivlanadi(manager: APIClient, form: dict[str, Any]) -> None:
    close_campaign(manager, create_published_campaign(manager, [form["id"]], period="2026-Q2")["id"])
    create_campaign_draft(manager, [form["id"]], period="2026-Q3")
    create_campaign_draft(manager, [form["id"]], period="2026-Q3")
    assert archive(manager, form["id"])["status"] == "archived"


# ───────────── Qaror: yangi versiyani e'lon qilish cheklanmaydi ─────────────


def test_qaror_yangi_versiyani_elon_qilish_faol_elonni_buzmaydi(manager: APIClient, form: dict[str, Any]) -> None:
    """Yangi versiya e'lon qilinadi, avvalgisi avtomatik arxivga o'tadi; faol e'lon o'zi bog'langan versiya bilan davom etadi."""
    campaign = create_published_campaign(manager, [form["id"]], title=CAMPAIGN_TITLE)

    draft = new_version(manager, form["id"])
    v2 = publish(manager, draft["id"])
    assert (v2["status"], v2["version"]) == ("published", 2)

    old = fetch(manager, form["id"])
    assert old["status"] == "archived" and old["archivedAt"] is not None
    assert {key: value for key, value in old.items() if key not in ("status", "archivedAt", "updatedAt", "revision")} == {
        key: value for key, value in form.items() if key not in ("status", "archivedAt", "updatedAt", "revision")
    }  # mazmuni o'zgarmagan
    assert audit_actions(form["id"])[-1] == "template.archive"

    after = fetch_campaign(manager, campaign["id"])
    assert refs_of(after) == [(form["id"], 1, "archived")]  # hanuz v1 — endi arxivda
    assert (after["status"], after["version"], after["scoringSnapshot"]) == ("published", campaign["version"], campaign["scoringSnapshot"])


def test_qaror_yangi_versiya_qoralamasi_ham_cheklanmaydi(manager: APIClient, form: dict[str, Any]) -> None:
    create_published_campaign(manager, [form["id"]], title=CAMPAIGN_TITLE)
    draft = new_version(manager, form["id"])
    assert (draft["status"], draft["version"]) == ("draft", 2)
    assert fetch(manager, form["id"]) == form  # v1 hali e'lon qilingan, faol e'lon shu bilan ishlayapti
    # qo'lda arxivlash esa hanuz taqiqlangan
    assert_error(manager.post(url_of(form["id"], "archive")), 409, "invalid_state")


def test_qaror_avtomatik_arxivlangan_versiya_uchun_arxivlash_ozgarishsiz_200(manager: APIClient, form: dict[str, Any]) -> None:
    """v1 yangi versiya tufayli allaqachon arxivda: `archive` — templates-spec 4.7 bo'yicha o'zgarishsiz `200`."""
    campaign = create_published_campaign(manager, [form["id"]], title=CAMPAIGN_TITLE)
    publish(manager, new_version(manager, form["id"])["id"])
    old = fetch(manager, form["id"])
    before = state()

    r = manager.post(url_of(form["id"], "archive"))
    assert r.status_code == 200, r.content
    assert r.json() == old
    assert state() == before
    assert fetch_campaign(manager, campaign["id"])["status"] == "published"


def test_qaror_faol_elonga_bogliq_bolmagan_yangi_versiya_arxivlanadi(manager: APIClient, form: dict[str, Any]) -> None:
    """Faol e'lon v1 ga bog'langan; v2 hech bir e'londa yo'q — cheklov unga tegishli emas."""
    campaign = create_published_campaign(manager, [form["id"]], title=CAMPAIGN_TITLE)
    v2 = publish(manager, new_version(manager, form["id"])["id"])

    assert archive(manager, v2["id"])["status"] == "archived"
    assert refs_of(fetch_campaign(manager, campaign["id"])) == [(form["id"], 1, "archived")]
