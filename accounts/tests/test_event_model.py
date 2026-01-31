"""
Tests for the Event model (Phase 5.1).

TDD: Write failing tests first, then implement to pass.
"""

import pytest
from decimal import Decimal
from django.utils import timezone
from accounts.models import Event
from accounts.tests.factories import AccountFactory


@pytest.mark.django_db
class TestEventModel:
    """Test suite for Event model."""
    
    def test_event_has_uuid_primary_key(self):
        """Test that Event has UUID primary key."""
        import uuid
        
        event = Event.objects.create(
            event_type='transaction.created',
            payload={'test': 'data'}
        )
        
        assert event.id is not None
        assert isinstance(event.id, uuid.UUID)
    
    def test_event_has_required_fields(self):
        """Test that Event has all required fields: id, event_type, payload, created_at."""
        event = Event.objects.create(
            event_type='transaction.created',
            payload={'transaction_id': 'test-123', 'amount': '100.00'}
        )
        
        # Check all required fields exist
        assert hasattr(event, 'id')
        assert hasattr(event, 'event_type')
        assert hasattr(event, 'payload')
        assert hasattr(event, 'created_at')
        
        # Check values
        assert event.event_type == 'transaction.created'
        assert event.payload == {'transaction_id': 'test-123', 'amount': '100.00'}
        assert event.created_at is not None
    
    def test_event_payload_is_json_field(self):
        """Test that Event payload is a JSON field that can store complex data."""
        complex_payload = {
            'transaction_id': 'test-uuid-123',
            'account_id': 'account-uuid-456',
            'amount': '500.00',
            'transaction_type': 'CREDIT',
            'description': 'Test transaction',
            'nested': {
                'key1': 'value1',
                'list': [1, 2, 3]
            }
        }
        
        event = Event.objects.create(
            event_type='transaction.created',
            payload=complex_payload
        )
        
        # Reload from database
        event.refresh_from_db()
        
        # Check the payload is correctly stored and retrieved
        assert event.payload == complex_payload
        assert event.payload['nested']['key1'] == 'value1'
        assert event.payload['nested']['list'] == [1, 2, 3]
    
    def test_event_created_at_is_auto_set(self):
        """Test that created_at is automatically set."""
        before_creation = timezone.now()
        
        event = Event.objects.create(
            event_type='transaction.created',
            payload={'test': 'data'}
        )
        
        after_creation = timezone.now()
        
        assert event.created_at >= before_creation
        assert event.created_at <= after_creation
    
    def test_event_type_max_length(self):
        """Test that event_type can hold various event type names."""
        event_types = [
            'transaction.created',
            'transfer.completed',
            'account.balance_changed',
        ]
        
        for event_type in event_types:
            event = Event.objects.create(
                event_type=event_type,
                payload={'test': 'data'}
            )
            assert event.event_type == event_type
    
    def test_event_str_representation(self):
        """Test the string representation of Event."""
        event = Event.objects.create(
            event_type='transaction.created',
            payload={'test': 'data'}
        )
        
        str_repr = str(event)
        assert 'transaction.created' in str_repr
    
    def test_event_ordering_by_created_at_descending(self):
        """Test that events are ordered by created_at descending."""
        event1 = Event.objects.create(
            event_type='first.event',
            payload={'order': 1}
        )
        event2 = Event.objects.create(
            event_type='second.event',
            payload={'order': 2}
        )
        event3 = Event.objects.create(
            event_type='third.event',
            payload={'order': 3}
        )
        
        events = list(Event.objects.all())
        
        # Most recent first
        assert events[0].id == event3.id
        assert events[1].id == event2.id
        assert events[2].id == event1.id
