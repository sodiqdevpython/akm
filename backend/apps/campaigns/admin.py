"""Django admin — e'lonlar: to'liq CRUD + amallar (qoralamani o'chirish, yopish, butunlay o'chirish). docs/admin-spec.md.

O'chirish (oddiy «Delete» ham, «butunlay o'chirish» amali ham) e'lonni hisobotlari va ularning barcha yozuvlari bilan
o'chiradi — `apps.submissions.purge`. Audit jurnaliga `campaign.purge` yoziladi."""

from __future__ import annotations

from typing import Any

from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.template.response import TemplateResponse

from apps.core import audit
from apps.core.admin_base import FullAdmin, error_text, register_rest, report

from . import transitions
from .models import Campaign


def _purge(request: HttpRequest, campaigns: list[Campaign]) -> dict[str, int]:
    from apps.submissions.purge import purge_campaigns  # campaigns → submissions: teskari bog'liqlik faqat shu yerda

    with transaction.atomic():
        before = [
            {"id": c.pk, "title": c.title, "period": c.period, "status": c.status, "submissions": c.submissions.count()} for c in campaigns
        ]
        deleted = purge_campaigns([c.pk for c in campaigns])
        audit.record("campaign.purge", request=request, object_type=Campaign._meta.label_lower, before=before, after=deleted)
    return deleted


@admin.register(Campaign)
class CampaignAdmin(FullAdmin):
    list_display = ("title", "period", "status", "opens_at", "deadline", "published_at", "closed_at")
    list_filter = ("status",)
    search_fields = ("title", "period")
    ordering = ("-period", "-id")
    actions = ("remove_drafts", "close_campaigns", "close_campaigns_with_extended", "purge_campaigns")

    # oddiy «Delete»: hisobotlar (PROTECT) bo'lsa ham to'sib qo'ymaydi — hammasi birga o'chadi
    def get_deleted_objects(self, objs: Any, request: HttpRequest) -> Any:
        items = [f"{c} — {c.submissions.count()} ta hisobot bilan" for c in objs]
        return items, {"e'lonlar": len(items)}, set(), []

    def delete_model(self, request: HttpRequest, obj: Campaign) -> None:
        _purge(request, [obj])

    def delete_queryset(self, request: HttpRequest, queryset: Any) -> None:
        _purge(request, list(queryset))

    def _each(self, request: HttpRequest, queryset: Any, fn: Any, verb: str) -> None:
        done: list[str] = []
        failed: list[str] = []
        for campaign in queryset:
            try:
                fn(campaign.pk)
                done.append(campaign.title)
            except Exception as e:
                failed.append(f"«{campaign.title}»: {error_text(e)}")
        report(self, request, done, failed, verb)

    @admin.action(description="Qoralamani o'chirish (faqat qoralama)")
    def remove_drafts(self, request: HttpRequest, queryset: Any) -> None:
        self._each(request, queryset, lambda pk: transitions.remove(request, pk), "O'chirildi")  # type: ignore[arg-type]

    @admin.action(description="Yopish (faqat faol e'lon)")
    def close_campaigns(self, request: HttpRequest, queryset: Any) -> None:
        self._each(request, queryset, lambda pk: transitions.close(request, pk, {"includeExtended": False}), "Yopildi")  # type: ignore[arg-type]

    @admin.action(description="Yopish (uzaytirilgan muddatlilar bilan)")
    def close_campaigns_with_extended(self, request: HttpRequest, queryset: Any) -> None:
        self._each(request, queryset, lambda pk: transitions.close(request, pk, {"includeExtended": True}), "Yopildi")  # type: ignore[arg-type]

    @admin.action(description="E'lonni hisobotlari bilan BUTUNLAY o'chirish")
    def purge_campaigns(self, request: HttpRequest, queryset: Any) -> HttpResponse | None:
        campaigns = list(queryset.annotate(subs=Count("submissions")).order_by("-period"))
        if request.POST.get("confirm") != "yes":
            return TemplateResponse(
                request,
                "admin/campaigns/campaign/purge_confirm.html",
                {**self.admin_site.each_context(request), "title": "Butunlay o'chirish", "campaigns": campaigns, "opts": self.model._meta},
            )
        deleted = _purge(request, campaigns)
        self.message_user(
            request,
            f"Butunlay o'chirildi: {len(campaigns)} ta e'lon, {deleted.get('submissions_submission', 0)} ta hisobot",
            messages.SUCCESS,
        )
        return None


register_rest("campaigns")
