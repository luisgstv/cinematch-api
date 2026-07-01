"""URL routes for account registration and email verification."""

from django.urls import path

from apps.accounts.views import (
    EmailVerificationResendView,
    EmailVerificationView,
    RegistrationView,
)

app_name = "accounts"

urlpatterns = [
    path("register/", RegistrationView.as_view(), name="register"),
    path("email/verify/", EmailVerificationView.as_view(), name="email-verify"),
    path(
        "email/resend/",
        EmailVerificationResendView.as_view(),
        name="email-resend",
    ),
]
