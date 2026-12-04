from django.urls import path

from . import views

urlpatterns = [
    path("analytics/campaigns/<int:pk>/results", views.ResultsView.as_view(), name="analytics-results"),
    path("analytics/campaigns/<int:pk>/aggregate", views.AggregateView.as_view(), name="analytics-aggregate"),
    path("analytics/campaigns/<int:pk>/kpi", views.KpiView.as_view(), name="analytics-kpi"),
    path("analytics/campaigns/<int:pk>/export", views.ExportView.as_view(), name="analytics-export"),
]
