"""OpenAPI schema and documentation views."""

from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import IsAdminUser


class AdminSpectacularAPIView(SpectacularAPIView):
    """Expose the OpenAPI schema only to administrator users."""

    permission_classes = [IsAdminUser]


class AdminSpectacularSwaggerView(SpectacularSwaggerView):
    """Expose the Swagger UI only to administrator users."""

    permission_classes = [IsAdminUser]
