"""Public application exceptions for account workflows."""

from rest_framework.exceptions import APIException


class RegistrationFailed(APIException):
    """Report a registration conflict without disclosing account existence."""

    status_code = 400
    default_code = "registration_failed"
    default_detail = "Registration could not be completed."
    public_message = "Unable to create account with the provided data."


class EmailVerificationFailed(APIException):
    """Report an invalid verification attempt without exposing account state."""

    status_code = 400
    default_code = "email_verification_failed"
    default_detail = "Email verification could not be completed."
    public_message = "The verification token is invalid or expired."
