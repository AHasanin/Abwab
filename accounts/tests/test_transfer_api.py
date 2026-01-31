"""
Tests for the Transfer API.

Phase 4: Transfer Endpoint (TDD)
"""

import pytest
from decimal import Decimal
from django.urls import reverse
from rest_framework import status

from accounts.models import Transaction, Account
from accounts.tests.factories import AccountFactory, TransactionFactory


@pytest.mark.django_db
class TestTransferBasicFlow:
    """Test cases for basic transfer flow (Phase 4.1)."""
    
    # 4.1.1 - POST /api/transfers/ creates transfer
    def test_create_transfer(self, api_client):
        """Test creating a basic transfer between two accounts."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '100.00',
            'description': 'Test transfer'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        assert 'id' in response.data
        assert str(response.data['from_account']) == str(from_account.id)
        assert str(response.data['to_account']) == str(to_account.id)
        assert Decimal(response.data['amount']) == Decimal('100.00')

    # 4.1.2 - Transfer debits from_account
    def test_transfer_debits_source_account(self, api_client):
        """Test that transfer debits the source account."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '150.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        from_account.refresh_from_db()
        assert from_account.balance == Decimal('350.00')  # 500 - 150

    # 4.1.3 - Transfer credits to_account
    def test_transfer_credits_destination_account(self, api_client):
        """Test that transfer credits the destination account."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '200.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        to_account.refresh_from_db()
        assert to_account.balance == Decimal('300.00')  # 100 + 200

    # 4.1.4 - Transfer creates two linked transactions
    def test_transfer_creates_two_linked_transactions(self, api_client):
        """Test that transfer creates both debit and credit transactions."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '75.00',
            'description': 'Linked transfer test'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        # Check that two transactions were created
        debit_tx = Transaction.objects.filter(
            account=from_account, 
            transaction_type='DEBIT'
        ).first()
        credit_tx = Transaction.objects.filter(
            account=to_account, 
            transaction_type='CREDIT'
        ).first()
        
        assert debit_tx is not None
        assert credit_tx is not None
        assert debit_tx.amount == Decimal('75.00')
        assert credit_tx.amount == Decimal('75.00')
        
        # Check transactions are linked to each other
        assert debit_tx.related_transaction == credit_tx
        assert credit_tx.related_transaction == debit_tx


@pytest.mark.django_db
class TestTransferCrossCurrency:
    """Test cases for cross-currency transfers (Phase 4.2)."""

    # 4.2.1 - Transfer between different currencies succeeds
    def test_cross_currency_transfer_succeeds(self, api_client):
        """Test that transfer works between accounts with different currencies."""
        from_account = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('500.00'), currency='EUR')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '200.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED

    # 4.2.2 - Amount applied as-is to both accounts
    def test_cross_currency_amount_applied_as_is(self, api_client):
        """Test that amount is applied without conversion to both accounts."""
        from_account = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('500.00'), currency='GBP')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '300.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        from_account.refresh_from_db()
        to_account.refresh_from_db()
        
        # Amount applied as-is to both accounts (no currency conversion)
        assert from_account.balance == Decimal('700.00')  # 1000 - 300
        assert to_account.balance == Decimal('800.00')   # 500 + 300


