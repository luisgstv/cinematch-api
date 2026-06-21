"""Tests for the project foundation."""

import ast
import importlib
import json
import logging
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import Client

from config.logging import ConsoleFormatter, JsonFormatter


def test_source_functions_and_classes_have_docstrings() -> None:
    """Ensure every maintained function and class has explanatory documentation."""
    source_paths = [Path("config"), Path("apps"), Path("tests"), Path("manage.py")]
    missing: list[str] = []

    for source_path in source_paths:
        python_files = (
            [source_path] if source_path.is_file() else source_path.glob("**/*.py")
        )
        for python_file in python_files:
            if "migrations" in python_file.parts:
                continue
            tree = ast.parse(python_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(
                    node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
                ):
                    if ast.get_docstring(node) is None:
                        missing.append(f"{python_file}:{node.lineno}:{node.name}")

    assert not missing, "Missing docstrings:\n" + "\n".join(missing)


def test_django_setup_uses_secure_api_defaults() -> None:
    """Verify tests use non-debug settings, closed API permissions, and eager tasks."""
    assert settings.DEBUG is False
    assert settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"] == [
        "rest_framework.permissions.IsAuthenticated"
    ]
    assert settings.CELERY_TASK_ALWAYS_EAGER is True


def test_admin_login_is_available() -> None:
    """Verify the Django project boots and serves the built-in admin login page."""
    response = Client().get("/admin/login/")
    assert response.status_code == 200


def test_production_requires_secret_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify production startup fails safely when its secret key is absent."""
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "api.example.com")
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        importlib.import_module("config.settings.production")


def test_invalid_boolean_configuration_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify malformed boolean and integer environment values fail explicitly."""
    from config.settings.environment import env_bool, env_int

    monkeypatch.setenv("INVALID_BOOL", "sometimes")
    with pytest.raises(ImproperlyConfigured, match="INVALID_BOOL"):
        env_bool("INVALID_BOOL")

    monkeypatch.setenv("INVALID_INTEGER", "many")
    with pytest.raises(ImproperlyConfigured, match="INVALID_INTEGER"):
        env_int("INVALID_INTEGER", default=1)


def test_production_settings_are_hardened(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify valid production configuration enables required security controls."""
    monkeypatch.setenv(
        "DJANGO_SECRET_KEY",
        "production-only-key-with-more-than-fifty-characters-123456",
    )
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "api.example.com")
    monkeypatch.setenv("DJANGO_CSRF_TRUSTED_ORIGINS", "https://api.example.com")
    monkeypatch.setenv("POSTGRES_DB", "cinematch")
    monkeypatch.setenv("POSTGRES_USER", "cinematch")
    monkeypatch.setenv("POSTGRES_PASSWORD", "database-secret")
    monkeypatch.setenv("POSTGRES_HOST", "db.internal")
    monkeypatch.setenv("REDIS_URL", "rediss://redis.internal:6379/0")

    production = importlib.import_module("config.settings.production")

    assert production.DEBUG is False
    assert production.ALLOWED_HOSTS == ["api.example.com"]
    assert production.SECURE_SSL_REDIRECT is True
    assert production.SESSION_COOKIE_SECURE is True
    assert production.DATABASES["default"]["HOST"] == "db.internal"
    assert production.CELERY_BROKER_URL.startswith("rediss://")
    assert production.LOGGING["handlers"]["console"]["formatter"] == "json"


def test_development_settings_are_local_only() -> None:
    """Verify development enables debugging only for local hosts and console logs."""
    development = importlib.import_module("config.settings.development")

    assert development.DEBUG is True
    assert "localhost" in development.ALLOWED_HOSTS
    assert development.LOGGING["handlers"]["console"]["formatter"] == "console"


def test_json_logs_redact_sensitive_context() -> None:
    """Verify production JSON logs preserve context while recursively hiding secrets."""
    record = logging.LogRecord(
        name="cinematch.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Configuration checked",
        args=(),
        exc_info=None,
    )
    record.event = "application.configuration.checked"
    record.context = {
        "request_id": "request-1",
        "token": "do-not-log",
        "provider": {"api_key": "also-secret"},  # pragma: allowlist secret
        "items": [
            {"database_password": "nested-secret"}  # pragma: allowlist secret
        ],
    }

    payload = json.loads(JsonFormatter().format(record))

    assert payload["event"] == "application.configuration.checked"
    assert payload["request_id"] == "request-1"
    assert payload["token"] == "[REDACTED]"  # noqa: S105
    assert payload["provider"]["api_key"] == "[REDACTED]"
    assert payload["items"][0]["database_password"] == "[REDACTED]"  # noqa: S105
    assert "do-not-log" not in JsonFormatter().format(record)


def test_console_logs_are_tab_separated_and_redacted() -> None:
    """Verify local logs are tab-separated, escaped, structured, and sanitized."""
    record = logging.LogRecord(
        name="cinematch.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Configuration\tchecked",
        args=(),
        exc_info=None,
    )
    record.event = "application.configuration.checked"
    record.context = {
        "request_id": "request-1",
        "api_key": "do-not-log",  # pragma: allowlist secret
    }

    output = ConsoleFormatter().format(record)
    fields = dict(field.split("=", 1) for field in output.split("\t"))

    assert json.loads(fields["environment"]) == "local"
    assert json.loads(fields["message"]) == "Configuration\tchecked"
    assert json.loads(fields["api_key"]) == "[REDACTED]"
    assert "do-not-log" not in output
