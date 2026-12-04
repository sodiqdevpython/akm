"""`organizations` modellari, `User.organization` bog'lanishi va qamrov (`scope_for`) haqiqiy tashkilot daraxti bilan.

Spetsifikatsiya: DRF-BACKEND-REJA.md 2-bo'lim (rollar va qamrov), 4.2 (`organizations` modellari), 6-bo'lim
(23-invariant: tashkilotlar o'chirilmaydi, faqat arxivlanadi), 1-bo'lim (`version` — optimistik qulf);
2-bosqich shartnomasi: `Organization` da `pk`, `level`, `district_ids()` bo'lsa `scope.py` o'zgarmaydi.
"""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.core.models import BaseModel, User
from apps.core.scope import scope_for
from apps.core.tests.utils import create_user
from apps.organizations.models import MobilePoint, NeverDeletedError, Organization, OrganizationPhoto, ProfileChangeRequest, Region

from .utils import DISTRICT, NATIONAL, REGION, T_DISTRICT, T_NATIONAL, T_REGION, Tree, client_as, make_org

pytestmark = pytest.mark.django_db


# ───────────── modellar ─────────────


@pytest.mark.parametrize("model", [Region, Organization, OrganizationPhoto, MobilePoint, ProfileChangeRequest])
def test_models_inherit_base_model(model: type) -> None:
    assert issubclass(model, BaseModel)
    assert {"created_at", "updated_at", "version"} <= {f.name for f in model._meta.get_fields()}


def test_organization_has_registry_and_profile_fields(tree: Tree) -> None:
    org = tree.kosonsoy
    org.refresh_from_db()
    assert (org.name, org.short_name, org.type, org.level) == (
        "Kosonsoy tuman axborot-kutubxona markazi",
        "Kosonsoy TAKM",
        T_DISTRICT,
        DISTRICT,
    )
    assert (org.parent_id, org.region_id, org.status, org.version) == (tree.namangan.pk, tree.nm.pk, "active", 1)
    assert str(org)
    # aholi soni — KPI «aholi qamrovi» uchun alohida maydon
    org.population = 215_000
    org.save()
    assert Organization.objects.get(pk=org.pk).population == 215_000


def test_organization_tree(tree: Tree) -> None:
    assert tree.national.parent is None and tree.national.level == NATIONAL
    assert tree.namangan.parent_id == tree.national.pk and tree.namangan.level == REGION
    assert set(tree.namangan.district_ids()) == {tree.kosonsoy.pk, tree.chust.pk}
    assert set(tree.buxoro.district_ids()) == {tree.kogon.pk, tree.olot.pk}
    assert list(tree.kosonsoy.district_ids()) == []


def test_archived_districts_stay_in_the_region_tree(tree: Tree) -> None:
    # arxivlangan tumanning eski hisobotlari viloyat uchun ko'rinib turadi
    Organization.objects.filter(pk=tree.chust.pk).update(status="archived")
    assert set(tree.namangan.district_ids()) == {tree.kosonsoy.pk, tree.chust.pk}


# ───────────── baza cheklovlari ─────────────


def test_only_one_national_organization(tree: Tree) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make_org("Ikkinchi milliy kutubxona", "MK-2", T_NATIONAL, NATIONAL, tree.ts)


def test_only_one_active_region_organization_per_region(tree: Tree) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make_org("Namangan viloyati AKM (takror)", "Namangan-2", T_REGION, REGION, tree.nm, tree.national)
    # arxivlangani hisobga kirmaydi
    make_org("Namangan viloyati AKM (eski)", "Namangan eski", T_REGION, REGION, tree.nm, tree.national, status="archived")


def test_national_has_no_parent_and_others_must_have_one(tree: Tree) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make_org("Yetim tuman", "Yetim", T_DISTRICT, DISTRICT, tree.nm, None)
    with pytest.raises(IntegrityError), transaction.atomic():
        Organization.objects.filter(pk=tree.national.pk).update(parent=tree.namangan)


@pytest.mark.parametrize(
    "bad",
    [{"level": "village"}, {"status": "deleted"}, {"type": "Qishloq AKM"}],
)
def test_database_rejects_unknown_level_status_and_type(tree: Tree, bad: dict) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Organization.objects.filter(pk=tree.kosonsoy.pk).update(**bad)


def test_region_code_is_unique(tree: Tree) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Region.objects.create(code="nm", name="Namangan (takror)", short_name="Namangan-2")


# ───────────── 23-invariant: tashkilot o'chirilmaydi ─────────────


