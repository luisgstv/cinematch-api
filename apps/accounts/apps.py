"""Accounts application configuration."""

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Configure the accounts domain application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
