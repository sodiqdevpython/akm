from django.urls import path

from .audit_views import AuditListView
from .auth_views import LoginView, LogoutView, MeView, RoleView
from .views import HealthView, SystemSettingsView

urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("auth/login", LoginView.as_view(), name="auth-login"),
    path("auth/logout", LogoutView.as_view(), name="auth-logout"),
    path("auth/me", MeView.as_view(), name="auth-me"),
    path("auth/role", RoleView.as_view(), name="auth-role"),
    path("audit", AuditListView.as_view(), name="audit-list"),
    path("settings/system", SystemSettingsView.as_view(), name="settings-system"),
]
