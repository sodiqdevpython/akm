from django.urls import path

from . import views

urlpatterns = [
    path("passports/regions", views.PassportRegionListView.as_view(), name="passport-regions"),
    path("passports/regions/<int:pk>", views.RegionPassportView.as_view(), name="passport-region"),
    path("passports/districts/<int:pk>", views.DistrictPassportView.as_view(), name="passport-district"),
    path("passports/organizations/<int:pk>", views.OrganizationPassportView.as_view(), name="passport-organization"),
]
