"""Account domain models."""

import uuid
from typing import Any

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class UserManager(BaseUserManager["User"]):
    """Create users whose authentication identifier is an email address."""

    @classmethod
    def normalize_email(cls, email: str | None) -> str:
        """Normalize the complete email address for stable identity matching.

        Args:
            email: Raw email address.

        Returns:
            A stripped and case-folded email address.
        """
        return super().normalize_email(email or "").strip().casefold()

    def create_user(
        self, email: str, name: str, password: str | None = None, **extra_fields: Any
    ) -> "User":
        """Create and persist a regular user.

        Args:
            email: Authentication email address.
            name: User-facing display name.
            password: Raw password to hash, or None for an unusable password.
            **extra_fields: Additional model fields.

        Returns:
            The persisted user.

        Raises:
            ValueError: If email or name is blank.
        """
        return self._create_user(email, name, password, **extra_fields)

    def create_superuser(
        self, email: str, name: str, password: str | None = None, **extra_fields: Any
    ) -> "User":
        """Create a verified administrative user.

        Args:
            email: Authentication email address.
            name: User-facing display name.
            password: Raw password to hash.
            **extra_fields: Additional model fields.

        Returns:
            The persisted administrative user.

        Raises:
            ValueError: If required administrative flags are false.
        """
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("email_verified_at", timezone.now())
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, name, password, **extra_fields)

    def _create_user(
        self, email: str, name: str, password: str | None, **extra_fields: Any
    ) -> "User":
        """Build, hash, and persist a user through the shared creation path.

        Args:
            email: Authentication email address.
            name: User-facing display name.
            password: Raw password to hash, or None for an unusable password.
            **extra_fields: Additional model fields.

        Returns:
            The persisted user.

        Raises:
            ValueError: If email or name is blank.
        """
        if not email:
            raise ValueError("Email is required.")
        normalized_name = name.strip()
        if not normalized_name:
            raise ValueError("Name is required.")
        user = self.model(
            email=self.normalize_email(email), name=normalized_name, **extra_fields
        )
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser, PermissionsMixin):
    """Represent a CineMatch account identified by email."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    name = models.CharField(max_length=100)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now, editable=False)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        """Define account ordering and database identity constraints."""

        ordering = ("-date_joined",)
        constraints = [
            models.UniqueConstraint(
                Lower("email"), name="accounts_user_email_ci_unique"
            )
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Persist canonical email and display-name values.

        Args:
            *args: Positional arguments accepted by Django's save method.
            **kwargs: Keyword arguments accepted by Django's save method.
        """
        self.email = type(self).objects.normalize_email(self.email)
        self.name = self.name.strip()
        super().save(*args, **kwargs)

    def get_full_name(self) -> str:
        """Return the user's display name.

        Returns:
            The complete display name.
        """
        return self.name

    def get_short_name(self) -> str:
        """Return the user's display name for concise interfaces.

        Returns:
            The display name.
        """
        return self.name

    def __str__(self) -> str:
        """Return the normalized account email for administrative display.

        Returns:
            The normalized email address.
        """
        return self.email
