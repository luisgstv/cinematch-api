"""Profile application service."""

from apps.accounts.models import User


class ProfileService:
    """Read and update the authenticated user's profile."""

    def update(self, *, user: User, name: str) -> User:
        """Update mutable profile fields for one authenticated user.

        Args:
            user: Authenticated account being updated.
            name: New display name.

        Returns:
            The updated user.

        Raises:
            ValidationError: If the resulting user state violates model rules.
        """
        user.name = name.strip()
        user.full_clean(
            exclude=["password"], validate_unique=False, validate_constraints=False
        )
        user.save(update_fields=["name"])
        return user
