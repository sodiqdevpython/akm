from django.urls import path

from .views import (
    OrganizationActivateView,
    OrganizationArchiveView,
    OrganizationBuildingView,
    OrganizationConfirmView,
    OrganizationDetailView,
    OrganizationListView,
    OrganizationMoveView,
    OrganizationPhotoFileView,
    ProfileRequestDecisionView,
    ProfileRequestListView,
    RegionListView,
)

urlpatterns = [
    path("regions", RegionListView.as_view(), name="region-list"),
    path("organizations", OrganizationListView.as_view(), name="organization-list"),
    path("organizations/profile-requests", ProfileRequestListView.as_view(), name="profile-request-list"),
    path("organizations/profile-requests/<int:pk>/decision", ProfileRequestDecisionView.as_view(), name="profile-request-decision"),
    path("organizations/<int:pk>", OrganizationDetailView.as_view(), name="organization-detail"),
    path("organizations/<int:pk>/archive", OrganizationArchiveView.as_view(), name="organization-archive"),
    path("organizations/<int:pk>/activate", OrganizationActivateView.as_view(), name="organization-activate"),
    path("organizations/<int:pk>/move", OrganizationMoveView.as_view(), name="organization-move"),
    path("organizations/<int:pk>/photos/<int:photo_id>/file", OrganizationPhotoFileView.as_view(), name="organization-photo-file"),
    path("organizations/<int:pk>/building", OrganizationBuildingView.as_view(), name="organization-building"),
    path("organizations/<int:pk>/confirm", OrganizationConfirmView.as_view(), name="organization-confirm"),
]
