"""Public API tests for account registration and email verification."""

import pytest
from django.core import mail
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import UntypedToken

from apps.accounts.models import User
from apps.accounts.services import EmailVerificationService

pytestmark = pytest.mark.django_db

STRONG_PASSWORD = "S3cure-Cinema-2026!"  # pragma: allowlist secret
email_verification_service = EmailVerificationService()


def _registration_payload(email: str = "fan@example.com") -> dict[str, str]:
    """Build a valid registration request payload.

    Args:
        email: Email to include in the request.

    Returns:
        A complete valid registration payload.
    """
    return {"name": "Movie Fan", "email": email, "password": STRONG_PASSWORD}


def test_anonymous_user_can_register_without_receiving_sensitive_data() -> None:
    """Anonymous registration returns only a generic accepted message."""
    response = APIClient().post(
        reverse("accounts:register"), _registration_payload(), format="json"
    )

    assert response.status_code == 202
    assert set(response.json()) == {"message"}
    assert "fan@example.com" not in response.content.decode()
    assert STRONG_PASSWORD not in response.content.decode()
    user = User.objects.get()
    assert user.is_active is False
    assert user.email_verified_at is None
    assert len(mail.outbox) == 1


def test_duplicate_registration_has_indistinguishable_public_response() -> None:
    """Existing and new emails receive the same registration status and body."""
    client = APIClient()
    first = client.post(
        reverse("accounts:register"), _registration_payload(), format="json"
    )
    second = client.post(
        reverse("accounts:register"),
        _registration_payload("FAN@EXAMPLE.COM"),
        format="json",
    )

    assert second.status_code == first.status_code == 202
    assert second.json() == first.json()
    assert User.objects.count() == 1


def test_registration_validation_uses_global_error_envelope() -> None:
    """Invalid fields return stable codes and detailed field validation errors."""
    response = APIClient().post(
        reverse("accounts:register"),
        {"name": "", "email": "invalid", "password": "123"},
        format="json",
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "Invalid request data."
    assert error["details"]["email"][0]["code"] == "invalid"
    assert error["details"]["password"][0]["code"] == "min_length"
    assert User.objects.count() == 0


def test_registration_rejects_unknown_fields() -> None:
    """Undeclared registration fields are rejected instead of silently ignored."""
    payload = _registration_payload()
    payload["is_staff"] = "true"

    response = APIClient().post(reverse("accounts:register"), payload, format="json")

    assert response.status_code == 400
    assert response.json()["error"]["details"]["is_staff"][0]["code"] == ("invalid")
    assert User.objects.count() == 0


def test_registration_rejects_unsupported_methods_with_envelope() -> None:
    """The registration endpoint exposes POST only and wraps method errors."""
    response = APIClient().get(reverse("accounts:register"))

    assert response.status_code == 405
    assert response.json() == {
        "error": {
            "code": "method_not_allowed",
            "message": "Method not allowed.",
            "details": None,
        }
    }


def test_registration_is_throttled_after_five_requests_per_ip() -> None:
    """The sixth registration attempt from one IP is rejected for abuse control."""
    client = APIClient()
    for index in range(5):
        response = client.post(
            reverse("accounts:register"),
            _registration_payload(f"fan{index}@example.com"),
            format="json",
        )
        assert response.status_code == 202

    response = client.post(
        reverse("accounts:register"),
        _registration_payload("blocked@example.com"),
        format="json",
    )

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "throttled"


def test_valid_token_verifies_and_activates_account() -> None:
    """The public verification endpoint activates an unverified account."""
    user = User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )

    response = APIClient().post(
        reverse("accounts:email-verify"),
        {"token": email_verification_service.build_token(user)},
        format="json",
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Email verified successfully."}
    user.refresh_from_db()
    assert user.is_active is True
    assert user.email_verified_at is not None


def test_invalid_token_returns_generic_verification_error() -> None:
    """An invalid token reveals no account state or signature diagnostics."""
    response = APIClient().post(
        reverse("accounts:email-verify"),
        {"token": "invalid-token"},
        format="json",
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "code": "email_verification_failed",
            "message": "The verification token is invalid or expired.",
            "details": None,
        }
    }