def test_organization_cannot_be_deleted(tree: Tree) -> None:
    before = Organization.objects.count()
    with pytest.raises(NeverDeletedError) as e:
        tree.olot.delete()
    assert "arxiv" in str(e.value).lower()
    with pytest.raises(NeverDeletedError):
        Organization.objects.filter(pk=tree.olot.pk).delete()
    with pytest.raises(NeverDeletedError):
        Organization.objects.all().delete()
    assert Organization.objects.count() == before


def test_region_with_organizations_cannot_be_deleted(tree: Tree) -> None:
    with pytest.raises(ProtectedError):
        tree.nm.delete()


# ───────────── User.organization ─────────────


def test_user_organization_is_an_optional_foreign_key(tree: Tree) -> None:
    field = User._meta.get_field("organization")
    assert field.related_model is Organization
    assert field.null is True

    akm = create_user("kosonsoy", ["akm"], organization=tree.kosonsoy)
    akm.refresh_from_db()
    assert akm.organization_id == tree.kosonsoy.pk and akm.organization == tree.kosonsoy
    # boshqaruvchi va rahbar tashkilotsiz
    assert create_user("boshqaruvchi", ["manager"]).organization is None


def test_login_and_me_return_organization_and_scope(tree: Tree) -> None:
    client = client_as("namangan", ["akm"], tree.namangan)
    me = client.get("/api/auth/me").json()
    assert me["user"]["orgId"] == tree.namangan.pk
    assert me["scope"] == {
        "unrestricted": False,
        "orgId": tree.namangan.pk,
        "orgIds": sorted([tree.namangan.pk, tree.kosonsoy.pk, tree.chust.pk]),
    }

    district = client_as("kosonsoy", ["akm"], tree.kosonsoy).get("/api/auth/me").json()
    assert district["user"]["orgId"] == tree.kosonsoy.pk
    assert district["scope"] == {"unrestricted": False, "orgId": tree.kosonsoy.pk, "orgIds": [tree.kosonsoy.pk]}


# ───────────── qamrov: haqiqiy daraxt bilan (2.2-jadval) ─────────────


def test_district_akm_scope(tree: Tree) -> None:
    scope = scope_for(create_user("kosonsoy", ["akm"], organization=tree.kosonsoy), "akm")
    assert scope.org_id == tree.kosonsoy.pk
    assert scope.org_ids == frozenset({tree.kosonsoy.pk})
    assert scope.is_own_org(tree.kosonsoy.pk)
    for other in (tree.chust, tree.namangan, tree.buxoro, tree.kogon, tree.national):
        assert not scope.can_read_org(other.pk) and not scope.is_own_org(other.pk), other


def test_region_akm_scope(tree: Tree) -> None:
    scope = scope_for(create_user("namangan", ["akm"], organization=tree.namangan), "akm")
    assert scope.org_ids == frozenset({tree.namangan.pk, tree.kosonsoy.pk, tree.chust.pk})
    # tumanlarini ko'radi, lekin «o'ziniki» emas (2-invariant: viloyat AKM tumanlarnikini o'zgartira olmaydi)
    assert scope.is_own_org(tree.namangan.pk)
    assert not scope.is_own_org(tree.kosonsoy.pk) and not scope.is_own_org(tree.chust.pk)
    for other in (tree.buxoro, tree.kogon, tree.olot, tree.national):
        assert not scope.can_read_org(other.pk), other


def test_regions_are_separate(tree: Tree) -> None:
    namangan = scope_for(create_user("namangan", ["akm"], organization=tree.namangan), "akm")
    buxoro = scope_for(create_user("buxoro", ["akm"], organization=tree.buxoro), "akm")
    assert namangan.org_ids.isdisjoint(buxoro.org_ids)


@pytest.mark.parametrize("role", ["manager", "leader"])
def test_manager_and_leader_scope(tree: Tree, role: str) -> None:
    scope = scope_for(create_user("mk", [role]), role)
    assert scope.unrestricted
    assert all(scope.can_read_org(o.pk) for o in tree.all())
    assert not any(scope.is_own_org(o.pk) for o in tree.all())


def test_scope_filters_organization_querysets(tree: Tree) -> None:
    region = scope_for(create_user("namangan", ["akm"], organization=tree.namangan), "akm")
    assert set(Organization.objects.filter(region.org_q("pk")).values_list("pk", flat=True)) == {
        tree.namangan.pk,
        tree.kosonsoy.pk,
        tree.chust.pk,
    }
    nothing = scope_for(create_user("yetim", ["akm"]), "akm")
    assert not Organization.objects.filter(nothing.org_q("pk")).exists()
    everything = scope_for(create_user("mk", ["manager"]), "manager")
    assert Organization.objects.filter(everything.org_q("pk")).count() == len(tree.all())
