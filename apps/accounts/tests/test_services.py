"""Application service tests for account registration and verification."""

import logging
from typing import Any
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from django.conf import settings
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import override_settings

from apps.accounts.exceptions import EmailVerificationFailed, LoginFailed
from apps.accounts.models import User
from apps.accounts.services import (
    EmailVerificationService,
    LoginService,
    RegistrationService,
)
from config.logging import JsonFormatter

pytestmark = pytest.mark.django_db
email_verification_service = EmailVerificationService()
login_service = LoginService()
registration_service = RegistrationService(email_verification_service)


def _decode_jwt(token: str) -> dict[str, Any]:
    """Decode a test JWT using the configured signing key.

    Args:
        token: Encoded JWT string.

    Returns:
        The decoded token payload.
    """
    return jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])


def test_registration_service_creates_inactive_user_and_sends_token() -> None:
    """Registration persists a hashed password and sends one verification email."""
    result = registration_service.register(
        name="Movie Fan",
        email="FAN@EXAMPLE.COM",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )

    assert result.created is True
    assert result.verification_sent is True
    assert result.user.email == "fan@example.com"
    assert result.user.is_active is False
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["fan@example.com"]
    assert result.user.password != "S3cure-Cinema-2026!"  # pragma: allowlist secret


@override_settings(EMAIL_VERIFICATION_CONFIRM_URL="https://app.example.com/verify")
def test_verification_email_can_include_frontend_confirmation_url() -> None:
    """Verification mail includes a user-facing URL with the token as a parameter."""
    user = registration_service.register(
        name="Movie Fan",
        email="fan@example.com",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    ).user

    parsed_url = urlparse(mail.outbox[0].body.splitlines()[4])
    query = parse_qs(parsed_url.query)

    assert parsed_url.scheme == "https"
    assert parsed_url.netloc == "app.example.com"
    assert parsed_url.path == "/verify"
    assert query["token"][0]
    assert email_verification_service.verify(token=query["token"][0]) == user


def test_duplicate_registration_preserves_original_account_and_resends() -> None:
    """A duplicate unverified registration changes no identity data but resends."""
    original = registration_service.register(
        name="Original Name",
        email="fan@example.com",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    ).user
    original_password = original.password

    result = registration_service.register(
        name="Replacement Name",
        email="FAN@example.com",
        password="An0ther-Secure-2026!",  # pragma: allowlist secret
    )
    original.refresh_from_db()

    assert result.created is False
    assert result.verification_sent is True
    assert original.name == "Original Name"
    assert original.password == original_password
    assert len(mail.outbox) == 2


def test_duplicate_verified_registration_sends_no_email() -> None:
    """A verified account is neither modified nor emailed by duplicate registration."""
    user = User.objects.create_superuser(
        email="fan@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )
    mail.outbox.clear()

    result = registration_service.register(
        name="Other Name",
        email="fan@example.com",
        password="An0ther-Secure-2026!",  # pragma: allowlist secret
    )

    assert result.user == user
    assert result.created is False
    assert result.verification_sent is False
    assert mail.outbox == []


def test_registration_service_enforces_django_password_policy() -> None:
    """Direct service callers cannot bypass the configured password validators."""
    with pytest.raises(ValidationError):
        registration_service.register(
            name="Movie Fan",
            email="fan@example.com",
            password="password",  # pragma: allowlist secret
        )

    assert User.objects.count() == 0
    assert mail.outbox == []


def test_email_verification_activates_account() -> None:
    """A valid signed token timestamps verification and enables authentication."""
    user = User.objects.create_user(
        email="fan@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )

    verified = email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )

    assert verified.email_verified_at is not None
    assert verified.is_active is True


def test_email_verification_is_idempotent_without_reactivating_suspension() -> None:
    """Token replay succeeds but cannot reactivate an already verified suspension."""
    user = User.objects.create_user(
        email="fan@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )
    token = email_verification_service.build_token(user)
    email_verification_service.verify(token=token)
    user.is_active = False
    user.save(update_fields=["is_active"])

    verified = email_verification_service.verify(token=token)

    assert verified.email_verified_at is not None
    assert verified.is_active is False


@override_settings(EMAIL_VERIFICATION_MAX_AGE_SECONDS=-1)
def test_expired_email_verification_token_is_rejected() -> None:
    """A token older than the configured lifetime cannot activate its account."""
    user = User.objects.create_user(
        email="fan@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )
    token = email_verification_service.build_token(user)

    with pytest.raises(EmailVerificationFailed):
        email_verification_service.verify(token=token)

    user.refresh_from_db()
    assert user.is_active is False
    assert user.email_verified_at is None


def test_invalid_email_verification_token_is_rejected() -> None:
    """A malformed token produces the same domain error as an expired token."""
    with pytest.raises(EmailVerificationFailed):
        email_verification_service.verify(token="not-a-signed-token")


def test_email_change_invalidates_previously_issued_token() -> None:
    """A token issued for an old address cannot verify a changed account email."""
    user = User.objects.create_user(
        email="old@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )
    token = email_verification_service.build_token(user)
    user.email = "new@example.com"
    user.save(update_fields=["email"])

    with pytest.raises(EmailVerificationFailed):
        email_verification_service.verify(token=token)

    user.refresh_from_db()
    assert user.is_active is False
    assert user.email_verified_at is None


def test_resend_only_emails_an_existing_unverified_account() -> None:
    """Resend reports an internal boolean but sends only for eligible accounts."""
    user = User.objects.create_user(
        email="fan@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )

    assert registration_service.resend_verification(email="FAN@example.com") is True
    assert (
        registration_service.resend_verification(email="missing@example.com") is False
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )
    assert registration_service.resend_verification(email="fan@example.com") is False
    assert len(mail.outbox) == 1


def test_login_service_issues_tokens_for_verified_account() -> None:
    """A verified active account can exchange credentials for JWT tokens."""
    user = User.objects.create_user(
        email="fan@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )

    tokens = login_service.login(
        email="FAN@example.com",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )

    access = _decode_jwt(tokens.access)
    refresh = _decode_jwt(tokens.refresh)
    assert access["user_id"] == str(user.pk)
    assert refresh["user_id"] == str(user.pk)


def test_login_service_rejects_unverified_account_generically() -> None:
    """An unverified account cannot obtain tokens even with a valid password."""
    User.objects.create_user(
        email="fan@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )

    with pytest.raises(LoginFailed):
        login_service.login(
            email="fan@example.com",
            password="S3cure-Cinema-2026!",  # pragma: allowlist secret
        )


def test_login_service_rejects_invalid_password_generically() -> None:
    """Invalid credentials raise the same domain error used for ineligible accounts."""
    user = User.objects.create_user(
        email="fan@example.com",
        name="Movie Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )

    with pytest.raises(LoginFailed):
        login_service.login(
            email="fan@example.com",
            password="wrong-password",  # pragma: allowlist secret
        )


def test_authentication_logs_exclude_email_password_and_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Authentication lifecycle events contain no credentials or token secrets."""
    caplog.set_level(logging.INFO, logger="cinematch.accounts")
    password = "S3cure-Cinema-2026!"  # pragma: allowlist secret
    email = "private@example.com"
    user = registration_service.register(
        name="Private Fan", email=email, password=password
    ).user
    token = email_verification_service.build_token(user)
    email_verification_service.verify(token=token)
    tokens = login_service.login(email=email, password=password)

    output = "\n".join(JsonFormatter().format(record) for record in caplog.records)

    assert email not in output
    assert password not in output
    assert token not in output
    assert tokens.access not in output
    assert tokens.refresh not in output
    assert str(user.pk) in output
