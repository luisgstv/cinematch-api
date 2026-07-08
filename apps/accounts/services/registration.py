"""Account registration application service."""

import logging
from dataclasses import dataclass

from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction

from apps.accounts.exceptions import RegistrationFailed
from apps.accounts.models import User
from apps.accounts.services.email_verification import EmailVerificationService

logger = logging.getLogger("cinematch.accounts")


@dataclass(frozen=True, slots=True)
class RegistrationResult:
    """Describe the internal result of a privacy-preserving registration attempt."""

    user: User
    created: bool
    verification_sent: bool


class RegistrationService:
    """Create accounts and coordinate their email verification instructions."""

    def __init__(
        self, email_verification_service: EmailVerificationService | None = None
    ) -> None:
        """Configure the email verification collaborator.

        Args:
            email_verification_service: Service used to send verification messages.
        """
        self.email_verification_service = (
            email_verification_service or EmailVerificationService()
        )

    def register(self, *, name: str, email: str, password: str) -> RegistrationResult:
        """Register an inactive user and send email verification instructions.

        Existing accounts are never modified. An existing unverified account
        receives fresh instructions so the public response need not reveal whether
        it existed.

        Args:
            name: Required user-facing display name.
            email: Email used as the authentication identifier.
            password: Raw password validated and hashed by Django.

        Returns:
            Internal registration outcome for tests and operational coordination.

        Raises:
            ValidationError: If identity data or password violates policy.
            RegistrationFailed: If a concurrent conflict cannot be resolved safely.
        """
        normalized_email = User.objects.normalize_email(email)
        candidate = User(email=normalized_email, name=name.strip())
        candidate.full_clean(
            exclude=["password"], validate_unique=False, validate_constraints=False
        )
        validate_password(password, user=candidate)

        user = User.objects.filter(email=normalized_email).first()
        created = False
        if user is None:
            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        email=normalized_email, name=name, password=password
                    )
                    created = True
            except IntegrityError as error:
                user = User.objects.filter(email=normalized_email).first()
                if user is None:
                    raise RegistrationFailed from error

        verification_sent = user.email_verified_at is None
        if verification_sent:
            self.email_verification_service.send(user)

        if created:
            logger.info(
                "Account registration accepted",
                extra={
                    "event": "auth.registration.created",
                    "context": {"user_id": str(user.pk)},
                },
            )
        return RegistrationResult(
            user=user, created=created, verification_sent=verification_sent
        )

    def resend_verification(self, *, email: str) -> bool:
        """Send fresh instructions only when an unverified account exists.

        Args:
            email: Address supplied by the anonymous requester.

        Returns:
            True when an email was sent, otherwise False. Callers must not expose
            this distinction in the public response.
        """
        normalized_email = User.objects.normalize_email(email)
        user = User.objects.filter(
            email=normalized_email, email_verified_at__isnull=True
        ).first()
        if user is None:
            return False
        self.email_verification_service.send(user)
        return True
