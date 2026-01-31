"""
Serializers for the accounts app.

This module contains DRF serializers for:
- Account
- Transaction
- Transfer
"""

from decimal import Decimal
from rest_framework import serializers
from .models import Account, Transaction, Transfer


class AccountSerializer(serializers.ModelSerializer):
    """
    Serializer for Account model.
    
    Handles creation and representation of account data.
    Validates that balance cannot be negative.
    """
    
    class Meta:
        model = Account
        fields = ['id', 'owner_name', 'currency', 'balance', 'created_at']
        read_only_fields = ['id', 'created_at']
    
    def validate_balance(self, value):
        """Ensure balance is not negative."""
        if value is not None and value < Decimal('0.00'):
            raise serializers.ValidationError("Balance cannot be negative.")
        return value


class TransactionSerializer(serializers.ModelSerializer):
    """
    Serializer for Transaction model.
    
    Handles creation and representation of transaction data.
    Validates amount is positive and handles idempotency.
    """
    
    class Meta:
        model = Transaction
        fields = [
            'id', 
            'account', 
            'transaction_type', 
            'amount', 
            'description', 
            'external_idempotency_key',
            'created_at',
            'related_transaction'
        ]
        read_only_fields = ['id', 'created_at', 'account', 'related_transaction']
    
    def validate_amount(self, value):
        """Ensure amount is positive."""
        if value is not None and value <= Decimal('0.00'):
            raise serializers.ValidationError("Amount must be greater than 0.")
        return value
    
    def validate_transaction_type(self, value):
        """Validate transaction type is CREDIT or DEBIT."""
        if value not in ['CREDIT', 'DEBIT']:
            raise serializers.ValidationError("Transaction type must be CREDIT or DEBIT.")
        return value


class TransferSerializer(serializers.ModelSerializer):
    """
    Serializer for Transfer model.
    
    Handles creation and representation of transfer data.
    Validates amount is positive and accounts are different.
    """
    
    from_account = serializers.PrimaryKeyRelatedField(
        queryset=Account.objects.all()
    )
    to_account = serializers.PrimaryKeyRelatedField(
        queryset=Account.objects.all()
    )
    
    class Meta:
        model = Transfer
        fields = [
            'id',
            'from_account',
            'to_account',
            'amount',
            'description',
            'external_idempotency_key',
            'debit_transaction',
            'credit_transaction',
            'created_at'
        ]
        read_only_fields = ['id', 'created_at', 'debit_transaction', 'credit_transaction']
    
    def validate_amount(self, value):
        """Ensure amount is positive."""
        if value is not None and value <= Decimal('0.00'):
            raise serializers.ValidationError("Amount must be greater than 0.")
        return value
    
    def validate(self, attrs):
        """Validate that from_account and to_account are different."""
        from_account = attrs.get('from_account')
        to_account = attrs.get('to_account')
        
        if from_account and to_account and from_account.id == to_account.id:
            raise serializers.ValidationError({
                'to_account': 'Cannot transfer to the same account.'
            })
        
        return attrs
