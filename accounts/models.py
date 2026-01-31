"""
Models for the accounts app.

This module contains:
- Account: Customer account with balance
- Transaction: Immutable record of credits/debits
- Transfer: Links two transactions for a transfer
- Event: Audit log for event-driven hooks
"""

import uuid
from decimal import Decimal
from django.db import models
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError


class Account(models.Model):
    """
    Represents a customer account with a balance.
    
    Fields:
        id: UUID primary key
        owner_name: Name of the account owner
        currency: ISO 4217 currency code (e.g., USD, EUR, GBP)
        balance: Current account balance (defaults to 0)
        created_at: Timestamp when account was created
    """
    
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        help_text="Unique identifier for the account"
    )
    
    owner_name = models.CharField(
        max_length=255,
        help_text="Name of the account owner"
    )
    
    currency = models.CharField(
        max_length=3,
        help_text="ISO 4217 currency code (e.g., USD, EUR, GBP)"
    )
    
    balance = models.DecimalField(
        max_digits=19,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Current account balance"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Timestamp when the account was created"
    )
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Account'
        verbose_name_plural = 'Accounts'
    
    def __str__(self):
        return f"Account({self.id}) - {self.owner_name} [{self.currency}]"
    
    def clean(self):
        """Validate the account data."""
        super().clean()
        if self.balance is not None and self.balance < Decimal('0.00'):
            raise ValidationError({
                'balance': 'Account balance cannot be negative.'
            })
    
    def save(self, *args, **kwargs):
        """Override save to ensure validation."""
        # Ensure balance is not None
        if self.balance is None:
            self.balance = Decimal('0.00')
        super().save(*args, **kwargs)


class TransactionType(models.TextChoices):
    """Enum for transaction types."""
    CREDIT = 'CREDIT', 'Credit'
    DEBIT = 'DEBIT', 'Debit'


class Transaction(models.Model):
    """
    Represents an immutable transaction record (credit or debit).
    
    Fields:
        id: UUID primary key
        account: Foreign key to Account
        transaction_type: CREDIT or DEBIT
        amount: Transaction amount (must be > 0)
        description: Transaction description
        external_idempotency_key: Optional unique key for idempotency
        created_at: Timestamp when transaction was created
        related_transaction: Optional link to related transaction (for transfers)
    """
    
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        help_text="Unique identifier for the transaction"
    )
    
    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name='transactions',
        help_text="Account this transaction belongs to"
    )
    
    transaction_type = models.CharField(
        max_length=10,
        choices=TransactionType.choices,
        help_text="Type of transaction: CREDIT or DEBIT"
    )
    
    amount = models.DecimalField(
        max_digits=19,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        help_text="Transaction amount (must be greater than 0)"
    )
    
    description = models.CharField(
        max_length=500,
        blank=True,
        default='',
        help_text="Transaction description"
    )
    
    external_idempotency_key = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        unique=True,
        help_text="Optional unique key for idempotency checks"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Timestamp when the transaction was created"
    )
    
    related_transaction = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='linked_transactions',
        help_text="Related transaction (e.g., for transfers)"
    )
    
    # Track if this is a new instance for immutability check
    _is_new = True
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Transaction'
        verbose_name_plural = 'Transactions'
        indexes = [
            models.Index(fields=['account', '-created_at']),
            models.Index(fields=['external_idempotency_key']),
        ]
    
    def __str__(self):
        return f"Transaction({self.id}) - {self.transaction_type} {self.amount}"
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Django tracks whether this instance is being added vs loaded from DB.
        # Rely on that instead of querying the DB during model initialization.
        self._is_new = self._state.adding
    
    def clean(self):
        """Validate the transaction data."""
        super().clean()
        
        # Validate transaction_type
        if self.transaction_type and self.transaction_type not in TransactionType.values:
            raise ValidationError({
                'transaction_type': f"Invalid transaction type. Must be one of: {', '.join(TransactionType.values)}"
            })
        
        # Validate amount is positive
        if self.amount is not None and self.amount <= Decimal('0.00'):
            raise ValidationError({
                'amount': 'Transaction amount must be greater than 0.'
            })
    
    def save(self, *args, **kwargs):
        """Override save to enforce immutability."""
        # Check if this is an update (not a new record)
        if not self._is_new:
            raise ValidationError("Transactions are immutable and cannot be updated.")
        
        self.full_clean()
        super().save(*args, **kwargs)
        self._is_new = False


