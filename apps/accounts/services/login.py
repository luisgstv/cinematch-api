"""Login application service."""

import logging
from dataclasses import dataclass

from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.exceptions import LoginFailed
from apps.accounts.models import User

logger = logging.getLogger("cinematch.accounts")


@dataclass(frozen=True, slots=True)
class LoginTokens:
    """Represent a JWT pair issued after a successful login."""

    access: str
    refresh: str


class LoginService:
    """Authenticate verified users and issue JWT credentials."""

    def login(self, *, email: str, password: str) -> LoginTokens:
        """Authenticate a user by email and password.

        Args:
            email: Email authentication identifier supplied by the caller.
            password: Raw password supplied by the caller.

        Returns:
            A freshly issued access and refresh token pair.

        Raises:
            LoginFailed: If credentials are invalid or the account is not eligible
                to authenticate.
        """
        normalized_email = User.objects.normalize_email(email)
        user = authenticate(username=normalized_email, password=password)
        if (
            not isinstance(user, User)
            or not user.is_active
            or user.email_verified_at is None
        ):
            raise LoginFailed

        refresh = RefreshToken.for_user(user)
        logger.info(
            "Account login succeeded",
            extra={
                "event": "auth.login.succeeded",
                "context": {"user_id": str(user.pk)},
            },
        )
        return LoginTokens(access=str(refresh.access_token), refresh=str(refresh))
