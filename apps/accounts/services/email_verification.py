"""Email verification application service."""

import logging
import secrets
from typing import Any
from urllib.parse import urlencode

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from apps.accounts.exceptions import EmailVerificationFailed
from apps.accounts.models import User

logger = logging.getLogger("cinematch.accounts")

EMAIL_VERIFICATION_SALT = "accounts.email-verification"


class EmailVerificationService:
    """Issue and confirm short-lived tokens for account email ownership."""

    def verify(self, *, token: str) -> User:
        """Verify and activate the account represented by a signed token.

        Reusing a still-valid token for an already verified account is idempotent
        and does not reactivate a subsequently suspended account.

        Args:
            token: Signed email verification token.

        Returns:
            The verified user.

        Raises:
            EmailVerificationFailed: If the token is invalid, expired, or has no
                matching user.
        """
        payload = self._load_token(token)
        user_id = payload.get("user_id")
        email_fingerprint = payload.get("email_fingerprint")
        if not isinstance(user_id, str) or not isinstance(email_fingerprint, str):
            raise EmailVerificationFailed

        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=user_id).first()
            if user is None or not secrets.compare_digest(
                email_fingerprint, self._email_fingerprint(user.email)
            ):
                raise EmailVerificationFailed
            if user.email_verified_at is None:
                user.email_verified_at = timezone.now()
                user.is_active = True
                user.save(update_fields=["email_verified_at", "is_active"])
                logger.info(
                    "Account email verified",
                    extra={
                        "event": "auth.email_verification.succeeded",
                        "context": {"user_id": str(user.pk)},
                    },
                )
        return user

    def build_token(self, user: User) -> str:
        """Create a signed token bound to a user identifier and email.

        Args:
            user: Account awaiting email verification.

        Returns:
            A URL-safe signed token containing no password or email address.
        """
        return signing.dumps(
            {
                "user_id": str(user.pk),
                "email_fingerprint": self._email_fingerprint(user.email),
            },
            salt=EMAIL_VERIFICATION_SALT,
            compress=True,
        )

    def send(self, user: User) -> None:
        """Send email verification instructions through the configured backend.

        Args:
            user: Account that should receive verification instructions.
        """
        token = self.build_token(user)
        send_mail(
            subject="Confirm your CineMatch account",
            message=self._build_email_message(user=user, token=token),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )

    def _build_email_message(self, *, user: User, token: str) -> str:
        """Build human-usable verification instructions for API recipients.

        Args:
            user: Account that should receive verification instructions.
            token: Signed email verification token.

        Returns:
            Plain-text instructions containing either a configured confirmation
            URL or direct API verification guidance.
        """
        max_age_minutes = settings.EMAIL_VERIFICATION_MAX_AGE_SECONDS // 60
        message = (
            f"Hello {user.name},\n\n"
            "Confirm your CineMatch account with the verification link or token "
            f"below. This token expires in {max_age_minutes} minutes.\n\n"
        )
        if settings.EMAIL_VERIFICATION_CONFIRM_URL:
            separator = "&" if "?" in settings.EMAIL_VERIFICATION_CONFIRM_URL else "?"
            url = (
                f"{settings.EMAIL_VERIFICATION_CONFIRM_URL}"
                f"{separator}{urlencode({'token': token})}"
            )
            return f"{message}{url}\n\nToken:\n{token}"
        return f"{message}Send this token to POST /api/auth/email/verify/:\n\n{token}"

    def _load_token(self, token: str) -> dict[str, Any]:
        """Validate and decode an email verification token.

        Args:
            token: Signed token received from the client.

        Returns:
            The decoded token payload.

        Raises:
            EmailVerificationFailed: If signature, age, or payload type is invalid.
        """
        try:
            payload = signing.loads(
                token,
                salt=EMAIL_VERIFICATION_SALT,
                max_age=settings.EMAIL_VERIFICATION_MAX_AGE_SECONDS,
            )
        except signing.BadSignature as error:
            raise EmailVerificationFailed from error
        if not isinstance(payload, dict):
            raise EmailVerificationFailed
        return payload

    def _email_fingerprint(self, email: str) -> str:
        """Create a secret-keyed fingerprint that binds a token to an email.

        Args:
            email: Current normalized account email.

        Returns:
            A stable HMAC digest that does not expose the address in token payloads.
        """
        return salted_hmac(
            "accounts.email-verification.email", email, algorithm="sha256"
        ).hexdigest()