def test_resend_response_does_not_reveal_account_state() -> None:
    """Resend returns the same response for unverified and missing accounts."""
    User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    client = APIClient()
    existing = client.post(
        reverse("accounts:email-resend"),
        {"email": "fan@example.com"},
        format="json",
    )
    missing = client.post(
        reverse("accounts:email-resend"),
        {"email": "missing@example.com"},
        format="json",
    )

    assert existing.status_code == missing.status_code == 202
    assert existing.json() == missing.json()
    assert len(mail.outbox) == 1


def test_verified_user_can_login_and_receive_tokens() -> None:
    """A verified active account can obtain JWT tokens from the public API."""
    user = User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )

    response = APIClient().post(
        reverse("accounts:login"),
        {"email": "FAN@example.com", "password": STRONG_PASSWORD},
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access", "refresh"}
    assert UntypedToken(body["access"])["user_id"] == str(user.pk)
    assert UntypedToken(body["refresh"])["user_id"] == str(user.pk)
    assert "fan@example.com" not in response.content.decode()
    assert STRONG_PASSWORD not in response.content.decode()


def test_login_failures_use_the_same_generic_error() -> None:
    """Invalid, missing, and unverified accounts share one public failure shape."""
    verified = User.objects.create_user(
        email="verified@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(verified)
    )
    User.objects.create_user(
        email="unverified@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    client = APIClient()

    wrong_password = client.post(
        reverse("accounts:login"),
        {
            "email": "verified@example.com",
            "password": "wrong-password",  # pragma: allowlist secret
        },
        format="json",
    )
    unverified = client.post(
        reverse("accounts:login"),
        {"email": "unverified@example.com", "password": STRONG_PASSWORD},
        format="json",
    )
    missing = client.post(
        reverse("accounts:login"),
        {"email": "missing@example.com", "password": STRONG_PASSWORD},
        format="json",
    )

    expected = {
        "error": {
            "code": "authentication_failed",
            "message": "Unable to log in with the provided credentials.",
            "details": None,
        }
    }
    assert wrong_password.status_code == unverified.status_code == missing.status_code
    assert wrong_password.status_code == 401
    assert wrong_password.json() == unverified.json() == missing.json() == expected


def test_login_is_throttled_after_five_requests_per_ip() -> None:
    """The sixth login attempt from one IP is rejected for abuse control."""
    client = APIClient()
    for _ in range(5):
        response = client.post(
            reverse("accounts:login"),
            {"email": "missing@example.com", "password": STRONG_PASSWORD},
            format="json",
        )
        assert response.status_code == 401

    response = client.post(
        reverse("accounts:login"),
        {"email": "missing@example.com", "password": STRONG_PASSWORD},
        format="json",
    )

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "throttled"


def test_refresh_token_returns_a_new_access_token() -> None:
    """A valid refresh token returns fresh tokens and blacklists the old refresh."""
    user = User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )
    user.refresh_from_db()
    login = APIClient().post(
        reverse("accounts:login"),
        {"email": "fan@example.com", "password": STRONG_PASSWORD},
        format="json",
    )
    original_refresh = login.json()["refresh"]

    response = APIClient().post(
        reverse("accounts:token-refresh"),
        {"refresh": original_refresh},
        format="json",
    )
    replay = APIClient().post(
        reverse("accounts:token-refresh"),
        {"refresh": original_refresh},
        format="json",
    )

    assert response.status_code == 200
    assert set(response.json()) == {"access", "refresh"}
    assert UntypedToken(response.json()["access"])["user_id"] == str(user.pk)
    assert UntypedToken(response.json()["refresh"])["user_id"] == str(user.pk)
    assert response.json()["refresh"] != original_refresh
    assert original_refresh not in response.content.decode()
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "token_not_valid"


def test_invalid_refresh_token_uses_global_error_envelope() -> None:
    """An invalid refresh token returns a safe envelope without token diagnostics."""
    response = APIClient().post(
        reverse("accounts:token-refresh"),
        {"refresh": "invalid-refresh-token"},
        format="json",
    )

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "token_not_valid",
            "message": "Authentication is required.",
            "details": None,
        }
    }
    assert "invalid-refresh-token" not in response.content.decode()


