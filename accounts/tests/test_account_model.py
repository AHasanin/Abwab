"""
TDD Tests for the Account model.

These tests are written FIRST (before implementation) following TDD methodology.
They should FAIL initially, then pass after implementing the Account model.
"""

import pytest
import uuid
from decimal import Decimal
from django.db import IntegrityError
from django.utils import timezone


class TestAccountModel:
    """Tests for the Account model."""

    def test_account_has_uuid_primary_key(self, db):
        """Account should have a UUID as primary key."""
        from accounts.models import Account
        
        account = Account.objects.create(
            owner_name="John Doe",
            currency="USD"
        )
        
        # Verify id is a valid UUID
        assert account.id is not None
        assert isinstance(account.id, uuid.UUID)

    def test_account_has_required_fields(self, db):
        """Account should have owner_name, currency, balance, and created_at fields."""
        from accounts.models import Account
        
        account = Account.objects.create(
            owner_name="Jane Smith",
            currency="EUR"
        )
        
        assert hasattr(account, 'id')
        assert hasattr(account, 'owner_name')
        assert hasattr(account, 'currency')
        assert hasattr(account, 'balance')
        assert hasattr(account, 'created_at')

    def test_account_balance_defaults_to_zero(self, db):
        """Account balance should default to 0 when not specified."""
        from accounts.models import Account
        
        account = Account.objects.create(
            owner_name="Bob Wilson",
            currency="GBP"
        )
        
        assert account.balance == Decimal('0.00')

    def test_account_balance_is_decimal(self, db):
        """Account balance should be a Decimal type with 2 decimal places."""
        from accounts.models import Account
        
        account = Account.objects.create(
            owner_name="Alice Brown",
            currency="USD",
            balance=Decimal('100.50')
        )
        
        assert isinstance(account.balance, Decimal)
        assert account.balance == Decimal('100.50')

    def test_account_balance_precision(self, db):
        """Account balance should maintain precision for currency amounts."""
        from accounts.models import Account
        
        account = Account.objects.create(
            owner_name="Test User",
            currency="USD",
            balance=Decimal('999999999.99')
        )
        
        account.refresh_from_db()
        assert account.balance == Decimal('999999999.99')

    def test_account_created_at_auto_set(self, db):
        """Account created_at should be automatically set on creation."""
        from accounts.models import Account
        
        before_create = timezone.now()
        account = Account.objects.create(
            owner_name="Time Test",
            currency="USD"
        )
        after_create = timezone.now()
        
        assert account.created_at is not None
        assert before_create <= account.created_at <= after_create

    def test_account_owner_name_required(self, db):
        """Account should require owner_name."""
        from accounts.models import Account
        
        with pytest.raises((IntegrityError, ValueError)):
            Account.objects.create(
                owner_name=None,
                currency="USD"
            )

    def test_account_currency_required(self, db):
        """Account should require currency."""
        from accounts.models import Account
        
        with pytest.raises((IntegrityError, ValueError)):
            Account.objects.create(
                owner_name="Test User",
                currency=None
            )

    def test_account_currency_max_length(self, db):
        """Account currency should be a short string (ISO 4217 code)."""
        from accounts.models import Account
        
        account = Account.objects.create(
            owner_name="Currency Test",
            currency="USD"
        )
        
        assert len(account.currency) <= 3

    def test_account_str_representation(self, db):
        """Account should have a meaningful string representation."""
        from accounts.models import Account
        
        account = Account.objects.create(
            owner_name="String Test",
            currency="EUR"
        )
        
        str_repr = str(account)
        assert "String Test" in str_repr or str(account.id) in str_repr

    def test_account_balance_cannot_be_negative_on_create(self, db):
        """Account should not allow negative balance on creation."""
        from accounts.models import Account
        from django.core.exceptions import ValidationError
        
        account = Account(
            owner_name="Negative Test",
            currency="USD",
            balance=Decimal('-100.00')
        )
        
        with pytest.raises(ValidationError):
            account.full_clean()

    def test_multiple_accounts_can_exist(self, db):
        """Multiple accounts can be created with different UUIDs."""
        from accounts.models import Account
        
        account1 = Account.objects.create(owner_name="User 1", currency="USD")
        account2 = Account.objects.create(owner_name="User 2", currency="EUR")
        
        assert account1.id != account2.id
        assert Account.objects.count() == 2
