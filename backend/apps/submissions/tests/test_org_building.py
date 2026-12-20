"""«Bino» hisoboti ↔ tashkilotga biriktirilgan ma'lumot — docs/org-building-spec.md 2- va 5-bo'limlar.

- qabul qilingan «Bino» hisoboti tashkilot yozuviga o'tadi (fayl ustunlarisiz);
- `prefill-source` bog'langan shaklda tashkilot yozuvini ham hisobga oladi (yangisi) va `auto = true` beradi.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.organizations.models import OrganizationFormData
from apps.submissions.models import Submission, SubmissionVersion

from .utils import World, clean_values, counts, fill_and_submit, form, open_campaign, sub_id, url_of

pytestmark = pytest.mark.django_db

FILE_COLUMNS = [
    {"key": "a", "label": "A"},
    {"key": "g", "label": "Guruh", "children": [{"key": "x", "label": "X"}, {"key": "y", "label": "Y", "valueType": "file"}]},
]


@pytest.fixture
def bino(world: World) -> Any:
    """Bog'langan shakl: kodi «BINO», `g.y` — fayl ustuni."""
    return form("BINO", ["region", "district"], columns=FILE_COLUMNS)


@pytest.fixture
def bino_campaign(manager: APIClient, bino: Any) -> dict[str, Any]:
    return open_campaign(manager, [bino])


def accept(manager: APIClient, pk: int) -> Any:
    return manager.post(url_of(pk, "review", "accept"), {"note": ""}, format="json")


def prefill(client: APIClient, pk: int) -> Any:
    return client.get(url_of(pk, "prefill-source"))


def org_record(world: World) -> OrganizationFormData | None:
    return OrganizationFormData.objects.filter(organization=world.tree.kosonsoy, form_code="BINO").first()


# ───────────── qabul qilish (2-bo'lim, 2-qoida) ─────────────


def test_qabul_qilingan_bino_hisoboti_tashkilotga_otadi(
    manager: APIClient, district_akm: APIClient, world: World, bino: Any, bino_campaign: dict[str, Any]
) -> None:
    pk = sub_id(bino_campaign, world.tree.kosonsoy, bino)
    fill_and_submit(district_akm, pk)
    Submission.objects.filter(pk=pk).update(values={**clean_values(), "2": {"a": 5, "g.x": 5, "g.y": ["fayl-1"]}})
    assert org_record(world) is None  # yuborish hali yozmaydi

    r = accept(manager, pk)
    assert r.status_code == 200, r.content
    record = org_record(world)
    assert record is not None
    assert (record.source, record.submission_id, record.note) == ("report", pk, bino_campaign["title"])
    assert record.values["2"] == {"a": 5, "g.x": 5}  # fayl ustuni olinmaydi
    assert record.values["1"] == {"a": 3, "g.x": 3}  # 1-qatorda ham fayl ustuni yo'q
    assert AuditLog.objects.filter(action="organization.form_data", object_id=str(world.tree.kosonsoy.pk)).count() == 1


def test_bog_lanmagan_shakl_qabul_qilinsa_yozuv_yoq(manager: APIClient, district_akm: APIClient, world: World, own: int) -> None:
    fill_and_submit(district_akm, own)
    assert accept(manager, own).status_code == 200
    assert not OrganizationFormData.objects.exists()


def test_qabul_qilish_import_yozuvini_almashtiradi(
    manager: APIClient, district_akm: APIClient, world: World, bino: Any, bino_campaign: dict[str, Any]
) -> None:
    OrganizationFormData.objects.create(
        organization=world.tree.kosonsoy, form_code="BINO", values={"9": {"a": 1}}, source="import", note="savolnoma.docx"
    )
    pk = sub_id(bino_campaign, world.tree.kosonsoy, bino)
    fill_and_submit(district_akm, pk)
    assert accept(manager, pk).status_code == 200
    record = org_record(world)
    assert record is not None and record.source == "report"
    assert "9" not in record.values  # hisobot qiymatlari bilan almashtiriladi (birlashtirilmaydi)


