"""
Factory classes for generating test data.

Uses factory_boy to create model instances for testing.
"""

import factory
from decimal import Decimal
from accounts.models import Account, Transaction


class BaseFactory(factory.django.DjangoModelFactory):
    """
    Base factory class with common configuration.
    """
    
    class Meta:
        abstract = True


class AccountFactory(BaseFactory):
    """
    Factory for creating Account instances.
    
    Usage:
        AccountFactory()  # Create with defaults
        AccountFactory(owner_name="Custom Name")  # Override fields
        AccountFactory.build()  # Create without saving
        AccountFactory.create_batch(5)  # Create multiple
    """
    
    class Meta:
        model = Account
    
    owner_name = factory.Faker('name')
    currency = factory.Iterator(['USD', 'EUR', 'GBP'])
    balance = Decimal('0.00')


class TransactionFactory(BaseFactory):
    """
    Factory for creating Transaction instances.
    
    Usage:
        TransactionFactory(account=account)  # Create with defaults
        TransactionFactory(account=account, transaction_type='DEBIT')  # Override type
        TransactionFactory.build(account=account)  # Create without saving
    """
    
    class Meta:
        model = Transaction
    
    account = factory.SubFactory(AccountFactory)
    transaction_type = 'CREDIT'
    amount = Decimal('100.00')
    description = factory.Faker('sentence')
    external_idempotency_key = None
