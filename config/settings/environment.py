"""Typed environment variable helpers."""

import os
from collections.abc import Callable

from django.core.exceptions import ImproperlyConfigured


def env(name: str, *, default: str | None = None, required: bool = False) -> str:
    """Read an environment variable.

    Args:
        name: Environment variable name.
        default: Value used when the variable is absent.
        required: Whether an absent or blank value is invalid.

    Returns:
        The configured or default value.

    Raises:
        ImproperlyConfigured: If a required variable is absent or blank.
    """
    value = os.getenv(name, default)
    if required and not value:
        raise ImproperlyConfigured(f"Required environment variable {name} is missing")
    return value or ""


def env_bool(name: str, *, default: bool = False) -> bool:
    """Read a strict boolean environment variable.

    Args:
        name: Environment variable name.
        default: Value used when the variable is absent.

    Returns:
        The parsed boolean value.

    Raises:
        ImproperlyConfigured: If the configured value is not a supported boolean.
    """
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized not in {"true", "false", "1", "0"}:
        raise ImproperlyConfigured(f"{name} must be true, false, 1, or 0")
    return normalized in {"true", "1"}


def env_int(name: str, *, default: int) -> int:
    """Read an integer environment variable.

    Args:
        name: Environment variable name.
        default: Value used when the variable is absent.

    Returns:
        The parsed integer value.

    Raises:
        ImproperlyConfigured: If the configured value is not an integer.
    """
    return _convert(name, int, default)


def _convert[T](name: str, converter: Callable[[str], T], default: T) -> T:
    """Read and convert an environment variable.

    Args:
        name: Environment variable name.
        converter: Callable used to convert the configured string.
        default: Value used when the variable is absent.

    Returns:
        The converted environment value or the provided default.

    Raises:
        ImproperlyConfigured: If the configured value cannot be converted.
    """
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return converter(value)
    except ValueError as error:
        raise ImproperlyConfigured(f"{name} has an invalid value") from error


def env_list(name: str, *, default: str = "") -> list[str]:
    """Read a comma-separated environment variable.

    Args:
        name: Environment variable name.
        default: Value used when the variable is absent.

    Returns:
        A list of non-empty, stripped values.
    """
    values = env(name, default=default).split(",")
    return [item.strip() for item in values if item.strip()]
