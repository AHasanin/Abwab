"""
TDD Tests for the Account API endpoints.

These tests are written FIRST (before implementation) following TDD methodology.
They should FAIL initially, then pass after implementing the API views.
"""

import pytest
import uuid
from decimal import Decimal
from django.urls import reverse
from rest_framework import status


@pytest.fixture
def account_data():
    """Return valid account data for creation."""
    return {
        "owner_name": "John Doe",
        "currency": "USD"
    }


@pytest.fixture
def account_with_balance():
    """Create an account with a specific balance."""
    from accounts.models import Account
    return Account.objects.create(
        owner_name="Jane Smith",
        currency="EUR",
        balance=Decimal("1000.00")
    )


class TestAccountAPICreate:
    """Tests for POST /api/accounts/ endpoint."""

    def test_create_account_success(self, api_client, db, account_data):
        """POST /api/accounts/ should create a new account."""
        url = reverse("account-list")
        
        response = api_client.post(url, account_data, format="json")
        
        assert response.status_code == status.HTTP_201_CREATED
        assert "id" in response.data
        assert response.data["owner_name"] == account_data["owner_name"]
        assert response.data["currency"] == account_data["currency"]

    def test_create_account_validates_required_owner_name(self, api_client, db):
        """POST /api/accounts/ should require owner_name."""
        url = reverse("account-list")
        data = {"currency": "USD"}
        
        response = api_client.post(url, data, format="json")
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # Error is wrapped in custom format: {'error': {'details': {'owner_name': [...]}}}
        assert "owner_name" in response.data.get("error", {}).get("details", {})

    def test_create_account_validates_required_currency(self, api_client, db):
        """POST /api/accounts/ should require currency."""
        url = reverse("account-list")
        data = {"owner_name": "Test User"}
        
        response = api_client.post(url, data, format="json")
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # Error is wrapped in custom format: {'error': {'details': {'currency': [...]}}}
        assert "currency" in response.data.get("error", {}).get("details", {})

    def test_create_account_returns_201_with_account_data(self, api_client, db, account_data):
        """POST /api/accounts/ should return 201 with full account data."""
        url = reverse("account-list")
        
        response = api_client.post(url, account_data, format="json")
        
        assert response.status_code == status.HTTP_201_CREATED
        assert "id" in response.data
        assert "owner_name" in response.data
        assert "currency" in response.data
        assert "balance" in response.data
        assert "created_at" in response.data

    def test_create_account_balance_defaults_to_zero(self, api_client, db, account_data):
        """POST /api/accounts/ should default balance to 0.00."""
        url = reverse("account-list")
        
        response = api_client.post(url, account_data, format="json")
        
        assert response.status_code == status.HTTP_201_CREATED
        assert Decimal(response.data["balance"]) == Decimal("0.00")

    def test_create_account_with_initial_balance(self, api_client, db):
        """POST /api/accounts/ can accept an initial balance."""
        url = reverse("account-list")
        data = {
            "owner_name": "Rich Person",
            "currency": "USD",
            "balance": "500.00"
        }
        
        response = api_client.post(url, data, format="json")
        
        assert response.status_code == status.HTTP_201_CREATED
        assert Decimal(response.data["balance"]) == Decimal("500.00")

    def test_create_account_rejects_negative_balance(self, api_client, db):
        """POST /api/accounts/ should reject negative initial balance."""
        url = reverse("account-list")
        data = {
            "owner_name": "Negative Test",
            "currency": "USD",
            "balance": "-100.00"
        }
        
        response = api_client.post(url, data, format="json")
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # Error is wrapped in custom format: {'error': {'details': {'balance': [...]}}}
        assert "balance" in response.data.get("error", {}).get("details", {})


class TestAccountAPIRetrieve:
    """Tests for GET /api/accounts/{uuid}/ endpoint."""

    def test_retrieve_account_success(self, api_client, db, account_with_balance):
        """GET /api/accounts/{uuid}/ should return account details."""
        url = reverse("account-detail", kwargs={"pk": account_with_balance.id})
        
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data["id"] == str(account_with_balance.id)
        assert response.data["owner_name"] == account_with_balance.owner_name
        assert response.data["currency"] == account_with_balance.currency
        assert Decimal(response.data["balance"]) == account_with_balance.balance

    def test_retrieve_nonexistent_account_returns_404(self, api_client, db):
        """GET /api/accounts/{uuid}/ should return 404 for non-existent account."""
        fake_uuid = uuid.uuid4()
        url = reverse("account-detail", kwargs={"pk": fake_uuid})
        
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_retrieve_account_returns_all_fields(self, api_client, db, account_with_balance):
        """GET /api/accounts/{uuid}/ should return all account fields."""
        url = reverse("account-detail", kwargs={"pk": account_with_balance.id})
        
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert "id" in response.data
        assert "owner_name" in response.data
        assert "currency" in response.data
        assert "balance" in response.data
        assert "created_at" in response.data


class TestAccountAPIList:
    """Tests for GET /api/accounts/ endpoint."""

    def test_list_accounts_success(self, api_client, db):
        """GET /api/accounts/ should return list of accounts."""
        from accounts.models import Account
        
        # Create some accounts
        Account.objects.create(owner_name="User 1", currency="USD")
        Account.objects.create(owner_name="User 2", currency="EUR")
        
        url = reverse("account-list")
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2

    def test_list_accounts_empty(self, api_client, db):
        """GET /api/accounts/ should return empty list when no accounts exist."""
        url = reverse("account-list")
        
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    def test_list_accounts_filter_by_owner_name(self, api_client, db):
        """GET /api/accounts/?owner_name=X should filter by owner_name."""
        from accounts.models import Account
        
        Account.objects.create(owner_name="John Doe", currency="USD")
        Account.objects.create(owner_name="Jane Smith", currency="EUR")
        Account.objects.create(owner_name="John Smith", currency="GBP")
        
        url = reverse("account-list")
        response = api_client.get(url, {"owner_name": "John Doe"})
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]["owner_name"] == "John Doe"

    def test_list_accounts_filter_by_currency(self, api_client, db):
        """GET /api/accounts/?currency=X should filter by currency."""
        from accounts.models import Account
        
        Account.objects.create(owner_name="User 1", currency="USD")
        Account.objects.create(owner_name="User 2", currency="EUR")
        Account.objects.create(owner_name="User 3", currency="USD")
        
        url = reverse("account-list")
        response = api_client.get(url, {"currency": "USD"})
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2
        for account in response.data:
            assert account["currency"] == "USD"

    def test_list_accounts_filter_by_both_owner_and_currency(self, api_client, db):
        """GET /api/accounts/?owner_name=X&currency=Y should filter by both."""
        from accounts.models import Account
        
        Account.objects.create(owner_name="John Doe", currency="USD")
        Account.objects.create(owner_name="John Doe", currency="EUR")
        Account.objects.create(owner_name="Jane Smith", currency="USD")
        
        url = reverse("account-list")
        response = api_client.get(url, {"owner_name": "John Doe", "currency": "USD"})
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]["owner_name"] == "John Doe"
        assert response.data[0]["currency"] == "USD"

    def test_list_accounts_partial_owner_name_filter(self, api_client, db):
        """GET /api/accounts/?owner_name=X should support partial matching."""
        from accounts.models import Account
        
        Account.objects.create(owner_name="John Doe", currency="USD")
        Account.objects.create(owner_name="John Smith", currency="EUR")
        Account.objects.create(owner_name="Jane Doe", currency="GBP")
        
        url = reverse("account-list")
        response = api_client.get(url, {"owner_name": "John"})
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2
        for account in response.data:
            assert "John" in account["owner_name"]
