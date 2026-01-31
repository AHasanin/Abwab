"""
Tests for the Event signal handlers (Phase 5.2).

TDD: Write failing tests first, then implement to pass.
"""

import pytest
from decimal import Decimal
from accounts.models import Account, Transaction, Transfer, Event
from accounts.tests.factories import AccountFactory, TransactionFactory


@pytest.mark.django_db
class TestTransactionEventSignal:
    """Test suite for Transaction event signal handler."""
    
    def test_transaction_creation_emits_event(self):
        """Test that creating a transaction emits a 'transaction.created' event."""
        account = AccountFactory(balance=Decimal('1000.00'))
        
        # Get initial event count
        initial_event_count = Event.objects.count()
        
        # Create a transaction (this should trigger an event)
        transaction = Transaction.objects.create(
            account=account,
            transaction_type='CREDIT',
            amount=Decimal('100.00'),
            description='Test credit'
        )
        
        # Check that an event was created
        assert Event.objects.count() == initial_event_count + 1
        
        # Verify the event type
        event = Event.objects.order_by('-created_at').first()
        assert event.event_type == 'transaction.created'
    
    def test_event_contains_transaction_data_in_payload(self):
        """Test that the event payload contains transaction data."""
        account = AccountFactory(balance=Decimal('1000.00'))
        
        transaction = Transaction.objects.create(
            account=account,
            transaction_type='DEBIT',
            amount=Decimal('250.00'),
            description='Test debit'
        )
        
        # Get the event
        event = Event.objects.order_by('-created_at').first()
        
        # Verify payload contains transaction data
        assert event.payload is not None
        assert event.payload['transaction_id'] == str(transaction.id)
        assert event.payload['account_id'] == str(account.id)
        assert event.payload['transaction_type'] == 'DEBIT'
        assert event.payload['amount'] == '250.00'
        assert event.payload['description'] == 'Test debit'
    
    def test_event_payload_includes_account_currency(self):
        """Test that the event payload includes account currency."""
        account = AccountFactory(balance=Decimal('1000.00'), currency='EUR')
        
        transaction = Transaction.objects.create(
            account=account,
            transaction_type='CREDIT',
            amount=Decimal('50.00'),
            description='Euro credit'
        )
        
        event = Event.objects.order_by('-created_at').first()
        
        assert event.payload['currency'] == 'EUR'
    
    def test_credit_transaction_event_shows_correct_type(self):
        """Test that CREDIT transaction events have correct type in payload."""
        account = AccountFactory(balance=Decimal('100.00'))
        
        Transaction.objects.create(
            account=account,
            transaction_type='CREDIT',
            amount=Decimal('50.00'),
            description='Credit test'
        )
        
        event = Event.objects.order_by('-created_at').first()
        assert event.payload['transaction_type'] == 'CREDIT'
    
    def test_debit_transaction_event_shows_correct_type(self):
        """Test that DEBIT transaction events have correct type in payload."""
        account = AccountFactory(balance=Decimal('1000.00'))
        
        Transaction.objects.create(
            account=account,
            transaction_type='DEBIT',
            amount=Decimal('50.00'),
            description='Debit test'
        )
        
        event = Event.objects.order_by('-created_at').first()
        assert event.payload['transaction_type'] == 'DEBIT'


@pytest.mark.django_db
class TestTransferEventSignal:
    """Test suite for Transfer event signal handler (creates events for both transactions)."""
    
    def test_transfer_creates_events_for_both_transactions(self):
        """Test that a transfer creates events for both debit and credit transactions."""
        from_account = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('500.00'), currency='USD')
        
        # Get initial event count
        initial_event_count = Event.objects.count()
        
        # Create a transfer (this creates two transactions)
        from django.db import transaction as db_transaction
        
        with db_transaction.atomic():
            # Lock accounts in consistent order
            accounts = list(Account.objects.filter(
                id__in=[from_account.id, to_account.id]
            ).order_by('id').select_for_update())
            
            # Create debit transaction
            debit_txn = Transaction.objects.create(
                account=from_account,
                transaction_type='DEBIT',
                amount=Decimal('200.00'),
                description='Transfer out'
            )
            
            # Create credit transaction
            credit_txn = Transaction.objects.create(
                account=to_account,
                transaction_type='CREDIT',
                amount=Decimal('200.00'),
                description='Transfer in'
            )
            
            # Link transactions
            debit_txn.related_transaction = credit_txn
            credit_txn.related_transaction = debit_txn
        
        # Check that two events were created
        assert Event.objects.count() == initial_event_count + 2
        
        # Verify both events are 'transaction.created'
        events = Event.objects.order_by('-created_at')[:2]
        event_types = [e.event_type for e in events]
        assert event_types.count('transaction.created') == 2
    
    def test_transfer_events_contain_correct_transaction_data(self):
        """Test that transfer events contain correct data for each transaction."""
        from_account = AccountFactory(balance=Decimal('1000.00'), currency='USD')
        to_account = AccountFactory(balance=Decimal('500.00'), currency='EUR')
        
        # Create transactions like a transfer would
        debit_txn = Transaction.objects.create(
            account=from_account,
            transaction_type='DEBIT',
            amount=Decimal('300.00'),
            description='Transfer to EUR account'
        )
        
        credit_txn = Transaction.objects.create(
            account=to_account,
            transaction_type='CREDIT',
            amount=Decimal('300.00'),
            description='Transfer from USD account'
        )
        
        # Get the events (most recent first)
        events = list(Event.objects.order_by('-created_at')[:2])
        
        # Verify we have events for both transactions
        transaction_ids = [e.payload['transaction_id'] for e in events]
        assert str(debit_txn.id) in transaction_ids
        assert str(credit_txn.id) in transaction_ids
        
        # Find debit event and verify
        debit_event = next(e for e in events if e.payload['transaction_id'] == str(debit_txn.id))
        assert debit_event.payload['transaction_type'] == 'DEBIT'
        assert debit_event.payload['account_id'] == str(from_account.id)
        assert debit_event.payload['currency'] == 'USD'
        
        # Find credit event and verify
        credit_event = next(e for e in events if e.payload['transaction_id'] == str(credit_txn.id))
        assert credit_event.payload['transaction_type'] == 'CREDIT'
        assert credit_event.payload['account_id'] == str(to_account.id)
        assert credit_event.payload['currency'] == 'EUR'
