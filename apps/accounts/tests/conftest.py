"""Shared fixtures for accounts tests."""

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_throttle_cache() -> None:
    """Ensure rate-limit state does not leak between account API scenarios."""
    cache.clear()
