"""HTTP views for account registration and email verification."""

from typing import Any

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenRefreshView as SimpleJWTTokenRefreshView

from apps.accounts.serializers import (
    AcceptedResponseSerializer,
    EmailVerificationInputSerializer,
    EmailVerificationResendInputSerializer,
    ErrorResponseSerializer,
    LoginInputSerializer,
    RegistrationInputSerializer,
    SuccessResponseSerializer,
    TokenPairResponseSerializer,
)
from apps.accounts.services import (
    EmailVerificationService,
    LoginService,
    RegistrationService,
)

email_verification_service = EmailVerificationService()
login_service = LoginService()
registration_service = RegistrationService(email_verification_service)

REGISTRATION_ACCEPTED_MESSAGE = "Verification instructions will be sent to this email."
VERIFICATION_RESEND_MESSAGE = "New instructions will be sent to this email."
VERIFICATION_SUCCESS_MESSAGE = "Email verified successfully."


@extend_schema_view(
    post=extend_schema(
        operation_id="auth_token_refresh",
        description=(
            "Allow a caller with a valid refresh token to obtain a new short-lived "
            "access token and rotated refresh token. After rotation, the previous "
            "refresh token is blacklisted and cannot be reused."
        ),
        auth=[],
        request=TokenRefreshSerializer,
        responses={
            200: TokenPairResponseSerializer,
            401: OpenApiResponse(
                ErrorResponseSerializer, description="Invalid or expired refresh token."
            ),
            429: OpenApiResponse(
                ErrorResponseSerializer, description="Refresh rate exceeded."
            ),
        },
        tags=["Authentication"],
    )
)
class TokenRefreshView(SimpleJWTTokenRefreshView):
    """Issue a new access token from a valid Simple JWT refresh token."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "token_refresh"


class LoginView(generics.GenericAPIView[Any]):
    """Authenticate a verified account and return JWT tokens."""

    serializer_class = LoginInputSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        operation_id="auth_login",
        description=(
            "Allow an anonymous caller to exchange verified account credentials "
            "for a short-lived access token and refresh token. Accounts that are "
            "unverified, inactive, missing, or using an invalid password receive "
            "the same generic failure response."
        ),
        auth=[],
        request=LoginInputSerializer,
        responses={
            200: TokenPairResponseSerializer,
            400: OpenApiResponse(
                ErrorResponseSerializer, description="Invalid login payload."
            ),
            401: OpenApiResponse(
                ErrorResponseSerializer, description="Authentication failed."
            ),
            429: OpenApiResponse(
                ErrorResponseSerializer, description="Login rate exceeded."
            ),
        },
        tags=["Authentication"],
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Validate credentials and return JWT tokens for a verified account.

        Args:
            request: Incoming anonymous HTTP request.
            *args: Positional URL arguments.
            **kwargs: Keyword URL arguments.

        Returns:
            A JWT access and refresh token pair.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = login_service.login(**serializer.validated_data)
        return Response({"access": tokens.access, "refresh": tokens.refresh})


class RegistrationView(generics.CreateAPIView[Any]):
    """Accept anonymous account registration requests."""

    serializer_class = RegistrationInputSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "registration"

    @extend_schema(
        operation_id="auth_register",
        description=(
            "Allow an anonymous caller to create an inactive account and send a "
            "30-minute email verification token. The response does not disclose "
            "whether the email already exists."
        ),
        auth=[],
        request=RegistrationInputSerializer,
        responses={
            202: AcceptedResponseSerializer,
            400: OpenApiResponse(
                ErrorResponseSerializer, description="Invalid registration data."
            ),
            429: OpenApiResponse(
                ErrorResponseSerializer, description="Registration rate exceeded."
            ),
        },
        tags=["Authentication"],
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Validate and execute privacy-preserving account registration.

        Args:
            request: Incoming anonymous HTTP request.
            *args: Positional URL arguments.
            **kwargs: Keyword URL arguments.

        Returns:
            A generic accepted response after registration processing.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        registration_service.register(**serializer.validated_data)
        return Response(
            {"message": REGISTRATION_ACCEPTED_MESSAGE},
            status=status.HTTP_202_ACCEPTED,
        )


class EmailVerificationView(generics.GenericAPIView[Any]):
    """Confirm an account email using a short-lived signed token."""

    serializer_class = EmailVerificationInputSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email_verification"

    @extend_schema(
        operation_id="auth_email_verify",
        description=(
            "Allow an anonymous caller to verify the account email and activate the "
            "account. Reusing a valid token after confirmation is idempotent."
        ),
        auth=[],
        request=EmailVerificationInputSerializer,
        responses={
            200: SuccessResponseSerializer,
            400: OpenApiResponse(
                ErrorResponseSerializer, description="Invalid or expired token."
            ),
            429: OpenApiResponse(
                ErrorResponseSerializer, description="Verification rate exceeded."
            ),
        },
        tags=["Authentication"],
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Validate a signed token and activate its account.

        Args:
            request: Incoming anonymous HTTP request.
            *args: Positional URL arguments.
            **kwargs: Keyword URL arguments.

        Returns:
            A confirmation message for a valid token.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email_verification_service.verify(token=serializer.validated_data["token"])
        return Response({"message": VERIFICATION_SUCCESS_MESSAGE})


class EmailVerificationResendView(generics.GenericAPIView[Any]):
    """Resend verification without revealing whether an account exists."""

    serializer_class = EmailVerificationResendInputSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email_verification_resend"

    @extend_schema(
        operation_id="auth_email_verification_resend",
        description=(
            "Allow an anonymous caller to request a new 30-minute token when an "
            "unverified account exists. The response is identical for missing, "
            "verified, and unverified accounts."
        ),
        auth=[],
        request=EmailVerificationResendInputSerializer,
        responses={
            202: AcceptedResponseSerializer,
            400: OpenApiResponse(
                ErrorResponseSerializer, description="Invalid email data."
            ),
            429: OpenApiResponse(
                ErrorResponseSerializer, description="Resend rate exceeded."
            ),
        },
        tags=["Authentication"],
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Validate and execute a privacy-preserving resend request.

        Args:
            request: Incoming anonymous HTTP request.
            *args: Positional URL arguments.
            **kwargs: Keyword URL arguments.

        Returns:
            A generic accepted response regardless of account state.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        registration_service.resend_verification(
            email=serializer.validated_data["email"]
        )
        return Response(
            {"message": VERIFICATION_RESEND_MESSAGE},
            status=status.HTTP_202_ACCEPTED,
        )
