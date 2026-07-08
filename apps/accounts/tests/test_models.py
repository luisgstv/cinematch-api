"""Model tests for CineMatch accounts."""

import pytest
from django.db import IntegrityError

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_user_manager_creates_inactive_user_with_normalized_identity() -> None:
    """A regular account starts unverified and stores normalized identity data."""
    user = User.objects.create_user(
        email="  Movie.Fan@EXAMPLE.COM ",
        name="  Movie Fan  ",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )

    assert user.email == "movie.fan@example.com"
    assert user.name == "Movie Fan"
    assert user.is_active is False
    assert user.email_verified_at is None
    assert user.check_password("S3cure-Cinema-2026!")
    assert str(user) == "movie.fan@example.com"
    assert user.get_full_name() == "Movie Fan"
    assert user.get_short_name() == "Movie Fan"


def test_user_email_is_unique_without_case_sensitivity() -> None:
    """The database rejects a second account using another email casing."""
    User.objects.create_user(
        email="fan@example.com",
        name="First Fan",
        password="S3cure-Cinema-2026!",  # pragma: allowlist secret
    )

    with pytest.raises(IntegrityError):
        User.objects.create_user(
            email="FAN@EXAMPLE.COM",
            name="Second Fan",
            password="An0ther-Secure-2026!",  # pragma: allowlist secret
        )


def test_user_manager_rejects_blank_required_identity_fields() -> None:
    """The manager rejects users without the required email or display name."""
    with pytest.raises(ValueError, match="Email is required"):
        User.objects.create_user(
            email="",
            name="Movie Fan",
            password="password",  # pragma: allowlist secret
        )
    with pytest.raises(ValueError, match="Name is required"):
        User.objects.create_user(
            email="fan@example.com",
            name="   ",
            password="password",  # pragma: allowlist secret
        )


def test_superuser_is_active_and_verified() -> None:
    """Administrative accounts are immediately active and email-verified."""
    user = User.objects.create_superuser(
        email="admin@example.com",
        name="Admin",
        password="S3cure-Admin-2026!",  # pragma: allowlist secret
    )

    assert user.is_staff is True
    assert user.is_superuser is True
    assert user.is_active is True
    assert user.email_verified_at is not None


def test_superuser_rejects_disabled_administrative_flags() -> None:
    """The manager refuses a superuser missing required privilege flags."""
    with pytest.raises(ValueError, match="is_staff"):
        User.objects.create_superuser(
            email="admin@example.com",
            name="Admin",
            password="S3cure-Admin-2026!",  # pragma: allowlist secret
            is_staff=False,
        )
