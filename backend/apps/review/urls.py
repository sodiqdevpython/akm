from django.urls import path

from . import views

urlpatterns = [
    path("review/queue", views.ReviewQueueView.as_view(), name="review-queue"),
    path("review/bulk-accept", views.BulkAcceptView.as_view(), name="review-bulk-accept"),
    path("submissions/<int:pk>/review/start", views.ReviewStartView.as_view(), name="review-start"),
    path("submissions/<int:pk>/review/comment", views.ReviewCommentView.as_view(), name="review-comment"),
    path("submissions/<int:pk>/review/accept", views.ReviewAcceptView.as_view(), name="review-accept"),
    path("submissions/<int:pk>/review/return", views.ReviewReturnView.as_view(), name="review-return"),
    path(
        "submissions/<int:pk>/review/justifications/<int:justification_id>",
        views.ReviewDecisionView.as_view(),
        name="review-justification",
    ),
]
