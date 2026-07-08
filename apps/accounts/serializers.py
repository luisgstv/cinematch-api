"""HTTP input and output contracts for account workflows."""

from collections.abc import Mapping
from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.models import User


class StrictSerializer(serializers.Serializer[Any]):
    """Reject fields outside the explicitly declared API contract."""

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        """Validate that a request contains no unknown fields.

        Args:
            data: Raw request data.

        Returns:
            Validated primitive field values.

        Raises:
            ValidationError: If the payload includes undeclared fields.
        """
        if isinstance(data, Mapping):
            unknown_fields = sorted(set(data) - set(self.fields))
            if unknown_fields:
                raise serializers.ValidationError(
                    {field: ["This field is not allowed."] for field in unknown_fields}
                )
        validated_data: dict[str, Any] = super().to_internal_value(data)
        return validated_data


class RegistrationInputSerializer(StrictSerializer):
    """Validate the public account registration payload."""

    name = serializers.CharField(max_length=100, trim_whitespace=True)
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(
        min_length=8, max_length=128, trim_whitespace=False, write_only=True
    )

    def validate_email(self, value: str) -> str:
        """Canonicalize an email before it reaches the registration service.

        Args:
            value: Valid email address supplied by the requester.

        Returns:
            The normalized authentication identifier.
        """
        return User.objects.normalize_email(value)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Apply Django's password policy with account attributes as context.

        Args:
            attrs: Field values that passed primitive validation.

        Returns:
            The validated registration values.

        Raises:
            ValidationError: If the password violates the configured policy.
        """
        candidate = User(email=attrs["email"], name=attrs["name"])
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages}) from error
        return attrs


class EmailVerificationInputSerializer(StrictSerializer):
    """Validate a signed email verification token."""

    token = serializers.CharField(max_length=2048, trim_whitespace=True)


class EmailVerificationResendInputSerializer(StrictSerializer):
    """Validate a privacy-preserving verification resend request."""

    email = serializers.EmailField(max_length=254)

    def validate_email(self, value: str) -> str:
        """Canonicalize the requested resend address.

        Args:
            value: Valid email address supplied by the requester.

        Returns:
            The normalized email address.
        """
        return User.objects.normalize_email(value)


class LoginInputSerializer(StrictSerializer):
    """Validate the public login payload."""

    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(
        max_length=128, trim_whitespace=False, write_only=True
    )

    def validate_email(self, value: str) -> str:
        """Canonicalize the login identifier before authentication.

        Args:
            value: Valid email address supplied by the requester.

        Returns:
            The normalized authentication identifier.
        """
        return User.objects.normalize_email(value)


class LogoutInputSerializer(StrictSerializer):
    """Validate the logout payload containing a refresh token to revoke."""

    refresh = serializers.CharField(max_length=2048, trim_whitespace=True)


class TokenPairResponseSerializer(serializers.Serializer[Any]):
    """Describe a JWT pair returned after successful authentication."""

    access = serializers.CharField()
    refresh = serializers.CharField()


class ProfileOutputSerializer(serializers.ModelSerializer[User]):
    """Describe the authenticated user's public profile."""

    class Meta:
        """Select safe profile fields exposed to the authenticated account."""

        model = User
        fields = ("id", "email", "name", "email_verified_at", "date_joined")
        read_only_fields = fields


class ProfileUpdateInputSerializer(StrictSerializer):
    """Validate mutable profile fields."""

    name = serializers.CharField(max_length=100, trim_whitespace=True)


class AcceptedResponseSerializer(serializers.Serializer[Any]):
    """Describe a generic accepted workflow response."""

    message = serializers.CharField()


class SuccessResponseSerializer(serializers.Serializer[Any]):
    """Describe a generic successful workflow response."""

    message = serializers.CharField()


class ErrorBodySerializer(serializers.Serializer[Any]):
    """Describe the stable fields inside an API error."""

    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.JSONField(allow_null=True)


class ErrorResponseSerializer(serializers.Serializer[Any]):
    """Describe the project's global API error envelope."""

    error = ErrorBodySerializer()
