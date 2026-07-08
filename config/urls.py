"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path

from apps.accounts.views import CurrentUserProfileView
from config.schema import AdminSpectacularAPIView, AdminSpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/me/", CurrentUserProfileView.as_view(), name="me"),
    path("api/schema/", AdminSpectacularAPIView.as_view(), name="api-schema"),
    path(
        "api/docs/",
        AdminSpectacularSwaggerView.as_view(url_name="api-schema"),
        name="api-docs",
    ),
]