def test_authenticated_user_can_logout_by_blacklisting_refresh_token() -> None:
    """Logout revokes the supplied refresh token and returns no sensitive body."""
    user = User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )
    login = APIClient().post(
        reverse("accounts:login"),
        {"email": "fan@example.com", "password": STRONG_PASSWORD},
        format="json",
    )
    access_token = login.json()["access"]
    refresh_token = login.json()["refresh"]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")

    response = client.post(
        reverse("accounts:logout"), {"refresh": refresh_token}, format="json"
    )
    refresh = APIClient().post(
        reverse("accounts:token-refresh"), {"refresh": refresh_token}, format="json"
    )

    assert response.status_code == 204
    assert response.content == b""
    assert refresh.status_code == 401
    assert refresh.json()["error"]["code"] == "token_not_valid"


def test_logout_requires_authentication() -> None:
    """Anonymous users cannot submit refresh tokens to the logout endpoint."""
    response = APIClient().post(
        reverse("accounts:logout"), {"refresh": "invalid-token"}, format="json"
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_authenticated_user_can_read_own_profile() -> None:
    """A JWT-authenticated user can read only the safe profile representation."""
    user = User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )
    user.refresh_from_db()
    login = APIClient().post(
        reverse("accounts:login"),
        {"email": "fan@example.com", "password": STRONG_PASSWORD},
        format="json",
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")

    response = client.get(reverse("me"))

    assert response.status_code == 200
    assert user.email_verified_at is not None
    body = response.json()
    assert body == {
        "id": str(user.pk),
        "email": "fan@example.com",
        "name": "Movie Fan",
        "email_verified_at": user.email_verified_at.isoformat().replace("+00:00", "Z"),
        "date_joined": user.date_joined.isoformat().replace("+00:00", "Z"),
    }
    assert "password" not in body
    assert "is_staff" not in body
    assert "is_superuser" not in body


def test_anonymous_user_cannot_read_profile() -> None:
    """Anonymous requests cannot access the current-user profile endpoint."""
    response = APIClient().get(reverse("me"))

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "not_authenticated",
            "message": "Authentication is required.",
            "details": None,
        }
    }


def test_authenticated_user_can_update_name_only() -> None:
    """A JWT-authenticated user can update their display name and nothing else."""
    user = User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )
    login = APIClient().post(
        reverse("accounts:login"),
        {"email": "fan@example.com", "password": STRONG_PASSWORD},
        format="json",
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")

    response = client.patch(reverse("me"), {"name": "Updated Fan"}, format="json")

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Fan"
    user.refresh_from_db()
    assert user.name == "Updated Fan"
    assert user.email == "fan@example.com"


def test_profile_update_rejects_forbidden_fields() -> None:
    """Profile updates reject fields outside the explicit public contract."""
    user = User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )
    login = APIClient().post(
        reverse("accounts:login"),
        {"email": "fan@example.com", "password": STRONG_PASSWORD},
        format="json",
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")

    response = client.patch(
        reverse("me"),
        {"name": "Updated Fan", "email": "other@example.com", "is_staff": True},
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["details"]["email"][0]["code"] == "invalid"
    assert response.json()["error"]["details"]["is_staff"][0]["code"] == "invalid"
    user.refresh_from_db()
    assert user.email == "fan@example.com"
    assert user.is_staff is False


def test_profile_endpoint_rejects_full_update() -> None:
    """The current-user profile endpoint supports PATCH but not PUT."""
    user = User.objects.create_user(
        email="fan@example.com", name="Movie Fan", password=STRONG_PASSWORD
    )
    email_verification_service.verify(
        token=email_verification_service.build_token(user)
    )
    login = APIClient().post(
        reverse("accounts:login"),
        {"email": "fan@example.com", "password": STRONG_PASSWORD},
        format="json",
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")

    response = client.put(reverse("me"), {"name": "Updated Fan"}, format="json")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
