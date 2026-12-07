from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("staff/positions", views.PositionListView.as_view(), name="staff-positions"),
    path("staff/positions/<int:pk>", views.PositionDetailView.as_view(), name="staff-position"),
    path("staff/departments", views.DepartmentListView.as_view(), name="staff-departments"),
    path("staff/employees", views.EmployeeListView.as_view(), name="staff-employees"),
    path("staff/employees/export", views.EmployeeExportView.as_view(), name="staff-employees-export"),
    path("staff/employees/<int:pk>", views.EmployeeDetailView.as_view(), name="staff-employee"),
    path("staff/employees/<int:pk>/documents", views.EmployeeDocumentListView.as_view(), name="staff-documents"),
    path(
        "staff/employees/<int:pk>/documents/<int:document_id>",
        views.EmployeeDocumentDetailView.as_view(),
        name="staff-document",
    ),
    path(
        "staff/employees/<int:pk>/documents/<int:document_id>/download",
        views.EmployeeDocumentDownloadView.as_view(),
        name="staff-document-download",
    ),
    path("staff/stats", views.StaffStatsView.as_view(), name="staff-stats"),
    path("staff/units/<int:org_id>", views.StaffUnitsView.as_view(), name="staff-units"),
]
