"""
Pytest configuration and fixtures for the accounts app tests.
"""

import os
import pytest
from rest_framework.test import APIClient
from django.conf import settings


def pytest_configure():
    """
    Configure Django settings for testing.
    Uses SQLite for faster test execution.
    """
    settings.DATABASES['default'] = {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
        'ATOMIC_REQUESTS': True,
    }


@pytest.fixture
def api_client():
    """
    Returns a DRF APIClient instance for making API requests in tests.
    """
    return APIClient()


@pytest.fixture
def api_client_with_credentials(api_client):
    """
    Returns an authenticated API client.
    For now, returns the same client since we don't have auth implemented.
    Can be extended later for authentication tests.
    """
    return api_client


@pytest.fixture(autouse=True)
def enable_db_access_for_all_tests(db):
    """
    Automatically enable database access for all tests.
    """
    pass


@pytest.fixture
def sample_currency():
    """
    Returns a sample currency code.
    """
    return "USD"


@pytest.fixture
def sample_currencies():
    """
    Returns a list of sample currency codes for testing.
    """
    return ["USD", "EUR", "GBP", "JPY"]
