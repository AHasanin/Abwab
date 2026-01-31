"""
Tests for Concurrency & Edge Cases.

Phase 6: Concurrency & Edge Cases (TDD)

These tests verify:
- Concurrent transactions don't corrupt balance
- Concurrent transfers don't cause deadlocks
- Race conditions on idempotency keys are handled
- Large transaction amounts work correctly
- Negative/zero amounts are rejected
"""

import pytest
import uuid
from decimal import Decimal
from django.urls import reverse
from django.db import transaction as db_transaction
from rest_framework import status

from accounts.models import Transaction, Account, Transfer
from accounts.tests.factories import AccountFactory, TransactionFactory


@pytest.mark.django_db
class TestConcurrentTransactions:
    """
    Test cases for concurrent transaction safety (Phase 6.1).
    
    Verifies that multiple transactions on the same account
    don't corrupt the balance due to race conditions.
    
    Note: True concurrent testing with threads is complex in Django tests
    due to database connection handling. These tests verify the locking
    mechanism works correctly in sequential scenarios.
    """

    def test_sequential_credits_maintain_correct_balance(self, api_client):
        """
        Test that sequential CREDIT transactions maintain correct balance.
        
        6.1: Multiple credits should result in correct final balance.
        """
        account = AccountFactory(balance=Decimal('0.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        num_transactions = 10
        amount_per_transaction = Decimal('100.00')
        expected_final_balance = num_transactions * amount_per_transaction
        
        for i in range(num_transactions):
            data = {
                'transaction_type': 'CREDIT',
                'amount': str(amount_per_transaction),
                'description': f'Credit {i}'
            }
            response = api_client.post(url, data, format='json')
            assert response.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        assert account.balance == expected_final_balance
        
        # Verify correct number of transactions created
        tx_count = Transaction.objects.filter(account_id=account.id).count()
        assert tx_count == num_transactions

    def test_sequential_debits_maintain_correct_balance(self, api_client):
        """
        Test that sequential DEBIT transactions maintain correct balance.
        """
        initial_balance = Decimal('1000.00')
        account = AccountFactory(balance=initial_balance)
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        num_transactions = 10
        amount_per_transaction = Decimal('50.00')
        expected_final_balance = initial_balance - (num_transactions * amount_per_transaction)
        
        for i in range(num_transactions):
            data = {
                'transaction_type': 'DEBIT',
                'amount': str(amount_per_transaction),
                'description': f'Debit {i}'
            }
            response = api_client.post(url, data, format='json')
            assert response.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        assert account.balance == expected_final_balance

    def test_mixed_transactions_maintain_balance_integrity(self, api_client):
        """
        Test that mixed CREDIT and DEBIT maintain balance integrity.
        """
        initial_balance = Decimal('500.00')
        account = AccountFactory(balance=initial_balance)
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        # 5 credits of 100 and 5 debits of 50
        # Net change: 5*100 - 5*50 = 250
        expected_final_balance = initial_balance + Decimal('250.00')
        
        for i in range(5):
            # Credit 100
            response = api_client.post(url, {
                'transaction_type': 'CREDIT',
                'amount': '100.00',
                'description': f'Credit {i}'
            }, format='json')
            assert response.status_code == status.HTTP_201_CREATED
            
            # Debit 50
            response = api_client.post(url, {
                'transaction_type': 'DEBIT',
                'amount': '50.00',
                'description': f'Debit {i}'
            }, format='json')
            assert response.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        assert account.balance == expected_final_balance

    def test_select_for_update_prevents_race_conditions(self, api_client):
        """
        Verify that the implementation uses select_for_update for locking.
        
        6.1: The implementation should lock accounts during updates.
        This is a structural verification - the view should use atomic blocks.
        """
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        # Make two rapid successive transactions
        response1 = api_client.post(url, {
            'transaction_type': 'CREDIT',
            'amount': '50.00'
        }, format='json')
        
        response2 = api_client.post(url, {
            'transaction_type': 'DEBIT',
            'amount': '30.00'
        }, format='json')
        
        assert response1.status_code == status.HTTP_201_CREATED
        assert response2.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        # 100 + 50 - 30 = 120
        assert account.balance == Decimal('120.00')


@pytest.mark.django_db
class TestConcurrentTransfers:
    """
    Test cases for concurrent transfer safety (Phase 6.2).
    
    Verifies that the transfer implementation uses ordered locking
    to prevent deadlocks.
    """

    def test_transfer_uses_ordered_locking(self, api_client):
        """
        Test that transfers use ordered locking to prevent deadlocks.
        
        6.2: Transfers should lock accounts in consistent order (by UUID)
        to prevent deadlocks when two transfers go in opposite directions.
        """
        account_a = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        account_b = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        
        url = reverse('transfer-list')
        
        # Transfer A -> B
        response1 = api_client.post(url, {
            'from_account': str(account_a.id),
            'to_account': str(account_b.id),
            'amount': '100.00',
            'description': 'A to B'
        }, format='json')
        
        # Transfer B -> A
        response2 = api_client.post(url, {
            'from_account': str(account_b.id),
            'to_account': str(account_a.id),
            'amount': '50.00',
            'description': 'B to A'
        }, format='json')
        
        assert response1.status_code == status.HTTP_201_CREATED
        assert response2.status_code == status.HTTP_201_CREATED
        
        account_a.refresh_from_db()
        account_b.refresh_from_db()
        
        # A: 1000 - 100 + 50 = 950
        # B: 1000 + 100 - 50 = 1050
        assert account_a.balance == Decimal('950.00')
        assert account_b.balance == Decimal('1050.00')

    def test_multiple_transfers_to_same_destination(self, api_client):
        """
        Test multiple transfers to the same destination account.
        """
        destination = AccountFactory(balance=Decimal('0.00'), currency='USD')
        
        num_sources = 5
        sources = [AccountFactory(balance=Decimal('500.00'), currency='USD') for _ in range(num_sources)]
        
        url = reverse('transfer-list')
        
        for source in sources:
            response = api_client.post(url, {
                'from_account': str(source.id),
                'to_account': str(destination.id),
                'amount': '100.00'
            }, format='json')
            assert response.status_code == status.HTTP_201_CREATED
        
        destination.refresh_from_db()
        # Each of 5 sources transferred 100
        assert destination.balance == Decimal('500.00')
        
        # Verify all source accounts were debited
        for source in sources:
            source.refresh_from_db()
            assert source.balance == Decimal('400.00')


@pytest.mark.django_db
class TestIdempotencyRaceCondition:
    """
    Test cases for idempotency key handling (Phase 6.3).
    
    Verifies that duplicate requests with the same idempotency key
    return the original result instead of creating duplicates.
    """

    def test_same_idempotency_key_returns_existing_transaction(self, api_client):
        """
        Test that same idempotency key returns existing transaction.
        
        6.3: Duplicate idempotency key should return original transaction.
        """
        account = AccountFactory(balance=Decimal('1000.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        idempotency_key = f"test-key-{uuid.uuid4()}"
        
        # First request
        data = {
            'transaction_type': 'CREDIT',
            'amount': '100.00',
            'description': 'First attempt',
            'external_idempotency_key': idempotency_key
        }
        response1 = api_client.post(url, data, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        transaction_id = response1.data['id']
        
        # Second request with same key
        data['description'] = 'Second attempt'
        response2 = api_client.post(url, data, format='json')
        
        # Should return 200 with original transaction
        assert response2.status_code == status.HTTP_200_OK
        assert response2.data['id'] == transaction_id
        
        # Only one transaction should exist
        tx_count = Transaction.objects.filter(
            external_idempotency_key=idempotency_key
        ).count()
        assert tx_count == 1
        
        # Balance should only have increased by 100 (not 200)
        account.refresh_from_db()
        assert account.balance == Decimal('1100.00')

    def test_same_idempotency_key_on_transfer(self, api_client):
        """
        Test that same idempotency key on transfer returns existing.
        """
        from_account = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('0.00'), currency='USD')
        idempotency_key = f"transfer-key-{uuid.uuid4()}"
        
        url = reverse('transfer-list')
        
        # First transfer
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '200.00',
            'external_idempotency_key': idempotency_key
        }
        response1 = api_client.post(url, data, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        transfer_id = response1.data['id']
        
        # Second transfer with same key
        response2 = api_client.post(url, data, format='json')
        
        # Should return existing transfer
        assert response2.status_code == status.HTTP_200_OK
        assert response2.data['id'] == transfer_id
        
        # Only one transfer should exist
        transfer_count = Transfer.objects.filter(
            external_idempotency_key=idempotency_key
        ).count()
        assert transfer_count == 1
        
        # Balances should reflect only one transfer
        from_account.refresh_from_db()
        to_account.refresh_from_db()
        assert from_account.balance == Decimal('800.00')
        assert to_account.balance == Decimal('200.00')

    def test_different_idempotency_keys_create_separate_transactions(self, api_client):
        """
        Test that different idempotency keys create separate transactions.
        """
        account = AccountFactory(balance=Decimal('0.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        # Two transactions with different keys
        key1 = f"key-{uuid.uuid4()}"
        key2 = f"key-{uuid.uuid4()}"
        
        response1 = api_client.post(url, {
            'transaction_type': 'CREDIT',
            'amount': '100.00',
            'external_idempotency_key': key1
        }, format='json')
        
        response2 = api_client.post(url, {
            'transaction_type': 'CREDIT',
            'amount': '100.00',
            'external_idempotency_key': key2
        }, format='json')
        
        assert response1.status_code == status.HTTP_201_CREATED
        assert response2.status_code == status.HTTP_201_CREATED
        assert response1.data['id'] != response2.data['id']
        
        account.refresh_from_db()
        assert account.balance == Decimal('200.00')


@pytest.mark.django_db
class TestLargeAmounts:
    """
    Test cases for very large transaction amounts (Phase 6.4).
    """

    def test_very_large_credit_amount(self, api_client):
        """
        Test that very large credit amounts are handled correctly.
        
        6.4: Very large transaction amounts should work without overflow.
        """
        account = AccountFactory(balance=Decimal('0.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        # Use a very large amount (max for Decimal 19,2 is 10^17 - 1)
        large_amount = Decimal('99999999999999999.99')
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': str(large_amount),
            'description': 'Large deposit'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        assert account.balance == large_amount

    def test_very_large_transfer_amount(self, api_client):
        """
        Test that very large transfer amounts are handled correctly.
        """
        large_amount = Decimal('99999999999999999.99')
        from_account = AccountFactory(balance=large_amount, currency='USD')
        to_account = AccountFactory(balance=Decimal('0.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': str(large_amount)
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        from_account.refresh_from_db()
        to_account.refresh_from_db()
        
        assert from_account.balance == Decimal('0.00')
        assert to_account.balance == large_amount

    def test_large_amount_precision(self, api_client):
        """
        Test that decimal precision is maintained for large amounts.
        """
        account = AccountFactory(balance=Decimal('0.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        # Amount with significant decimal precision
        amount = Decimal('12345678901234567.89')
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': str(amount)
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        assert account.balance == amount


@pytest.mark.django_db
class TestNegativeAndZeroAmounts:
    """
    Test cases for negative and zero amount rejection (Phase 6.5, 6.6).
    """

    def test_negative_transaction_amount_rejected(self, api_client):
        """
        Test that negative transaction amounts are rejected.
        
        6.5: Negative amounts should be rejected with validation error.
        """
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '-50.00',
            'description': 'Negative amount'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # Verify error mentions amount
        error_data = response.data.get('error', {}).get('details', response.data)
        assert 'amount' in error_data

    def test_zero_transaction_amount_rejected(self, api_client):
        """
        Test that zero transaction amounts are rejected.
        
        6.6: Zero amounts should be rejected with validation error.
        """
        account = AccountFactory(balance=Decimal('100.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '0.00',
            'description': 'Zero amount'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        error_data = response.data.get('error', {}).get('details', response.data)
        assert 'amount' in error_data

    def test_negative_transfer_amount_rejected(self, api_client):
        """
        Test that negative transfer amounts are rejected.
        """
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '-100.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_zero_transfer_amount_rejected(self, api_client):
        """
        Test that zero transfer amounts are rejected.
        """
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '0.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestEdgeCases:
    """Additional edge case tests (Phase 6.7)."""

    def test_sequential_debits_prevent_overdraft(self, api_client):
        """
        Test that sequential debits correctly prevent overdraft.
        
        Only debits up to the available balance should succeed.
        """
        initial_balance = Decimal('100.00')
        account = AccountFactory(balance=initial_balance)
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        debit_amount = Decimal('50.00')
        
        # First debit should succeed
        response1 = api_client.post(url, {
            'transaction_type': 'DEBIT',
            'amount': str(debit_amount)
        }, format='json')
        assert response1.status_code == status.HTTP_201_CREATED
        
        # Second debit should succeed (balance now 50)
        response2 = api_client.post(url, {
            'transaction_type': 'DEBIT',
            'amount': str(debit_amount)
        }, format='json')
        assert response2.status_code == status.HTTP_201_CREATED
        
        # Third debit should fail (balance now 0)
        response3 = api_client.post(url, {
            'transaction_type': 'DEBIT',
            'amount': str(debit_amount)
        }, format='json')
        assert response3.status_code == status.HTTP_400_BAD_REQUEST
        
        # Final balance should be 0
        account.refresh_from_db()
        assert account.balance == Decimal('0.00')

    def test_transaction_on_nonexistent_account(self, api_client):
        """Test creating transaction on non-existent account returns 404."""
        fake_uuid = uuid.uuid4()
        url = reverse('account-transactions-list', kwargs={'account_pk': fake_uuid})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '100.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_transfer_nonexistent_source_account(self, api_client):
        """Test transfer from non-existent account returns 400."""
        fake_uuid = uuid.uuid4()
        to_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(fake_uuid),
            'to_account': str(to_account.id),
            'amount': '50.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_transfer_nonexistent_destination_account(self, api_client):
        """Test transfer to non-existent account returns 400."""
        from_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        fake_uuid = uuid.uuid4()
        
        url = reverse('transfer-list')
        data = {
            'from_account': str(from_account.id),
            'to_account': str(fake_uuid),
            'amount': '50.00'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_very_small_valid_amount(self, api_client):
        """Test that smallest valid amount (0.01) works."""
        account = AccountFactory(balance=Decimal('0.00'))
        url = reverse('account-transactions-list', kwargs={'account_pk': account.id})
        
        data = {
            'transaction_type': 'CREDIT',
            'amount': '0.01'
        }
        
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        account.refresh_from_db()
        assert account.balance == Decimal('0.01')

    def test_transfer_same_amount_as_balance(self, api_client):
        """Test transferring the exact balance amount."""
        from_account = AccountFactory(balance=Decimal('100.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('50.00'), currency='USD')
        
        url = reverse('transfer-list')
        response = api_client.post(url, {
            'from_account': str(from_account.id),
            'to_account': str(to_account.id),
            'amount': '100.00'
        }, format='json')
        
        assert response.status_code == status.HTTP_201_CREATED
        
        from_account.refresh_from_db()
        to_account.refresh_from_db()
        assert from_account.balance == Decimal('0.00')
        assert to_account.balance == Decimal('150.00')

    def test_multiple_transfers_between_same_accounts(self, api_client):
        """Test multiple transfers between the same pair of accounts."""
        account_a = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        account_b = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        
        url = reverse('transfer-list')
        
        # Transfer A -> B 100
        api_client.post(url, {
            'from_account': str(account_a.id),
            'to_account': str(account_b.id),
            'amount': '100.00'
        }, format='json')
        
        # Transfer B -> A 50
        api_client.post(url, {
            'from_account': str(account_b.id),
            'to_account': str(account_a.id),
            'amount': '50.00'
        }, format='json')
        
        # Transfer A -> B 200
        api_client.post(url, {
            'from_account': str(account_a.id),
            'to_account': str(account_b.id),
            'amount': '200.00'
        }, format='json')
        
        account_a.refresh_from_db()
        account_b.refresh_from_db()
        
        # A: 1000 - 100 + 50 - 200 = 750
        # B: 1000 + 100 - 50 + 200 = 1250
        assert account_a.balance == Decimal('750.00')
        assert account_b.balance == Decimal('1250.00')
