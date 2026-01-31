"""
Tests for the Transaction model.

Phase 3.1: Transaction Model (TDD)
"""

import pytest
import uuid
from decimal import Decimal
from django.db import IntegrityError
from django.core.exceptions import ValidationError

from accounts.models import Transaction, Account
from accounts.tests.factories import AccountFactory, TransactionFactory


@pytest.mark.django_db
class TestTransactionModel:
    """Test cases for the Transaction model."""

    # 3.1.1 - Transaction has UUID primary key
    def test_transaction_has_uuid_primary_key(self):
        """Test that Transaction uses UUID as primary key."""
        account = AccountFactory()
        transaction = TransactionFactory(account=account)
        
        assert transaction.id is not None
        assert isinstance(transaction.id, uuid.UUID)
        assert transaction.pk == transaction.id

    # 3.1.2 - Transaction has required fields
    def test_transaction_has_required_fields(self):
        """Test that Transaction has all required fields."""
        account = AccountFactory()
        transaction = TransactionFactory(
            account=account,
            transaction_type='CREDIT',
            amount=Decimal('100.00'),
            description='Test transaction'
        )
        
        # Verify all required fields exist and are set
        assert transaction.account == account
        assert transaction.transaction_type == 'CREDIT'
        assert transaction.amount == Decimal('100.00')
        assert transaction.description == 'Test transaction'
        assert transaction.created_at is not None

    def test_transaction_requires_account(self):
        """Test that account is required."""
        with pytest.raises((IntegrityError, ValidationError)):
            Transaction.objects.create(
                transaction_type='CREDIT',
                amount=Decimal('100.00'),
                description='No account'
            )

    def test_transaction_requires_type(self):
        """Test that transaction_type is required."""
        account = AccountFactory()
        transaction = Transaction(
            account=account,
            amount=Decimal('100.00'),
            description='No type'
        )
        with pytest.raises(ValidationError):
            transaction.full_clean()

    def test_transaction_requires_amount(self):
        """Test that amount is required."""
        account = AccountFactory()
        with pytest.raises((IntegrityError, ValidationError)):
            Transaction.objects.create(
                account=account,
                transaction_type='CREDIT',
                description='No amount'
            )

    # 3.1.3 - Transaction type is CREDIT or DEBIT enum
    def test_transaction_type_credit(self):
        """Test that CREDIT is a valid transaction type."""
        account = AccountFactory()
        transaction = TransactionFactory(account=account, transaction_type='CREDIT')
        transaction.full_clean()  # Should not raise
        assert transaction.transaction_type == 'CREDIT'

    def test_transaction_type_debit(self):
        """Test that DEBIT is a valid transaction type."""
        account = AccountFactory()
        transaction = TransactionFactory(account=account, transaction_type='DEBIT')
        transaction.full_clean()  # Should not raise
        assert transaction.transaction_type == 'DEBIT'

    def test_transaction_type_invalid_rejected(self):
        """Test that invalid transaction types are rejected."""
        account = AccountFactory()
        transaction = Transaction(
            account=account,
            transaction_type='INVALID',
            amount=Decimal('100.00'),
            description='Invalid type'
        )
        with pytest.raises(ValidationError):
            transaction.full_clean()

    # 3.1.4 - Transaction external_idempotency_key is nullable but unique if present
    def test_idempotency_key_nullable(self):
        """Test that external_idempotency_key can be null."""
        account = AccountFactory()
        transaction = TransactionFactory(
            account=account,
            external_idempotency_key=None
        )
        assert transaction.external_idempotency_key is None

    def test_idempotency_key_unique_when_present(self):
        """Test that external_idempotency_key must be unique when present."""
        account = AccountFactory()
        idempotency_key = 'unique-key-123'
        
        TransactionFactory(
            account=account,
            external_idempotency_key=idempotency_key
        )
        
        # Second transaction with same key should fail
        with pytest.raises((IntegrityError, ValidationError)):
            TransactionFactory(
                account=account,
                external_idempotency_key=idempotency_key
            )

    def test_multiple_null_idempotency_keys_allowed(self):
        """Test that multiple transactions can have null idempotency_key."""
        account = AccountFactory()
        
        tx1 = TransactionFactory(account=account, external_idempotency_key=None)
        tx2 = TransactionFactory(account=account, external_idempotency_key=None)
        
        # Both should be created successfully
        assert tx1.id != tx2.id
        assert tx1.external_idempotency_key is None
        assert tx2.external_idempotency_key is None

    # 3.1.5 - Transaction is immutable (no update allowed)
    def test_transaction_immutable_after_creation(self):
        """Test that transactions cannot be updated after creation."""
        account = AccountFactory()
        transaction = TransactionFactory(
            account=account,
            amount=Decimal('100.00'),
            transaction_type='CREDIT'
        )
        original_amount = transaction.amount
        
        # Attempt to modify should raise error
        transaction.amount = Decimal('200.00')
        with pytest.raises(ValidationError):
            transaction.save()
        
        # Verify the original value is unchanged in DB
        transaction.refresh_from_db()
        assert transaction.amount == original_amount

    def test_transaction_str_representation(self):
        """Test the string representation of a Transaction."""
        account = AccountFactory(owner_name='Test User')
        transaction = TransactionFactory(
            account=account,
            transaction_type='CREDIT',
            amount=Decimal('50.00')
        )
        
        str_repr = str(transaction)
        assert 'CREDIT' in str_repr
        assert '50.00' in str_repr


@pytest.mark.django_db
class TestTransactionAmountValidation:
    """Test amount validation for transactions."""

    def test_amount_must_be_positive(self):
        """Test that amount must be greater than 0."""
        account = AccountFactory()
        transaction = Transaction(
            account=account,
            transaction_type='CREDIT',
            amount=Decimal('0.00'),
            description='Zero amount'
        )
        with pytest.raises(ValidationError):
            transaction.full_clean()

    def test_negative_amount_rejected(self):
        """Test that negative amounts are rejected."""
        account = AccountFactory()
        transaction = Transaction(
            account=account,
            transaction_type='CREDIT',
            amount=Decimal('-50.00'),
            description='Negative amount'
        )
        with pytest.raises(ValidationError):
            transaction.full_clean()

    def test_amount_has_two_decimal_places(self):
        """Test that amount supports exactly 2 decimal places."""
        account = AccountFactory()
        transaction = TransactionFactory(
            account=account,
            amount=Decimal('123.45')
        )
        assert transaction.amount == Decimal('123.45')
