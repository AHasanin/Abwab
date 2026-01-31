"""
Sanity test to verify the test infrastructure is working correctly.
"""

import pytest


class TestInfrastructure:
    """
    Tests to verify the test infrastructure is set up correctly.
    """

    def test_pytest_works(self):
        """Verify pytest is running."""
        assert True

    def test_django_settings_loaded(self):
        """Verify Django settings are loaded correctly."""
        from django.conf import settings
        assert settings.DEBUG is not None
        assert 'accounts' in settings.INSTALLED_APPS
        assert 'rest_framework' in settings.INSTALLED_APPS

    def test_database_connection(self, db):
        """Verify database connection works."""
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            result = cursor.fetchone()
            assert result[0] == 1

    def test_api_client_fixture(self, api_client):
        """Verify API client fixture is available."""
        from rest_framework.test import APIClient
        assert isinstance(api_client, APIClient)

    def test_sample_currency_fixture(self, sample_currency):
        """Verify sample_currency fixture works."""
        assert sample_currency == "USD"

    def test_sample_currencies_fixture(self, sample_currencies):
        """Verify sample_currencies fixture works."""
        assert "USD" in sample_currencies
        assert "EUR" in sample_currencies
        assert len(sample_currencies) == 4
