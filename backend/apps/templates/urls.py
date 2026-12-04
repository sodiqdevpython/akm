from django.urls import path

from . import settings_views, views

urlpatterns = [
    path("templates", views.TemplateListView.as_view(), name="template-list"),
    path("templates/<int:pk>", views.TemplateDetailView.as_view(), name="template-detail"),
    path("templates/<int:pk>/publish", views.TemplatePublishView.as_view(), name="template-publish"),
    path("templates/<int:pk>/new-version", views.TemplateNewVersionView.as_view(), name="template-new-version"),
    path("templates/<int:pk>/duplicate", views.TemplateDuplicateView.as_view(), name="template-duplicate"),
    path("templates/<int:pk>/archive", views.TemplateArchiveView.as_view(), name="template-archive"),
    path("templates/<int:pk>/precheck", views.TemplatePrecheckView.as_view(), name="template-precheck"),
    # global ball sozlamalari (docs/campaigns-spec.md, 4-bo'lim)
    path("settings/scoring", settings_views.ScoringSettingsView.as_view(), name="settings-scoring"),
]
