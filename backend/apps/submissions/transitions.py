"""Hisobot holati o'tishlari — YAGONA joy (docs/submissions-spec.md, 5-, 7- va 8-bo'limlar; reja 5-bo'lim).

    not_started ──(start)──► draft ──(submit)──► submitted ──► in_review ──► accepted / returned     (7-bosqich)
    returned ──(submit)──► submitted
    e'lon yopilganda (close_campaign):      not_started / draft / returned ──► missed
    muddat uzaytirilganda (reopen_missed):  missed ──► not_started

Har bir o'tish `transaction.atomic` ichida, hisobot yozuvi `select_for_update` bilan qulflangan holda bajariladi,
`SubmissionEvent` qoldiradi va audit jurnalida iz qoldiradi. View yoki servisda `status` maydonini to'g'ridan-to'g'ri
o'zgartirish taqiqlangan.

Audit: AKM amallari (`start`, `submit`) — har biri o'z yozuvi bilan. E'lon amali oqibatidagi OMMAVIY o'tishlar (yaratish,
`→ missed`, `missed → not_started`) uchun alohida audit yozuvi yozilmaydi: ularni shu tranzaksiyadagi e'lon amali yozuvi
(`campaign.publish` / `campaign.close` / `campaign.extend`) qamraydi; har bir hisobotda `SubmissionEvent` qoladi.

7-BOSQICH (`review`) UCHUN JOY. Quyidagi amallar shu faylga qo'shiladi (o'tishlar `ALLOWED` da allaqachon bor):
    begin_review(request, pk)            submitted → in_review (boshqaruvchining birinchi amali);
    accept(request, pk, note)            submitted / in_review → accepted: `accepted_at`, ball qotirilgan `findings` va
                                         asoslashlardan qayta hisoblanadi; avval barcha kutilayotgan asoslashlarga qaror;
    return_for_revision(request, pk, …)  submitted / in_review → returned: `return_count + 1`, `frozen_score = None`,
                                         hodisada sabab va kataklar; yopilgan e'londa mumkin emas.
Ular ham `_move()` dan foydalanadi (hodisa + audit bitta joyda).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request

from apps.campaigns import coverage
from apps.campaigns.models import CampaignStatus
from apps.core import audit
from apps.core.exceptions import StateConflict
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.core.sessions import current_role
from engine import late_days

from . import evaluation, hooks
from .models import (
    ACCEPTED,
    DRAFT,
    EDITABLE,
    IN_REVIEW,
    MISSED,
    NOT_STARTED,
    RETURNED,
    SUBMITTED,
    CellComment,
    CommentKind,
    Justification,
    Submission,
    SubmissionEvent,
    SubmissionVersion,
)
from .serializers import SubmitSerializer

if TYPE_CHECKING:
    from apps.campaigns.coverage import Plan
    from apps.campaigns.models import Campaign, DeadlineExtension

#: ruxsat etilgan o'tishlar: (oldingi holat, yangi holat)
ALLOWED: frozenset[tuple[str, str]] = frozenset(
    {
        # 6-bosqich: AKM
        (NOT_STARTED, DRAFT),
        (NOT_STARTED, SUBMITTED),
        (DRAFT, SUBMITTED),
        (RETURNED, SUBMITTED),
        # 6-bosqich: e'lon amallari
        (NOT_STARTED, MISSED),
        (DRAFT, MISSED),
        (RETURNED, MISSED),
        (MISSED, NOT_STARTED),
        # 7-bosqich: ko'rib chiqish (amallar hali yo'q)
        (SUBMITTED, IN_REVIEW),
        (SUBMITTED, ACCEPTED),
        (IN_REVIEW, ACCEPTED),
        (SUBMITTED, RETURNED),
        (IN_REVIEW, RETURNED),
    }
)

NOTE_RESUBMITTED = "Tuzatilib qayta yuborildi"
NOTE_CLOSED = "E'lon yopildi — hisobot yuborilmagan"


class TransitionNotAllowed(RuntimeError):
    """Holatlar mashinasida yo'q o'tishga urinish."""

    def __init__(self, source: str, target: str) -> None:
        super().__init__(f"Hisobot holatini «{source}» dan «{target}» ga o'tkazib bo'lmaydi")


class SubmitRejected(StateConflict):
    """Yuborish rad etildi: `problems` — muammosi bor har bir hisobot uchun bitta yozuv (javobga qo'shiladi)."""

    def __init__(self, problems: list[dict[str, Any]]) -> None:
        super().__init__(problems[0]["message"])
        self.extra = {"problems": problems}


def check(source: str, target: str) -> None:
    if (str(source), str(target)) not in ALLOWED:
        raise TransitionNotAllowed(str(source), str(target))


def _event(sub: Submission, source: str, target: str, *, actor: Any, role: str, note: str = "", score: Any = None) -> SubmissionEvent:
    return SubmissionEvent(submission=sub, from_status=source, to_status=target, actor=actor, actor_role=role or "", note=note, score=score)


def _move(sub: Submission, target: str, *, request: Request, note: str = "", score: Any = None) -> str:
    """Qulflangan hisobotning holatini o'zgartiradi (xotirada — saqlash chaqiruvchida) va hodisani yozadi.
    Qaytaradi: oldingi holat."""
    source = sub.status
    check(source, target)
    sub.status = target
    _event(sub, source, target, actor=request.user, role=current_role(request) or "", note=note, score=score).save()
    return source


# ───────────── AKM: birinchi saqlash ─────────────


def start(request: Request, sub: Submission) -> None:
    """`not_started → draft` — birinchi (o'zgarishli) saqlashda. Hisobot chaqiruvchi tomonidan qulflangan va shu
    tranzaksiyada saqlanadi (`status` maydoni bilan)."""
    _move(sub, DRAFT, request=request)
    audit.record("submission.start", request=request, obj=sub, before={"status": NOT_STARTED}, after={"status": DRAFT})


# ───────────── AKM: yuborish ─────────────


def local_time(value: Any) -> str:
    """Xabar matni uchun sana: «01.10.2026 09:00» (Toshkent vaqti)."""
    return timezone.localtime(value).strftime("%d.%m.%Y %H:%M")


def status_problem(sub: Submission) -> dict[str, str] | None:
    """1-tekshiruv: hisobot tahrir holatidami (1-invariant)."""
    if sub.status in EDITABLE:
        return None
    text = "hisobot muddati o'tgan" if sub.status == MISSED else "hisobot allaqachon yuborilgan"
    return {"code": "not_editable", "message": f"{sub.template.code}: {text}"}


def campaign_problem(sub: Submission, now: Any) -> dict[str, str] | None:
    """2–3-tekshiruvlar: e'lon faolmi va ochilganmi (6-invariant)."""
    code = sub.template.code
    campaign = sub.campaign
    if campaign.status != CampaignStatus.PUBLISHED:
        return {"code": "campaign_closed", "message": f"{code}: e'lon yopilgan"}
    if campaign.opens_at > now:
        return {
            "code": "campaign_not_open",
            "message": f"{code}: e'lon hali ochilmagan — {local_time(campaign.opens_at)} dan boshlab yuborish mumkin",
        }
    return None


def state_problem(sub: Submission, now: Any) -> dict[str, str] | None:
    """Hisobot va e'lon holati yuborishga yo'l qo'yadimi (1–3-tekshiruvlardan birinchi buzilgani)."""
    return status_problem(sub) or campaign_problem(sub, now)


def content_problems(sub: Submission, result: evaluation.Evaluation) -> list[dict[str, str]]:
    """Mazmun yuborishga yo'l qo'yadimi (4–5-tekshiruvlar; 5-invariant): bo'sh shakl, bloklovchi topilmalar."""
    code = sub.template.code
    out: list[dict[str, str]] = []
    if result.empty:
        out.append({"code": "empty", "message": f"{code}: shakl bo'sh — kamida bitta ko'rsatkich kiriting"})
    blockers = [f for f in result.blocking if f.get("ruleType") != "not_empty"]
    if blockers:
        out.append({"code": "blockers", "message": f"{code}: bloklovchi xatolar tuzatilmagan ({len(blockers)} ta)"})
    return out


@transaction.atomic
def submit(request: Request, data: Any) -> list[Submission]:
    """Bir yoki bir nechta hisobotni yuboradi — «hammasi yoki hech biri» (4-invariant): avval barchasi qulflanadi va
    tekshiriladi, bittasida muammo bo'lsa hech narsa yozilmaydi. Ball va topilmalar serverda hisoblanib qotiriladi
    (7-invariant); kechikish — birinchi yuborishdan (8-invariant); har yuborishda nusxa (10-invariant)."""
    body = SubmitSerializer(data=data)
    body.is_valid(raise_exception=True)
    ids: list[int] = list(dict.fromkeys(body.validated_data["ids"]))

    scope = current_scope(request)
    # id tartibida qulflanadi: parallel yuborishlar va e'lonni yopish bir-birini kutadi, o'zaro qulflanib qolmaydi
    locked = (
        Submission.objects.select_for_update(of=("self",))
        .select_related("campaign", "template")
        .filter(pk__in=ids)
        .filter(scope.org_q("organization_id"))
        .order_by("pk")
    )
    subs = {s.pk: s for s in locked}
    if len(subs) != len(ids):
        raise NotFound()
    if any(not scope.is_own_org(s.organization_id) for s in subs.values()):
        raise PermissionDenied()

    now = timezone.now()
    problems: list[dict[str, Any]] = []
    results: dict[int, evaluation.Evaluation] = {}
    for pk in ids:
        sub = subs[pk]
        problem = state_problem(sub, now)
        if problem is None:
            results[pk] = evaluation.evaluate(sub)
            problem = next(iter(content_problems(sub, results[pk])), None)
        if problem is not None:
            problems.append({"id": pk, "templateCode": sub.template.code, **problem})
    if problems:
        raise SubmitRejected(problems)

    for pk in ids:
        sub, result = subs[pk], results[pk]
        resubmitted = sub.first_submitted_at is not None
        frozen = result.score["total"]
        fields = ["status", "submitted_at", "findings", "score", "frozen_score"]
        source = _move(sub, SUBMITTED, request=request, note=NOTE_RESUBMITTED if sub.return_count else "", score=frozen)
        sub.submitted_at = now
        if not resubmitted:
            # kechikish faqat birinchi yuborishda hisoblanadi — qaytarilib qayta yuborish kechikish emas
            sub.first_submitted_at = now
            sub.late_days = late_days(now, coverage.effective_deadline(sub.campaign, sub.organization_id))
            fields += ["first_submitted_at", "late_days"]
        sub.findings = result.findings
        sub.score = result.score
        sub.frozen_score = frozen
        sub.save(update_fields=fields)

        number = SubmissionVersion.objects.filter(submission=sub).count() + 1
        SubmissionVersion.objects.create(
            submission=sub, number=number, values=sub.values, dynamic_rows=sub.dynamic_rows, score=frozen, created_by=request.user
        )
        # oldingi tur izohlari tuzatildi deb hisoblanadi
        CellComment.objects.filter(submission=sub, kind=CommentKind.MANAGER, resolved=False).update(
            resolved=True, resolved_at=now, resolved_by=request.user, updated_at=now
        )
        audit.record(
            "submission.submit",
            request=request,
            obj=sub,
            before={"status": source},
            after={"status": SUBMITTED, "score": frozen, "lateDays": sub.late_days, "version": number},
        )
        hooks.on_submitted(sub, resubmitted)  # 8-bosqich: boshqaruvchiga `report_received`
    return [subs[pk] for pk in ids]


# ───────────── e'lon amallari (apps/campaigns/hooks.py orqali) ─────────────


def create_for_campaign(campaign: Campaign, plan: Plan) -> int:
    """E'lon qilinganda: rejadagi har bir (tashkilot, shakl) uchun `not_started` hisobot — tashkilotning shu paytdagi
    hududi bilan. Bor juftlik qayta yaratilmaydi. E'lon qilish tranzaksiyasi ichida chaqiriladi."""
    existing = set(Submission.objects.filter(campaign=campaign).values_list("organization_id", "template_id"))
    regions = {org.pk: org.region_id for org in plan.organizations}
    empty_fill = {t.pk: evaluation.fill_of(t.to_engine_dict(), {}, {}) for t in plan.templates}
    fresh = [
        Submission(
            campaign=campaign,
            organization_id=org_id,
            region_id=regions[org_id],
            template_id=template_id,
            status=NOT_STARTED,
            fill=dict(empty_fill[template_id]),
        )
        for org_id, template_id in plan.pairs
        if (org_id, template_id) not in existing
    ]
    Submission.objects.bulk_create(fresh, batch_size=500)
    return len(fresh)


def _move_many(campaign: Campaign, sources: tuple[str, ...], target: str, *, actor: Any, note: str, org_id: Any = None) -> int:
    """E'londagi `sources` holatidagi hisobotlarni `target` ga o'tkazadi (qulflab), har biriga hodisa yozadi."""
    for source in sources:
        check(source, target)
    rows = Submission.objects.select_for_update().filter(campaign=campaign, status__in=sources)
    if org_id is not None:
        rows = rows.filter(organization_id=org_id)
    found = list(rows.order_by("pk").values_list("pk", "status"))
    if not found:
        return 0
    Submission.objects.filter(pk__in=[pk for pk, _ in found]).update(status=target, version=F("version") + 1, updated_at=timezone.now())
    SubmissionEvent.objects.bulk_create(
        [
            SubmissionEvent(submission_id=pk, from_status=source, to_status=target, actor=actor, actor_role=Role.MANAGER, note=note)
            for pk, source in found
        ],
        batch_size=500,
    )
    return len(found)


def close_campaign(campaign: Campaign) -> int:
    """E'lon yopilganda: yuborilmagan (`not_started` / `draft` / `returned`) hisobotlar → `missed` (0 ball)."""
    return _move_many(campaign, EDITABLE, MISSED, actor=campaign.closed_by, note=NOTE_CLOSED)


def reopen_missed(campaign: Campaign, extension: DeadlineExtension) -> int:
    """Muddat uzaytirilganda: `missed` hisobotlar → `not_started` (alohida uzaytirishda — faqat shu tashkilotniki);
    qiymatlari, izohlari va fayllari joyida qoladi (20-invariant)."""
    return _move_many(
        campaign,
        (MISSED,),
        NOT_STARTED,
        actor=extension.created_by,
        note=f"Muddat uzaytirildi: {extension.reason}",
        org_id=extension.organization_id,
    )


# ───────────── 7-bosqich: ko'rib chiqish (boshqaruvchi) ─────────────

REVIEWABLE_STATES = (SUBMITTED, IN_REVIEW)


def for_review(pk: int) -> Submission:
    """Ko'rib chiqiladigan hisobot — qulflangan. Yo'q bo'lsa — 404."""
    sub = Submission.objects.select_for_update(of=("self",)).select_related("campaign", "template", "organization").filter(pk=pk).first()
    if sub is None:
        raise NotFound()
    return sub


def _begin(request: Request, sub: Submission) -> bool:
    """`submitted → in_review` — boshqaruvchining birinchi amalida. Qaytaradi: holat o'zgardimi (saqlash chaqiruvchida)."""
    if sub.status != SUBMITTED:
        return False
    _move(sub, IN_REVIEW, request=request)
    return True


def pending_justifications(sub: Submission) -> int:
    """Qaror kutayotgan asoslashlar — faqat hisobotdagi mavjud (qotirilgan) topilmalarga tegishlilari."""
    keys = {f.get("key") for f in sub.findings or []}
    rows = Justification.objects.filter(submission=sub, superseded_at__isnull=True, status="pending")
    return sum(1 for key in rows.values_list("finding_key", flat=True) if key in keys)


def is_clean(sub: Submission) -> bool:
    """Ommaviy qabulga yaroqli «toza» hisobot: qaror kutmoqda, bloklovchi / xato topilmasi va kutilayotgan asoslashi yo'q."""
    if sub.status not in REVIEWABLE_STATES:
        return False
    if any(f.get("severity") in ("block", "error") for f in sub.findings or []):
        return False
    return pending_justifications(sub) == 0


def _rescore(sub: Submission) -> None:
    """Qotirilgan ballni yuborilgandagi topilmalar va joriy asoslash qarorlaridan qayta hisoblaydi (qabul qilingan asoslash
    ogohlantirish jarimasini qaytaradi)."""
    from apps.engine_api.services import clean
    from engine import template_score

    if not sub.findings:
        return
    score = clean(template_score(sub.findings, sub.campaign.scoring_snapshot or {}, evaluation.current_justifications(sub)))
    sub.score = score
    sub.frozen_score = score["total"]


@transaction.atomic
def start_review(request: Request, pk: int) -> Submission:
    sub = for_review(pk)
    if _begin(request, sub):
        sub.save(update_fields=["status"])
        audit.record("submission.review_start", request=request, obj=sub, after={"status": IN_REVIEW})
    return sub


def _accept(request: Request, sub: Submission, note: str = "") -> None:
    _begin(request, sub)
    _rescore(sub)
    source = _move(sub, ACCEPTED, request=request, note=note, score=sub.frozen_score)
    sub.accepted_at = timezone.now()
    sub.save(update_fields=["status", "accepted_at", "score", "frozen_score"])
    audit.record(
        "submission.accept", request=request, obj=sub, before={"status": source}, after={"status": ACCEPTED, "score": sub.frozen_score}
    )
    _keep_org_data(request, sub)
    hooks.on_accepted(sub)


def _keep_org_data(request: Request, sub: Submission) -> None:
    """Bog'langan shakl («Bino») qabul qilinsa — qiymatlari tashkilotga biriktiriladi (docs/org-building-spec.md 2-bo'lim)."""
    from apps.organizations import building

    if not building.is_linked(sub.template.code):
        return
    building.record_report(
        sub.organization_id,
        sub.template.code,
        sub.values or {},
        sub.template.columns or [],
        submission_id=sub.pk,
        note=sub.campaign.title,
        actor=request.user,
        role=current_role(request),
    )


@transaction.atomic
def accept(request: Request, pk: int, note: str = "") -> Submission:
    """Qabul qilish (yakuniy). Avval barcha kutilayotgan asoslashlarga qaror berilishi shart (11-invariant)."""
    sub = for_review(pk)
    if sub.status not in REVIEWABLE_STATES:
        raise StateConflict("Hisobot ko'rib chiqish holatida emas")
    pending = pending_justifications(sub)
    if pending:
        raise StateConflict(f"{pending} ta asoslash izohi qaror kutmoqda — avval izohlarga qaror bering")
    _accept(request, sub, note)
    return sub


def bulk_accept(request: Request, ids: list[int]) -> dict[str, list[int]]:
    """Toza hisobotlarni ommaviy qabul qilish; yaroqsizlari o'tkazib yuboriladi (15-invariant)."""
    accepted: list[int] = []
    skipped: list[int] = []
    for pk in dict.fromkeys(ids):
        with transaction.atomic():
            sub = (
                Submission.objects.select_for_update(of=("self",))
                .select_related("campaign", "template", "organization")
                .filter(pk=pk)
                .first()
            )
            if sub is None or not is_clean(sub):
                skipped.append(pk)
                continue
            _accept(request, sub)
            accepted.append(pk)
    return {"accepted": accepted, "skipped": skipped}


@transaction.atomic
def return_for_revision(request: Request, pk: int, reason: str, cells: list[dict[str, str]]) -> Submission:
    """Sabab (va katak izohlari) bilan qaytarish: `return_count + 1`, qotirilgan ball tozalanadi. Yopilgan e'londa
    qaytarib bo'lmaydi — AKM qayta yubora olmaydi (14-invariant)."""
    sub = for_review(pk)
    if sub.status not in REVIEWABLE_STATES:
        raise StateConflict("Hisobot ko'rib chiqish holatida emas")
    if sub.campaign.status != CampaignStatus.PUBLISHED:
        raise StateConflict("E'lon yopilgan — hisobotni qaytarib bo'lmaydi, faqat qabul qilish mumkin")
    _begin(request, sub)
    open_cells = list(CellComment.objects.filter(submission=sub, kind=CommentKind.MANAGER, resolved=False).values_list("cell", flat=True))
    for item in cells:
        CellComment.objects.create(
            submission=sub, cell=item["cell"], kind=CommentKind.MANAGER, text=item["text"], author=request.user, author_role=Role.MANAGER
        )
    all_cells = list(dict.fromkeys([*open_cells, *(item["cell"] for item in cells)]))
    source = sub.status
    check(source, RETURNED)
    sub.status = RETURNED
    SubmissionEvent(
        submission=sub, from_status=source, to_status=RETURNED, actor=request.user, actor_role=Role.MANAGER, note=reason, cells=all_cells
    ).save()
    sub.return_count += 1
    sub.frozen_score = None
    sub.save(update_fields=["status", "return_count", "frozen_score"])
    audit.record(
        "submission.return",
        request=request,
        obj=sub,
        before={"status": source},
        after={"status": RETURNED, "reason": reason, "cells": all_cells, "returnCount": sub.return_count},
    )
    hooks.on_returned(sub, reason)
    return sub


@transaction.atomic
def decide_justification(request: Request, pk: int, justification_id: int, accepted: bool, note: str = "") -> Submission:
    """Asoslash bo'yicha qaror. Yakunlangan hisobotda — yo'q (12-invariant); eski qiymat uchun yozilgan asoslash qabul
    qilinmaydi (13-invariant). Qaror qotirilgan ballni qayta hisoblaydi."""
    sub = for_review(pk)
    if sub.status in (ACCEPTED, MISSED):
        raise StateConflict("Hisobot yakunlangan — izoh bo'yicha qaror berib bo'lmaydi")
    item = Justification.objects.filter(submission=sub, pk=justification_id, superseded_at__isnull=True).first()
    if item is None:
        raise NotFound()
    if item.status != "pending":
        raise StateConflict("Izoh bo'yicha qaror allaqachon berilgan")
    finding = next((f for f in sub.findings or [] if f.get("key") == item.finding_key), None)
    stamp = (finding or {}).get("stamp")
    if accepted and item.value_stamp and stamp and item.value_stamp != stamp:
        raise StateConflict("Izoh eski qiymat uchun yozilgan — qiymat o'zgargan, qabul qilib bo'lmaydi")
    item.status = "accepted" if accepted else "rejected"
    item.decided_at = timezone.now()
    item.decided_by = request.user
    item.decision_note = note
    if not item.value_stamp and stamp:
        item.value_stamp = stamp
    item.save(update_fields=["status", "decided_at", "decided_by", "decision_note", "value_stamp"])
    fields = ["status"] if _begin(request, sub) else []
    if sub.frozen_score is not None and sub.findings:
        _rescore(sub)
        fields += ["score", "frozen_score"]
    sub.save(update_fields=fields or ["updated_at"])
    audit.record(
        "submission.justification_decide",
        request=request,
        obj=sub,
        after={"justificationId": item.pk, "findingKey": item.finding_key, "status": item.status, "note": note, "score": sub.frozen_score},
    )
    hooks.on_justification_decided(sub, item)
    return sub


@transaction.atomic
def review_comment(request: Request, pk: int, cell: str, text: str) -> CellComment:
    """Boshqaruvchining katak izohi — faqat ko'rib chiqilayotgan hisobotga; birinchi izoh `submitted → in_review`."""
    sub = for_review(pk)
    if sub.status not in REVIEWABLE_STATES:
        raise StateConflict("Hisobot ko'rib chiqish holatida emas")
    comment = CellComment.objects.create(
        submission=sub, cell=cell, kind=CommentKind.MANAGER, text=text, author=request.user, author_role=Role.MANAGER
    )
    sub.save(update_fields=["status"] if _begin(request, sub) else ["updated_at"])
    audit.record("submission.review_comment", request=request, obj=sub, after={"commentId": comment.pk, "cell": cell})
    return comment
