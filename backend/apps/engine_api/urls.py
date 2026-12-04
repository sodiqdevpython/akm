from django.urls import path

from . import views

urlpatterns = [
    path("meta", views.MetaView.as_view(), name="engine-meta"),
    path("validate", views.ValidateView.as_view(), name="engine-validate"),
    path("validate-set", views.ValidateSetView.as_view(), name="engine-validate-set"),
    path("precheck", views.PrecheckView.as_view(), name="engine-precheck"),
    path("kpi", views.KpiView.as_view(), name="engine-kpi"),
]