class Transfer(models.Model):
    """
    Represents a transfer between two accounts.
    
    A transfer creates two linked transactions:
    - DEBIT on the source account
    - CREDIT on the destination account
    
    Fields:
        id: UUID primary key
        from_account: Source account
        to_account: Destination account
        amount: Transfer amount
        description: Transfer description
        external_idempotency_key: Optional unique key for idempotency
        debit_transaction: The DEBIT transaction created
        credit_transaction: The CREDIT transaction created
        created_at: Timestamp when transfer was created
    """
    
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        help_text="Unique identifier for the transfer"
    )
    
    from_account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name='outgoing_transfers',
        help_text="Source account for the transfer"
    )
    
    to_account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name='incoming_transfers',
        help_text="Destination account for the transfer"
    )
    
    amount = models.DecimalField(
        max_digits=19,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        help_text="Transfer amount (must be greater than 0)"
    )
    
    description = models.CharField(
        max_length=500,
        blank=True,
        default='',
        help_text="Transfer description"
    )
    
    external_idempotency_key = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        unique=True,
        help_text="Optional unique key for idempotency checks"
    )
    
    debit_transaction = models.OneToOneField(
        Transaction,
        on_delete=models.PROTECT,
        related_name='transfer_as_debit',
        null=True,
        blank=True,
        help_text="The DEBIT transaction for this transfer"
    )
    
    credit_transaction = models.OneToOneField(
        Transaction,
        on_delete=models.PROTECT,
        related_name='transfer_as_credit',
        null=True,
        blank=True,
        help_text="The CREDIT transaction for this transfer"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Timestamp when the transfer was created"
    )
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Transfer'
        verbose_name_plural = 'Transfers'
        indexes = [
            models.Index(fields=['external_idempotency_key']),
            models.Index(fields=['-created_at']),
        ]
    
    def __str__(self):
        return f"Transfer({self.id}) - {self.amount} from {self.from_account_id} to {self.to_account_id}"
    
    def clean(self):
        """Validate the transfer data."""
        super().clean()
        
        # Cannot transfer to same account
        if self.from_account_id and self.to_account_id:
            if self.from_account_id == self.to_account_id:
                raise ValidationError({
                    'to_account': 'Cannot transfer to the same account.'
                })
        
        # Validate amount is positive
        if self.amount is not None and self.amount <= Decimal('0.00'):
            raise ValidationError({
                'amount': 'Transfer amount must be greater than 0.'
            })


class Event(models.Model):
    """
    Represents an event for event-driven hooks.
    
    Events are created when transactions occur, allowing for
    audit logging and external integrations.
    
    Fields:
        id: UUID primary key
        event_type: Type of event (e.g., 'transaction.created')
        payload: JSON payload containing event data
        created_at: Timestamp when event was created
    """
    
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        help_text="Unique identifier for the event"
    )
    
    event_type = models.CharField(
        max_length=100,
        help_text="Type of event (e.g., 'transaction.created')"
    )
    
    payload = models.JSONField(
        help_text="JSON payload containing event data"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Timestamp when the event was created"
    )
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Event'
        verbose_name_plural = 'Events'
        indexes = [
            models.Index(fields=['event_type']),
            models.Index(fields=['-created_at']),
        ]
    
    def __str__(self):
        return f"Event({self.id}) - {self.event_type}"