@pytest.mark.django_db
class TestTransferOverdraftPrevention:
    """Test cases for transfer overdraft prevention (Phase 4.3)."""

    # 4.3.1 - Transfer with insufficient source funds returns 400
    def test_insufficient_funds_returns_400(self, api_client):
        """Test that transfer with insufficient funds returns 400 error."""
        from_account = AccountFactory(balance=Decimal('50.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '100.00'  # More than available balance
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    # 4.3.2 - Error message indicates source account insufficient funds
    def test_insufficient_funds_error_message(self, api_client):
        """Test that error message clearly indicates insufficient funds."""
        from_account = AccountFactory(balance=Decimal('25.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '50.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # Check error message mentions insufficient funds
        error_message = str(response.data).lower()
        assert 'insufficient' in error_message or 'funds' in error_message

    def test_transfer_with_exact_balance_succeeds(self, api_client):
        """Test that transfer with exact balance amount succeeds."""
        from_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('50.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '100.00'  # Exactly the available balance
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        from_account.refresh_from_db()
        assert from_account.balance == Decimal('0.00')

    def test_accounts_unchanged_on_failure(self, api_client):
        """Test that both accounts remain unchanged when transfer fails."""
        from_balance = Decimal('50.00')
        to_balance = Decimal('100.00')
        from_account = AccountFactory(balance=from_balance, currency='USD')
        to_account = AccountFactory(balance=to_balance, currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '100.00'  # More than available
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        
        # Both accounts should be unchanged
        from_account.refresh_from_db()
        to_account.refresh_from_db()
        assert from_account.balance == from_balance
        assert to_account.balance == to_balance


@pytest.mark.django_db
class TestTransferAtomicity:
    """Test cases for transfer atomicity (Phase 4.4)."""

    # 4.4.1 - Failed transfer leaves both accounts unchanged
    def test_failed_transfer_leaves_accounts_unchanged(self, api_client):
        """Test that a failed transfer doesn't modify any account balance."""
        from_balance = Decimal('100.00')
        to_balance = Decimal('200.00')
        from_account = AccountFactory(balance=from_balance, currency='USD')
        to_account = AccountFactory(balance=to_balance, currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '500.00'  # More than source has
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        
        # Refresh and verify unchanged
        from_account.refresh_from_db()
        to_account.refresh_from_db()
        assert from_account.balance == from_balance
        assert to_account.balance == to_balance
        
        # No transactions should be created
        assert Transaction.objects.filter(account=from_account).count() == 0
        assert Transaction.objects.filter(account=to_account).count() == 0


@pytest.mark.django_db
class TestTransferIdempotency:
    """Test cases for transfer idempotency (Phase 4.5)."""

    # 4.5.1 - Same idempotency_key returns existing transfer
    def test_same_idempotency_key_returns_existing(self, api_client):
        """Test that same idempotency key returns the existing transfer."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        idempotency_key = 'unique-transfer-key-123'
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '100.00',
            'external_idempotency_key': idempotency_key
        }
        
        # First request creates the transfer
        response1 = api_client.post(url, data, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        transfer_id = response1.data['id']
        
        # Second request with same key returns existing
        response2 = api_client.post(url, data, format='json')
        assert response2.status_code == status.HTTP_200_OK
        assert response2.data['id'] == transfer_id

    # 4.5.2 - No duplicate transactions created
    def test_idempotency_no_duplicate_transactions(self, api_client):
        """Test that duplicate request doesn't create new transactions."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        idempotency_key = 'no-duplicate-key-456'
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '100.00',
            'external_idempotency_key': idempotency_key
        }
        
        # First request
        response1 = api_client.post(url, data, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        
        initial_from_balance = Decimal('400.00')
        initial_to_balance = Decimal('200.00')
        
        from_account.refresh_from_db()
        to_account.refresh_from_db()
        assert from_account.balance == initial_from_balance
        assert to_account.balance == initial_to_balance
        
        # Second request with same key
        response2 = api_client.post(url, data, format='json')
        assert response2.status_code == status.HTTP_200_OK
        
        # Balances should be unchanged (no duplicate debit/credit)
        from_account.refresh_from_db()
        to_account.refresh_from_db()
        assert from_account.balance == initial_from_balance
        assert to_account.balance == initial_to_balance
        
        # Transaction count should not increase
        assert Transaction.objects.filter(account=from_account).count() == 1
        assert Transaction.objects.filter(account=to_account).count() == 1

    def test_different_idempotency_key_creates_new_transfer(self, api_client):
        """Test that different idempotency key creates a new transfer."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        
        # First transfer
        data1 = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '50.00',
            'external_idempotency_key': 'key-1'
        }
        response1 = api_client.post(url, data1, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        
        # Second transfer with different key
        data2 = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '50.00',
            'external_idempotency_key': 'key-2'
        }
        response2 = api_client.post(url, data2, format='json')
        assert response2.status_code == status.HTTP_201_CREATED
        
        # Different transfer IDs
        assert response1.data['id'] != response2.data['id']
        
        # Balance should reflect both transfers
        from_account.refresh_from_db()
        assert from_account.balance == Decimal('400.00')  # 500 - 50 - 50

    def test_null_idempotency_key_allows_multiple_transfers(self, api_client):
        """Test that null idempotency key allows multiple transfers."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '25.00'
        }
        
        # Multiple transfers without idempotency key
        response1 = api_client.post(url, data, format='json')
        response2 = api_client.post(url, data, format='json')
        
        assert response1.status_code == status.HTTP_201_CREATED
        assert response2.status_code == status.HTTP_201_CREATED
        assert response1.data['id'] != response2.data['id']
        
        from_account.refresh_from_db()
        assert from_account.balance == Decimal('450.00')  # 500 - 25 - 25


@pytest.mark.django_db
class TestTransferValidation:
    """Test cases for transfer validation (Phase 4.6)."""

    # 4.6.1 - Cannot transfer to same account
    def test_cannot_transfer_to_same_account(self, api_client):
        """Test that transfer to the same account is rejected."""
        account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(account.id),
            'to_account': str(account.id),
            'amount': '100.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        error_message = str(response.data).lower()
        assert 'same' in error_message or 'different' in error_message

    # 4.6.2 - Amount must be > 0
    def test_zero_amount_rejected(self, api_client):
        """Test that zero transfer amount is rejected."""
        from_account = AccountFactory(balance=Decimal('500.00'))
        to_account = AccountFactory(balance=Decimal('100.00'))
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '0.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_negative_amount_rejected(self, api_client):
        """Test that negative transfer amount is rejected."""
        from_account = AccountFactory(balance=Decimal('500.00'))
        to_account = AccountFactory(balance=Decimal('100.00'))
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '-50.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    # 4.6.3 - Both accounts must exist
    def test_nonexistent_from_account_returns_404(self, api_client):
        """Test that transfer with non-existent from_account returns 404."""
        import uuid
        to_account = AccountFactory(balance=Decimal('100.00'))
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(uuid.uuid4()),  # Non-existent
            'to_account': str(to_account.id),
            'amount': '50.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        # Could be 404 or 400 depending on implementation
        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_404_NOT_FOUND]

    def test_nonexistent_to_account_returns_404(self, api_client):
        """Test that transfer with non-existent to_account returns 404."""
        import uuid
        from_account = AccountFactory(balance=Decimal('500.00'))
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(uuid.uuid4()),  # Non-existent
            'amount': '50.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        # Could be 404 or 400 depending on implementation
        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_404_NOT_FOUND]

    def test_missing_from_account_returns_400(self, api_client):
        """Test that missing from_account field returns 400."""
        to_account = AccountFactory(balance=Decimal('100.00'))
        
        url = reverse('transfer-list')
        data = {
            'to_account': str(to_account.id),
            'amount': '50.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_missing_to_account_returns_400(self, api_client):
        """Test that missing to_account field returns 400."""
        from_account = AccountFactory(balance=Decimal('500.00'))
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'amount': '50.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_missing_amount_returns_400(self, api_client):
        """Test that missing amount field returns 400."""
        from_account = AccountFactory(balance=Decimal('500.00'))
        to_account = AccountFactory(balance=Decimal('100.00'))
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id)
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
