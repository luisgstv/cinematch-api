"""HTTP request correlation and completion logging."""

import logging
import time
import uuid
from collections.abc import Callable

from django.http import HttpRequest, HttpResponseBase

logger = logging.getLogger("cinematch.http")


class RequestObservabilityMiddleware:
    """Attach a safe request identifier and emit one completion event."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        """Store the next middleware callable.

        Args:
            get_response: Callable that processes the request.
        """
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        """Correlate a request, return its identifier, and log completion.

        Args:
            request: Incoming Django request.

        Returns:
            The downstream response with an X-Request-ID header.
        """
        request_id = str(uuid.uuid4())
        setattr(request, "request_id", request_id)
        started_at = time.monotonic()
        response = self.get_response(request)
        response["X-Request-ID"] = request_id
        duration_ms = round((time.monotonic() - started_at) * 1000, 2)
        user = getattr(request, "user", None)
        authenticated = bool(user and user.is_authenticated)
        context: dict[str, object] = {
            "request_id": request_id,
            "method": request.method,
            "route": _route_name(request),
            "status_code": response.status_code,
            "duration_ms": duration_ms,
            "authenticated": authenticated,
        }
        if user is not None and user.is_authenticated:
            context["user_id"] = str(user.pk)
        logger.info(
            "Request completed",
            extra={"event": "http.request.completed", "context": context},
        )
        return response


def _route_name(request: HttpRequest) -> str:
    """Return the normalized resolver route when available.

    Args:
        request: Completed Django request.

    Returns:
        The route template or a safe fallback label.
    """
    resolver_match = request.resolver_match
    return resolver_match.route if resolver_match else "unresolved"
