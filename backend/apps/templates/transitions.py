"""Shakl holati o'tishlari — YAGONA joy (docs/templates-spec.md, 1-bo'lim):

    draft ──(publish)──► published ──(archive)──► archived
      │                      └─(new_version)──► yangi draft (number + 1)
      └─(remove) — faqat qoralama

Har bir o'tish bitta tranzaksiyada, yozuvlar qulflangan holda (`select_for_update`) bajariladi va audit jurnaliga
yoziladi. View'da `status` maydonini to'g'ridan-to'g'ri o'zgartirish taqiqlangan (model ham bunga yo'l qo'ymaydi).
"""

from __future__ import annotations

import copy

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import NotFound
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import StateConflict, VersionConflict

from . import services
from .models import Template, TemplateStatus


def _lock_family(pk: int) -> tuple[Template, list[Template]]:
    """So'ralgan shaklni va uning butun oilasini qulflab o'qiydi (bir oila ustidagi amallar ketma-ket bajarilsin)."""
    family_id = Template.objects.filter(pk=pk).values_list("family", flat=True).first()
    if family_id is None:
        raise NotFound()
    family = list(Template.objects.select_for_update().filter(family=family_id).order_by("number"))
    target = next((x for x in family if x.pk == pk), None)
    if target is None:  # qulf olinguncha o'chirilgan qoralama
        raise NotFound()
    return target, family


@transaction.atomic
def publish(request: Request, pk: int, revision: int | None = None) -> Template:
    """Qoralamani e'lon qiladi. Oiladagi avvalgi (eskiroq) e'lon qilingan versiya shu tranzaksiyada arxivga o'tadi."""
    t, family = _lock_family(pk)
    if t.status != TemplateStatus.DRAFT:
        raise StateConflict("Faqat qoralamani e'lon qilish mumkin")
    if revision is not None and t.version != revision:
        raise VersionConflict()

    services.lock_code(t.code)
    problem = services.code_problem(t.code, t.family)
    if problem:
        raise StateConflict(problem)

    current = next((x for x in family if x.status == TemplateStatus.PUBLISHED), None)
    if current is not None and current.number > t.number:
        raise StateConflict(f"v{t.number} amaldagi v{current.number} dan eski — eski versiyani e'lon qilib bo'lmaydi")

    check = services.run_precheck(t)
    if not check["ok"]:
        first = next(i["message"] for i in check["issues"] if i["level"] == "error")
        raise StateConflict(f"E'lon qilib bo'lmaydi: {check['errors']} ta xato — {first}")

    now = timezone.now()
    if current is not None:
        # avval eskisi arxivlanadi: bitta oilada (va bitta kodda) faqat bitta e'lon qilingan versiya bo'ladi
        current.status = TemplateStatus.ARCHIVED
        current.archived_at = now
        current.save(update_fields=["status", "archived_at"])
        audit.record(
            "template.archive",
            request=request,
            obj=current,
            before={"status": TemplateStatus.PUBLISHED},
            after={"status": TemplateStatus.ARCHIVED, "supersededBy": t.pk},
        )
    t.status = TemplateStatus.PUBLISHED
    t.published_at = now
    t.save(update_fields=["status", "published_at"])
    audit.record(
        "template.publish",
        request=request,
        obj=t,
        before={"status": TemplateStatus.DRAFT},
        after={**services.identity(t), "supersededId": current.pk if current else None},
    )
    return t


@transaction.atomic
def archive(request: Request, pk: int) -> Template:
    """E'lon qilingan versiyani arxivlaydi. Allaqachon arxivda bo'lsa — o'zgarishsiz qaytadi.
    Faol e'londa ishlatilayotgan versiya arxivlanmaydi (409)."""
    t = services.locked(pk)
    if t.status == TemplateStatus.DRAFT:
        raise StateConflict("Qoralamani arxivlab bo'lmaydi — uni o'chiring")
    if t.status == TemplateStatus.ARCHIVED:
        return t
    campaign = _active_campaign_title(t)
    if campaign is not None:
        raise StateConflict(f"Shakl faol e'londa ishlatilmoqda: «{campaign}» — e'lon yopilgach arxivlash mumkin")
    t.status = TemplateStatus.ARCHIVED
    t.archived_at = timezone.now()
    t.save(update_fields=["status", "archived_at"])
    audit.record(
        "template.archive", request=request, obj=t, before={"status": TemplateStatus.PUBLISHED}, after={"status": TemplateStatus.ARCHIVED}
    )
    return t


