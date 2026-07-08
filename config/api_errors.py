"""Consistent error responses for the REST API."""

import logging
from typing import Any

from rest_framework.exceptions import APIException, ErrorDetail, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("cinematch.api")

STATUS_MESSAGES = {
    400: "Invalid request data.",
    401: "Authentication is required.",
    403: "You do not have permission to perform this action.",
    404: "Resource not found.",
    405: "Method not allowed.",
    406: "Requested response format is not available.",
    415: "Unsupported media type.",
    429: "Too many requests.",
}


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Convert DRF exceptions into the CineMatch error envelope.

    Args:
        exc: Exception raised while processing an API request.
        context: DRF exception context including the view and request.

    Returns:
        A response containing a stable error code, message, and optional details.
    """
    response = exception_handler(exc, context)
    if response is None:
        logger.exception(
            "Unhandled API request failure",
            exc_info=exc,
            extra={"event": "api.request.failed"},
        )
        return Response(
            _error_payload("internal_error", "An unexpected error occurred."),
            status=500,
        )

    code = _error_code(exc)
    details = _error_details(exc, response.data)
    message = _error_message(exc, response.status_code)
    response.data = _error_payload(code, message, details)
    return response


def _error_code(exc: Exception) -> str:
    """Resolve the stable top-level code for an API exception.

    Args:
        exc: Exception being rendered.

    Returns:
        A stable machine-readable error code.
    """
    if isinstance(exc, ValidationError):
        return "validation_error"
    if isinstance(exc, APIException):
        codes = exc.get_codes()
        if isinstance(codes, str):
            return codes
        if isinstance(codes, dict):
            code = codes.get("code")
            if isinstance(code, str):
                return code
    return "request_error"


def _error_message(exc: Exception, status_code: int) -> str:
    """Resolve a safe human-readable message for an API exception.

    Args:
        exc: Exception being rendered.
        status_code: HTTP status returned by DRF.

    Returns:
        A generic message that does not expose internal details.
    """
    public_message = getattr(exc, "public_message", None)
    if isinstance(public_message, str):
        return public_message
    return STATUS_MESSAGES.get(status_code, "The request could not be completed.")


def _error_details(exc: Exception, data: Any) -> Any | None:
    """Preserve structured validation details while hiding general exception text.

    Args:
        exc: Exception being rendered.
        data: Original response data produced by DRF.

    Returns:
        Normalized field details for validation errors, or None.
    """
    if not isinstance(exc, ValidationError):
        return None
    return _normalize_details(data)


def _normalize_details(value: Any) -> Any:
    """Convert nested DRF error details into JSON-friendly objects.

    Args:
        value: Nested error detail value.

    Returns:
        A structure containing explicit message and code values.
    """
    if isinstance(value, dict):
        return {key: _normalize_details(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_details(item) for item in value]
    if isinstance(value, ErrorDetail):
        return {"code": value.code, "message": str(value)}
    return {"code": "invalid", "message": str(value)}


def _error_payload(
    code: str, message: str, details: Any | None = None
) -> dict[str, dict[str, Any]]:
    """Build the public error envelope.

    Args:
        code: Stable machine-readable error code.
        message: Safe human-readable summary.
        details: Optional structured validation details.

    Returns:
        The standard API error object.
    """
    return {"error": {"code": code, "message": message, "details": details}}