def test_qabul_qilish_qolda_tahrirni_ham_almashtiradi(
    manager: APIClient, district_akm: APIClient, world: World, bino: Any, bino_campaign: dict[str, Any]
) -> None:
    pk = sub_id(bino_campaign, world.tree.kosonsoy, bino)
    fill_and_submit(district_akm, pk)
    OrganizationFormData.objects.create(
        organization=world.tree.kosonsoy, form_code="BINO", values={"9": {"a": 1}}, source="manual", note="Boshqaruvchi"
    )
    assert accept(manager, pk).status_code == 200
    record = org_record(world)
    assert record is not None and (record.source, record.submission_id) == ("report", pk)
    assert "9" not in record.values


# ───────────── oldindan to'ldirish (5-bo'lim) ─────────────


def test_boshqaruvchi_tahriri_yangi_hisobotni_toldiradi(
    manager: APIClient, district_akm: APIClient, world: World, bino: Any, bino_campaign: dict[str, Any]
) -> None:
    org = world.tree.kosonsoy
    body = {"form": {"code": "BINO", "version": 0, "values": {"1": {"a": 8}}}}
    assert manager.patch(f"/api/organizations/{org.pk}/building", body, format="json").status_code == 200
    source = prefill(district_akm, sub_id(bino_campaign, org, bino)).json()["source"]
    assert (source["kind"], source["source"], source["auto"]) == ("organization", "manual", True)
    assert source["values"] == {"1": {"a": 8}}


def test_oldingi_hisobot_bolmasa_tashkilot_malumoti(
    district_akm: APIClient, world: World, bino: Any, bino_campaign: dict[str, Any]
) -> None:
    OrganizationFormData.objects.create(
        organization=world.tree.kosonsoy, form_code="BINO", values={"1": {"a": 7}}, source="import", note="savolnoma.docx"
    )
    pk = sub_id(bino_campaign, world.tree.kosonsoy, bino)
    before = counts()
    r = prefill(district_akm, pk)
    assert r.status_code == 200, r.content
    source = r.json()["source"]
    assert source["kind"] == "organization" and source["auto"] is True
    assert source["values"] == {"1": {"a": 7}}
    assert source["submissionId"] is None and source["note"] == "savolnoma.docx"
    assert counts() == before  # hech narsa yozilmaydi


def test_ikkala_manba_bolsa_yangisi(
    manager: APIClient, district_akm: APIClient, world: World, bino: Any, bino_campaign: dict[str, Any]
) -> None:
    first = sub_id(bino_campaign, world.tree.kosonsoy, bino)
    fill_and_submit(district_akm, first)
    later = open_campaign(manager, [bino], title="Keyingi yil")
    target = sub_id(later, world.tree.kosonsoy, bino)

    record = OrganizationFormData.objects.create(
        organization=world.tree.kosonsoy, form_code="BINO", values={"1": {"a": 7}}, source="import", note="savolnoma.docx"
    )
    OrganizationFormData.objects.filter(pk=record.pk).update(updated_at=timezone.now() - timedelta(days=30))
    source = prefill(district_akm, target).json()["source"]
    assert source["kind"] == "report" and source["auto"] is True  # hisobot yangiroq
    assert source["submissionId"] == str(first)

    OrganizationFormData.objects.filter(pk=record.pk).update(updated_at=timezone.now() + timedelta(minutes=1))
    source = prefill(district_akm, target).json()["source"]
    assert source["kind"] == "organization" and source["values"] == {"1": {"a": 7}}


def test_boglanmagan_shaklda_tashkilot_malumoti_ishlatilmaydi(
    manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    OrganizationFormData.objects.create(organization=world.tree.kosonsoy, form_code="J1", values={"1": {"a": 7}}, source="import")
    assert prefill(district_akm, own).json() == {"source": None}
    fill_and_submit(district_akm, own)
    later = open_campaign(manager, [world.j1], period="2026-Q1")
    source = prefill(district_akm, sub_id(later, world.tree.kosonsoy, world.j1)).json()["source"]
    assert source["kind"] == "report" and source["auto"] is False


def test_yuborish_nusxasi_ozgarmaydi(
    manager: APIClient, district_akm: APIClient, world: World, bino: Any, bino_campaign: dict[str, Any]
) -> None:
    pk = sub_id(bino_campaign, world.tree.kosonsoy, bino)
    fill_and_submit(district_akm, pk)
    versions = list(SubmissionVersion.objects.filter(submission_id=pk).values_list("values", flat=True))
    assert accept(manager, pk).status_code == 200
    assert list(SubmissionVersion.objects.filter(submission_id=pk).values_list("values", flat=True)) == versions
