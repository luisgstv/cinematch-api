"""Structured logging utilities."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

SENSITIVE_FIELDS = frozenset(
    {
        "api_key",
        "authorization",
        "cookie",
        "csrf_token",
        "database_url",
        "django_secret_key",
        "password",
        "postgres_password",
        "refresh_token",
        "secret",
        "token",
    }
)


class JsonFormatter(logging.Formatter):
    """Format log records as one sanitized JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialize a log record using the observability core schema.

        Args:
            record: Standard logging record to serialize.

        Returns:
            A compact JSON string with sanitized structured context.
        """
        fields = _build_fields(record, default_environment="production")
        return json.dumps(fields, default=str, separators=(",", ":"))


class ConsoleFormatter(logging.Formatter):
    """Format structured log fields as tab-separated key-value pairs."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialize a log record for readable local console output.

        Args:
            record: Standard logging record to serialize.

        Returns:
            Tab-separated key-value fields on a single line.
        """
        fields = _build_fields(record, default_environment="local")
        return "\t".join(
            f"{key}={json.dumps(value, default=str, ensure_ascii=False)}"
            for key, value in fields.items()
        )


def _build_fields(
    record: logging.LogRecord, *, default_environment: str
) -> dict[str, Any]:
    """Build the shared structured fields for a log record.

    Args:
        record: Standard logging record to normalize.
        default_environment: Environment used when the record has no explicit value.

    Returns:
        Structured and sanitized fields ready for serialization.
    """
    fields = {
        "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
        "level": record.levelname,
        "event": getattr(record, "event", "application.log"),
        "service": "cinematch_api",
        "environment": getattr(record, "environment", default_environment),
        "logger": record.name,
        "message": record.getMessage(),
    }
    context = getattr(record, "context", {})
    if isinstance(context, dict):
        fields.update(_redact(context))
    return fields


def _redact(value: Any) -> Any:
    """Recursively redact values whose keys are security-sensitive.

    Args:
        value: Arbitrary structured value to sanitize.

    Returns:
        A sanitized copy of dictionaries and lists, or the original scalar value.
    """
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _is_sensitive(key) else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _is_sensitive(key: str) -> bool:
    """Determine whether a structured logging key contains sensitive data.

    Args:
        key: Field name to evaluate.

    Returns:
        True when the field must be redacted; otherwise, False.
    """
    normalized = key.lower()
    return normalized in SENSITIVE_FIELDS or normalized.endswith(
        ("_key", "_password", "_secret", "_token")
    )