def _active_campaign_title(t: Template) -> str | None:
    """Shu shakl versiyasi FAOL (e'lon qilingan, hali yopilmagan) e'londa ishlatilayotgan bo'lsa — o'sha e'lon nomi.

    Faqat qo'lda arxivlash cheklanadi («shakl endi ishlatilmaydi»). Yangi versiyani e'lon qilish (`publish`) avvalgisini
    arxivga o'tkazaveradi: e'lon o'zi bog'langan versiya bilan davom etadi, mazmuni o'zgarmaydi (docs/campaigns-spec.md,
    6-bo'lim). Import shu yerda: `campaigns` ilovasi `templates` ga bog'liq, teskarisi faqat shu tekshiruv uchun."""
    from apps.campaigns.models import CampaignStatus, CampaignTemplate

    return (
        CampaignTemplate.objects.filter(template=t, campaign__status=CampaignStatus.PUBLISHED)
        .order_by("campaign_id")
        .values_list("campaign__title", flat=True)
        .first()
    )


@transaction.atomic
def new_version(request: Request, pk: int) -> tuple[Template, bool]:
    """Yangi versiya (qoralama). Qaytaradi: (qoralama, yangi yaratildimi).

    Oilada qoralama bo'lsa — yangisi yaratilmaydi, mavjudi qaytadi. Faqat eng so'nggi versiyadan yaratiladi."""
    t, family = _lock_family(pk)
    draft = next((x for x in family if x.status == TemplateStatus.DRAFT), None)
    if draft is not None:
        return draft, False

    latest = max(x.number for x in family)
    if t.number != latest:
        raise StateConflict(f"Yangi versiya eng so'nggi v{latest} dan yaratiladi")

    services.lock_code(t.code)
    problem = services.code_problem(t.code, t.family)
    if problem:  # oila butunlay arxivlangan va kodi boshqa shaklga berilgan
        raise StateConflict(problem)

    number = (Template.objects.filter(family=t.family).aggregate(n=Max("number"))["n"] or 0) + 1
    try:
        with transaction.atomic():
            fresh = Template.objects.create(
                family=t.family,
                code=t.code,
                title=t.title,
                description=t.description,
                kind=t.kind,
                periodicity=t.periodicity,
                number=number,
                status=TemplateStatus.DRAFT,
                unit=t.unit,
                applies_to=list(t.applies_to or []),
                columns=copy.deepcopy(t.columns),
                rows=copy.deepcopy(t.rows),
                rules=copy.deepcopy(t.rules),
                disabled_cells=copy.deepcopy(t.disabled_cells),
                scoring=copy.deepcopy(t.scoring),
                auto_rule_overrides=copy.deepcopy(t.auto_rule_overrides),
                sections=copy.deepcopy(t.sections),
                note=t.note,
            )
    except IntegrityError as e:
        raise StateConflict(f"«{t.code}» kodi band") from e
    audit.record(
        "template.new_version", request=request, obj=fresh, before={"sourceId": t.pk, "version": t.number}, after=services.identity(fresh)
    )
    return fresh, True


@transaction.atomic
def remove(request: Request, pk: int) -> None:
    """Qoralamani o'chiradi (jismonan). E'lon qilingan va arxiv versiyalar o'chirilmaydi."""
    t = services.locked(pk)
    if t.status != TemplateStatus.DRAFT:
        raise StateConflict("Faqat qoralamani o'chirish mumkin — e'lon qilingan shakl arxivlanadi")
    before = services.identity(t)
    object_id = t.pk
    t.delete()
    audit.record("template.delete", request=request, object_type=Template._meta.label_lower, object_id=object_id, before=before)
