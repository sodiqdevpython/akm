from django.urls import path

from . import views

urlpatterns = [
    path("campaigns", views.CampaignListView.as_view(), name="campaign-list"),
    path("campaigns/<int:pk>", views.CampaignDetailView.as_view(), name="campaign-detail"),
    path("campaigns/<int:pk>/publish", views.CampaignPublishView.as_view(), name="campaign-publish"),
    path("campaigns/<int:pk>/extend", views.CampaignExtendView.as_view(), name="campaign-extend"),
    path("campaigns/<int:pk>/close-preview", views.CampaignClosePreviewView.as_view(), name="campaign-close-preview"),
    path("campaigns/<int:pk>/close", views.CampaignCloseView.as_view(), name="campaign-close"),
    path("campaigns/<int:pk>/remind", views.CampaignRemindView.as_view(), name="campaign-remind"),
    path("campaigns/<int:pk>/monitoring", views.CampaignMonitoringView.as_view(), name="campaign-monitoring"),
]
