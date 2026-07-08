"""Logout application service."""

from typing import cast

from rest_framework_simplejwt.tokens import RefreshToken


class LogoutService:
    """Revoke refresh tokens for authenticated logout."""

    def logout(self, *, refresh_token: str) -> None:
        """Blacklist a refresh token.

        Args:
            refresh_token: Encoded refresh token supplied by the authenticated user.
        """
        token = RefreshToken(cast(RefreshToken, refresh_token))
        token.blacklist()
