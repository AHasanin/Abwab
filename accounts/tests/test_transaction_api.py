"""
Tests for the Transaction API.

Phase 3.2 - 3.6: Transaction API (TDD)
"""

import pytest
from decimal import Decimal
from django.urls import reverse
from rest_framework import status

from accounts.models import Transaction, Account
from accounts.tests.factories import AccountFactory, TransactionFactory


@pytest.mark.django_db
class TestTransactionCreateAPI:
    """Test cases for creating transactions via API (Phase 3.2)."""

    # 3.2.1 - POST /api/accounts/{uuid}/transactions/ creates transaction
    def test_create_credit_transaction(self, api_client):
        """Test creating a CREDIT transaction via API."""
        account = AccountFactory(balance=Decimal('0.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '100.00',
            'description': 'Initial deposit'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['transaction_type'] == 'CREDIT'
        assert Decimal(response.data['amount']) == Decimal('100.00')
        assert response.data['description'] == 'Initial deposit'
        assert 'id' in response.data
        assert 'created_at' in response.data

    def test_create_debit_transaction(self, api_client):
        """Test creating a DEBIT transaction via API."""
        account = AccountFactory(balance=Decimal('200.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'DEBIT',
            'amount': '50.00',
            'description': 'Withdrawal'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['transaction_type'] == 'DEBIT'
        assert Decimal(response.data['amount']) == Decimal('50.00')

    # 3.2.2 - Amount must be > 0 (validation error)
    def test_zero_amount_rejected(self, api_client):
        """Test that zero amount is rejected."""
        account = AccountFactory()
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '0.00',
            'description': 'Zero deposit'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # Check for amount error in response (may be wrapped in error dict)
        error_data = response.data.get('error', {}).get('details', response.data)
        assert 'amount' in error_data

    def test_negative_amount_rejected(self, api_client):
        """Test that negative amount is rejected."""
        account = AccountFactory()
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '-50.00',
            'description': 'Negative deposit'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # Check for amount error in response (may be wrapped in error dict)
        error_data = response.data.get('error', {}).get('details', response.data)
        assert 'amount' in error_data

    # 3.2.3 - CREDIT transaction increases account balance
    def test_credit_increases_balance(self, api_client):
        """Test that CREDIT transaction increases account balance."""
        initial_balance = Decimal('100.00')
        credit_amount = Decimal('50.00')
        account = AccountFactory(balance=initial_balance)
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': str(credit_amount),
            'description': 'Deposit'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        # Refresh account from database
        account.refresh_from_db()
        assert account.balance == initial_balance + credit_amount

    # 3.2.4 - DEBIT transaction decreases account balance
    def test_debit_decreases_balance(self, api_client):
        """Test that DEBIT transaction decreases account balance."""
        initial_balance = Decimal('100.00')
        debit_amount = Decimal('30.00')
        account = AccountFactory(balance=initial_balance)
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'DEBIT',
            'amount': str(debit_amount),
            'description': 'Withdrawal'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        # Refresh account from database
        account.refresh_from_db()
        assert account.balance == initial_balance - debit_amount

    def test_transaction_linked_to_account(self, api_client):
        """Test that created transaction is linked to correct account."""
        account = AccountFactory()
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '100.00',
            'description': 'Test'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        transaction = Transaction.objects.get(id=response.data['id'])
        assert transaction.account == account


@pytest.mark.django_db
class TestTransactionOverdraftPrevention:
    """Test cases for overdraft prevention (Phase 3.3)."""

    # 3.3.1 - DEBIT with insufficient funds returns 400 error
    def test_debit_insufficient_funds_rejected(self, api_client):
        """Test that DEBIT with insufficient funds is rejected."""
        account = AccountFactory(balance=Decimal('50.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'DEBIT',
            'amount': '100.00',  # More than balance
            'description': 'Overdraft attempt'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        
        # Balance should remain unchanged
        account.refresh_from_db()
        assert account.balance == Decimal('50.00')

    # 3.3.2 - DEBIT with exact balance succeeds (balance becomes 0)
    def test_debit_exact_balance_succeeds(self, api_client):
        """Test that DEBIT with exact balance amount succeeds."""
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'DEBIT',
            'amount': '100.00',  # Exactly the balance
            'description': 'Withdraw all'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        assert account.balance == Decimal('0.00')

    # 3.3.3 - Error message clearly indicates insufficient funds
    def test_insufficient_funds_error_message(self, api_client):
        """Test that error message clearly indicates insufficient funds."""
        account = AccountFactory(balance=Decimal('50.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'DEBIT',
            'amount': '100.00',
            'description': 'Overdraft attempt'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        
        # Error should mention insufficient funds
        error_message = str(response.data).lower()
        assert 'insufficient' in error_message or 'funds' in error_message or 'balance' in error_message


@pytest.mark.django_db
class TestTransactionAtomicity:
    """Test cases for transaction atomicity (Phase 3.4)."""

    # 3.4.1 - Transaction and balance update are atomic
    def test_transaction_and_balance_atomic(self, api_client):
        """Test that transaction creation and balance update are atomic."""
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '50.00',
            'description': 'Atomic test'
        }
        
        response = api_client.post(url, data, format='json')
        
        # Both should succeed together
        assert response.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        assert account.balance == Decimal('150.00')
        assert Transaction.objects.filter(id=response.data['id']).exists()

    # 3.4.2 - Failed transaction does not change balance
    def test_failed_transaction_no_balance_change(self, api_client):
        """Test that failed transaction doesn't change balance."""
        initial_balance = Decimal('50.00')
        account = AccountFactory(balance=initial_balance)
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        # Try to debit more than available
        data = {
            'transaction_type': 'DEBIT',
            'amount': '100.00',
            'description': 'Should fail'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        
        # Balance should be unchanged
        account.refresh_from_db()
        assert account.balance == initial_balance
        
        # No transaction should be created
        assert not Transaction.objects.filter(description='Should fail').exists()


@pytest.mark.django_db
class TestTransactionIdempotency:
    """Test cases for transaction idempotency (Phase 3.5)."""

    # 3.5.1 - Same idempotency_key returns existing transaction (no duplicate)
    def test_same_idempotency_key_no_duplicate(self, api_client):
        """Test that same idempotency key doesn't create duplicate."""
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        idempotency_key = 'unique-key-12345'
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '50.00',
            'description': 'First request',
            'external_idempotency_key': idempotency_key
        }
        
        # First request
        response1 = api_client.post(url, data, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        first_id = response1.data['id']
        
        # Second request with same key
        response2 = api_client.post(url, data, format='json')
        
        # Should return the same transaction
        assert response2.data['id'] == first_id
        
        # Only one transaction should exist
        assert Transaction.objects.filter(external_idempotency_key=idempotency_key).count() == 1

    # 3.5.2 - Same key returns 200 with original transaction data
    def test_same_idempotency_key_returns_200(self, api_client):
        """Test that duplicate request with same key returns 200."""
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        idempotency_key = 'test-key-123'
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '50.00',
            'description': 'Idempotent request',
            'external_idempotency_key': idempotency_key
        }
        
        # First request
        response1 = api_client.post(url, data, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        
        # Second request with same key
        response2 = api_client.post(url, data, format='json')
        
        # Should return 200 OK (not 201 Created)
        assert response2.status_code == status.HTTP_200_OK
        assert response2.data['id'] == response1.data['id']

    # 3.5.3 - Different key creates new transaction
    def test_different_idempotency_key_creates_new(self, api_client):
        """Test that different idempotency key creates new transaction."""
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data1 = {
            'transaction_type': 'CREDIT',
            'amount': '50.00',
            'description': 'First transaction',
            'external_idempotency_key': 'key-1'
        }
        
        data2 = {
            'transaction_type': 'CREDIT',
            'amount': '50.00',
            'description': 'Second transaction',
            'external_idempotency_key': 'key-2'
        }
        
        response1 = api_client.post(url, data1, format='json')
        response2 = api_client.post(url, data2, format='json')
        
        assert response1.status_code == status.HTTP_201_CREATED
        assert response2.status_code == status.HTTP_201_CREATED
        assert response1.data['id'] != response2.data['id']

    # 3.5.4 - Null key allows multiple transactions
    def test_null_idempotency_key_allows_multiple(self, api_client):
        """Test that null idempotency key allows multiple transactions."""
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '10.00',
            'description': 'No idempotency key'
            # No external_idempotency_key provided
        }
        
        response1 = api_client.post(url, data, format='json')
        response2 = api_client.post(url, data, format='json')
        response3 = api_client.post(url, data, format='json')
        
        assert response1.status_code == status.HTTP_201_CREATED
        assert response2.status_code == status.HTTP_201_CREATED
        assert response3.status_code == status.HTTP_201_CREATED
        
        # All should have different IDs
        ids = [response1.data['id'], response2.data['id'], response3.data['id']]
        assert len(set(ids)) == 3

    def test_idempotent_request_does_not_change_balance_twice(self, api_client):
        """Test that idempotent request doesn't affect balance twice."""
        initial_balance = Decimal('100.00')
        credit_amount = Decimal('50.00')
        account = AccountFactory(balance=initial_balance)
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        idempotency_key = 'balance-test-key'
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': str(credit_amount),
            'description': 'Idempotent credit',
            'external_idempotency_key': idempotency_key
        }
        
        # First request
        api_client.post(url, data, format='json')
        account.refresh_from_db()
        balance_after_first = account.balance
        
        # Second request with same key
        api_client.post(url, data, format='json')
        account.refresh_from_db()
        balance_after_second = account.balance
        
        # Balance should only be increased once
        assert balance_after_first == initial_balance + credit_amount
        assert balance_after_second == balance_after_first


@pytest.mark.django_db
class TestTransactionListAPI:
    """Test cases for listing transactions (Phase 3.6)."""

    # 3.6.1 - GET /api/accounts/{uuid}/transactions/ returns transactions
    def test_list_transactions(self, api_client):
        """Test listing transactions for an account."""
        account = AccountFactory()
        TransactionFactory.create_batch(3, account=account)
        
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 3

    def test_list_transactions_only_for_account(self, api_client):
        """Test that only transactions for the specified account are returned."""
        account1 = AccountFactory()
        account2 = AccountFactory()
        
        TransactionFactory.create_batch(3, account=account1)
        TransactionFactory.create_batch(2, account=account2)
        
        url = reverse('account-transactions-list', kwargs={'account_pk': account1.id})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 3
        
        for tx in response.data:
            assert str(tx['account']) == str(account1.id)

    # 3.6.2 - Transactions ordered by created_at descending
    def test_transactions_ordered_by_created_at_desc(self, api_client):
        """Test that transactions are ordered by created_at descending."""
        account = AccountFactory()
        
        # Create transactions in order
        tx1 = TransactionFactory(account=account, description='First')
        tx2 = TransactionFactory(account=account, description='Second')
        tx3 = TransactionFactory(account=account, description='Third')
        
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        
        # Most recent first (Third, Second, First)
        descriptions = [tx['description'] for tx in response.data]
        assert descriptions == ['Third', 'Second', 'First']

    def test_list_transactions_empty(self, api_client):
        """Test listing transactions for account with no transactions."""
        account = AccountFactory()
        
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 0

    def test_list_transactions_nonexistent_account(self, api_client):
        """Test listing transactions for non-existent account returns 404."""
        import uuid
        fake_account_id = uuid.uuid4()
        
        url = reverse('account-transactions-list', kwargs={'account_pk': fake_account_id})
        response = api_client.get(url)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
