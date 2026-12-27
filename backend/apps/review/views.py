"""Ko'rib chiqish API'si (7-bosqich) — faqat boshqaruvchi. Mantiq — `apps/submissions/transitions.py`.

GET  /api/review/queue                                   qaror kutayotgan hisobotlar (eng eskisi birinchi)
POST /api/review/bulk-accept                             toza hisobotlarni ommaviy qabul
POST /api/submissions/<id>/review/start                  submitted → in_review
POST /api/submissions/<id>/review/comment                katakka izoh
POST /api/submissions/<id>/review/accept                 qabul
POST /api/submissions/<id>/review/return                 sabab bilan qaytarish
POST /api/submissions/<id>/review/justifications/<jid>   asoslash bo'yicha qaror
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.auth_views import NoStoreMixin
from apps.core.models import Role
from apps.core.permissions import current_scope
from apps.core.serializers import UzSerializer
from apps.submissions import checks, payloads, transitions
from apps.submissions.models import REVIEWABLE, Justification
from apps.submissions.serializers import CommentSerializer, StrictIntegerField, SubmissionSerializer, SubmissionSummarySerializer
from apps.templates.serializers import StrictMixin

TAG = "review"
MANAGER = (Role.MANAGER,)


class CellNoteSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}
    cell = serializers.CharField(max_length=300)
    text = serializers.CharField(max_length=2000)


class AcceptSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class ReturnSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}
    reason = serializers.CharField(min_length=3, max_length=2000)
    cells = CellNoteSerializer(many=True, required=False, default=list)


class JustificationDecisionSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}
    accept = serializers.BooleanField()
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class BulkSerializer(StrictMixin, UzSerializer):
    unknown_messages: dict[str, str] = {}
    ids = serializers.ListField(child=StrictIntegerField(min_value=1), allow_empty=False, max_length=2000)


class QueueQuerySerializer(UzSerializer):
    campaignId = serializers.IntegerField(required=False, min_value=1)
    regionId = serializers.IntegerField(required=False, min_value=1)
    limit = serializers.IntegerField(required=False, default=500, min_value=1, max_value=2000)


class QueueItemSerializer(SubmissionSummarySerializer):
    clean = serializers.BooleanField(help_text="Ommaviy qabulga yaroqli")
    pendingJustifications = serializers.IntegerField()


QUEUE = inline_serializer("ReviewQueue", {"results": QueueItemSerializer(many=True)})
BULK = inline_serializer(
    "BulkAcceptResult",
    {
        "accepted": serializers.ListField(child=serializers.IntegerField()),
        "skipped": serializers.ListField(child=serializers.IntegerField()),
    },
)


def fresh(request: Request, pk: int) -> dict[str, Any]:
    return payloads.submission(payloads.submissions().get(pk=pk), current_scope(request))


def body(serializer: type[serializers.Serializer], request: Request) -> dict[str, Any]:
    item = serializer(data=request.data if request.data is not None else {})
    item.is_valid(raise_exception=True)
    return dict(item.validated_data)


def check_cell(pk: int, cell: str) -> None:
    from apps.submissions.models import Submission

    sub = Submission.objects.select_related("template").filter(pk=pk).first()
    if sub is not None:
        checks.cell(checks.model_of(sub.template.to_engine_dict(), sub.dynamic_rows), cell)


class ReviewQueueView(NoStoreMixin, APIView):
    allowed_roles = MANAGER

    @extend_schema(operation_id="review_queue", tags=[TAG], parameters=[QueueQuerySerializer], responses={200: QUEUE})
    def get(self, request: Request) -> Response:
        """Qaror kutayotgan (`submitted`, `in_review`) hisobotlar — eng eski yuborilgani birinchi."""
        query = QueueQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data
        rows = payloads.submissions().filter(status__in=REVIEWABLE)
        if "campaignId" in q:
            rows = rows.filter(campaign_id=q["campaignId"])
        if "regionId" in q:
            rows = rows.filter(region_id=q["regionId"])
        page = list(rows.order_by("submitted_at", "pk")[: q["limit"]])
        pending: dict[int, list[str]] = {}
        for sub_id, key in Justification.objects.filter(
            submission__in=[s.pk for s in page], superseded_at__isnull=True, status="pending"
        ).values_list("submission_id", "finding_key"):
            pending.setdefault(sub_id, []).append(key)
        deadlines = payloads.Deadlines()
        results = []
        for s in page:
            keys = {f.get("key") for f in s.findings or []}
            waiting = sum(1 for key in pending.get(s.pk, []) if key in keys)
            bad = any(f.get("severity") in ("block", "error") for f in s.findings or [])
            results.append(
                {
                    **payloads.summary(s, current_scope(request), deadlines),
                    "clean": not bad and not waiting,
                    "pendingJustifications": waiting,
                }
            )
        return Response({"results": results})


class BulkAcceptView(NoStoreMixin, APIView):
    allowed_roles = MANAGER

    @extend_schema(operation_id="review_bulk_accept", tags=[TAG], request=BulkSerializer, responses={200: BULK})
    def post(self, request: Request) -> Response:
        """Toza hisobotlarni qabul qiladi; qolganlari `skipped` da qaytadi."""
        return Response(transitions.bulk_accept(request, body(BulkSerializer, request)["ids"]))


class ReviewStartView(NoStoreMixin, APIView):
    allowed_roles = MANAGER

    @extend_schema(operation_id="review_start", tags=[TAG], request=None, responses={200: SubmissionSerializer})
    def post(self, request: Request, pk: int) -> Response:
        transitions.start_review(request, pk)
        return Response(fresh(request, pk))


class ReviewCommentView(NoStoreMixin, APIView):
    allowed_roles = MANAGER

    @extend_schema(operation_id="review_comment", tags=[TAG], request=CellNoteSerializer, responses={201: CommentSerializer})
    def post(self, request: Request, pk: int) -> Response:
        data = body(CellNoteSerializer, request)
        check_cell(pk, data["cell"])
        comment = transitions.review_comment(request, pk, data["cell"], data["text"])
        return Response(payloads.comment(comment), status=status.HTTP_201_CREATED)


class ReviewAcceptView(NoStoreMixin, APIView):
    allowed_roles = MANAGER

    @extend_schema(operation_id="review_accept", tags=[TAG], request=AcceptSerializer, responses={200: SubmissionSerializer})
    def post(self, request: Request, pk: int) -> Response:
        transitions.accept(request, pk, body(AcceptSerializer, request)["note"])
        return Response(fresh(request, pk))


class ReviewReturnView(NoStoreMixin, APIView):
    allowed_roles = MANAGER

    @extend_schema(operation_id="review_return", tags=[TAG], request=ReturnSerializer, responses={200: SubmissionSerializer})
    def post(self, request: Request, pk: int) -> Response:
        data = body(ReturnSerializer, request)
        cells = [dict(item) for item in data["cells"]]
        for item in cells:
            check_cell(pk, item["cell"])
        transitions.return_for_revision(request, pk, data["reason"], cells)
        return Response(fresh(request, pk))


class ReviewDecisionView(NoStoreMixin, APIView):
    allowed_roles = MANAGER

    @extend_schema(
        operation_id="review_justification_decide",
        tags=[TAG],
        request=JustificationDecisionSerializer,
        responses={200: SubmissionSerializer},
    )
    def post(self, request: Request, pk: int, justification_id: int) -> Response:
        data = body(JustificationDecisionSerializer, request)
        transitions.decide_justification(request, pk, justification_id, data["accept"], data["note"])
        return Response(fresh(request, pk))
