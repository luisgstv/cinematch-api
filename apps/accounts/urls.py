"""URL routes for account registration and email verification."""

from django.urls import path

from apps.accounts.views import (
    EmailVerificationResendView,
    EmailVerificationView,
    LoginView,
    LogoutView,
    RegistrationView,
    TokenRefreshView,
)

app_name = "accounts"

urlpatterns = [
    path("register/", RegistrationView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("email/verify/", EmailVerificationView.as_view(), name="email-verify"),
    path(
        "email/resend/",
        EmailVerificationResendView.as_view(),
        name="email-resend",
    ),
]
