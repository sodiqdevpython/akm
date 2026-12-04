from django.urls import path

from . import views

urlpatterns = [
    path("submissions", views.SubmissionListView.as_view(), name="submission-list"),
    path("submissions/dump", views.SubmissionDumpView.as_view(), name="submission-dump"),
    path("submissions/submit", views.SubmissionSubmitView.as_view(), name="submission-submit"),
    path("submissions/org-result", views.OrgResultView.as_view(), name="submission-org-result"),
    path("submissions/<int:pk>", views.SubmissionDetailView.as_view(), name="submission-detail"),
    path("submissions/<int:pk>/prefill-source", views.PrefillSourceView.as_view(), name="submission-prefill-source"),
    path("submissions/<int:pk>/values", views.SubmissionValuesView.as_view(), name="submission-values"),
    path("submissions/<int:pk>/validate", views.SubmissionValidateView.as_view(), name="submission-validate"),
    path("submissions/<int:pk>/comments", views.CommentListView.as_view(), name="submission-comments"),
    path("submissions/<int:pk>/comments/<int:comment_id>/resolve", views.CommentResolveView.as_view(), name="submission-comment-resolve"),
    path("submissions/<int:pk>/attachments", views.AttachmentListView.as_view(), name="submission-attachments"),
    path("submissions/<int:pk>/attachments/<int:attachment_id>", views.AttachmentDetailView.as_view(), name="submission-attachment"),
    path(
        "submissions/<int:pk>/attachments/<int:attachment_id>/download",
        views.AttachmentDownloadView.as_view(),
        name="submission-attachment-download",
    ),
    path("submissions/<int:pk>/justifications", views.JustificationListView.as_view(), name="submission-justifications"),
    path("submissions/<int:pk>/versions/<int:number>", views.VersionDetailView.as_view(), name="submission-version"),
]
