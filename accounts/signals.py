"""
Signal handlers for the accounts app.

This module contains Django signals for event-driven hooks.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import Transaction, Event


@receiver(post_save, sender=Transaction)
def create_transaction_event(sender, instance, created, **kwargs):
    """
    Create an event when a transaction is created.
    
    This signal handler is triggered after a Transaction is saved.
    It creates an Event record with the transaction details in the payload.
    
    Args:
        sender: The model class (Transaction)
        instance: The actual Transaction instance
        created: Boolean indicating if this is a new record
        **kwargs: Additional keyword arguments
    """
    if created:
        # Build the event payload with transaction details
        payload = {
            'transaction_id': str(instance.id),
            'account_id': str(instance.account_id),
            'transaction_type': instance.transaction_type,
            'amount': str(instance.amount),
            'description': instance.description,
            'currency': instance.account.currency,
        }
        
        # Add idempotency key if present
        if instance.external_idempotency_key:
            payload['idempotency_key'] = instance.external_idempotency_key
        
        # Create the event
        Event.objects.create(
            event_type='transaction.created',
            payload=payload
        )
