"""
Views for the accounts app.

This module contains DRF viewsets for:
- AccountViewSet
- TransactionViewSet
- TransferViewSet
"""

from decimal import Decimal
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import viewsets, status, mixins
from rest_framework.response import Response
from django_filters import rest_framework as filters
from drf_spectacular.utils import (
    extend_schema,
    extend_schema_view,
    OpenApiParameter,
    OpenApiTypes,
)

from .models import Account, Transaction, Transfer
from .serializers import AccountSerializer, TransactionSerializer, TransferSerializer
from .exceptions import InsufficientFundsError


class AccountFilter(filters.FilterSet):
    """
    Filter for Account queryset.
    
    Supports filtering by:
    - owner_name: Partial match (case-insensitive contains)
    - currency: Exact match
    """
    owner_name = filters.CharFilter(lookup_expr='icontains')
    currency = filters.CharFilter(lookup_expr='exact')
    
    class Meta:
        model = Account
        fields = ['owner_name', 'currency']


class AccountViewSet(viewsets.ModelViewSet):
    """
    ViewSet for Account model.
    
    Provides:
    - list: GET /api/accounts/
    - create: POST /api/accounts/
    - retrieve: GET /api/accounts/{uuid}/
    - update: PUT /api/accounts/{uuid}/
    - partial_update: PATCH /api/accounts/{uuid}/
    - destroy: DELETE /api/accounts/{uuid}/
    
    Filtering:
    - ?owner_name=X - Filter by owner name (partial match)
    - ?currency=X - Filter by currency (exact match)
    """
    
    queryset = Account.objects.all()
    serializer_class = AccountSerializer
    filterset_class = AccountFilter


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                name='account_pk',
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            ),
        ]
    ),
    create=extend_schema(
        parameters=[
            OpenApiParameter(
                name='account_pk',
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            ),
        ]
    ),
    retrieve=extend_schema(
        parameters=[
            OpenApiParameter(
                name='account_pk',
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            ),
            OpenApiParameter(
                name='pk',
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                required=True,
            ),
        ]
    ),
)
class TransactionViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet
):
    """
    ViewSet for Transaction model.
    
    Provides:
    - list: GET /api/accounts/{account_pk}/transactions/
    - create: POST /api/accounts/{account_pk}/transactions/
    - retrieve: GET /api/accounts/{account_pk}/transactions/{id}/
    
    Features:
    - Atomic balance updates with select_for_update
    - Overdraft prevention for DEBIT transactions
    - Idempotency via external_idempotency_key
    """
    
    queryset = Transaction.objects.all()
    serializer_class = TransactionSerializer
    
    def get_account(self):
        """Get the parent account from URL."""
        if getattr(self, 'swagger_fake_view', False):
            return Account()
        account_pk = self.kwargs.get('account_pk')
        return get_object_or_404(Account, pk=account_pk)
    
    def get_queryset(self):
        """Return transactions for the specified account only."""
        if getattr(self, 'swagger_fake_view', False):
            return Transaction.objects.none()
        account = self.get_account()
        return Transaction.objects.filter(account=account).order_by('-created_at')
    
    def create(self, request, *args, **kwargs):
        """
        Create a new transaction with atomic balance update.
        
        Handles:
        - Idempotency: Returns existing transaction if same key is used
        - Overdraft prevention: Rejects DEBIT if insufficient balance
        - Atomicity: Transaction and balance update are atomic
        """
        # Get the account
        account = self.get_account()
        
        # Check for idempotency key
        idempotency_key = request.data.get('external_idempotency_key')
        if idempotency_key:
            existing_transaction = Transaction.objects.filter(
                external_idempotency_key=idempotency_key
            ).first()
            if existing_transaction:
                serializer = self.get_serializer(existing_transaction)
                return Response(serializer.data, status=status.HTTP_200_OK)
        
        # Validate input data
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        transaction_type = serializer.validated_data['transaction_type']
        amount = serializer.validated_data['amount']
        
        try:
            with transaction.atomic():
                # Lock the account for update to prevent race conditions
                locked_account = Account.objects.select_for_update().get(pk=account.pk)
                
                # Handle DEBIT - check for sufficient funds
                if transaction_type == 'DEBIT':
                    if locked_account.balance < amount:
                        raise InsufficientFundsError(
                            f"Insufficient funds. Available balance: {locked_account.balance}, "
                            f"requested: {amount}"
                        )
                    locked_account.balance -= amount
                else:  # CREDIT
                    locked_account.balance += amount
                
                # Save the account with updated balance
                locked_account.save()
                
                # Create the transaction
                new_transaction = Transaction.objects.create(
                    account=locked_account,
                    transaction_type=transaction_type,
                    amount=amount,
                    description=serializer.validated_data.get('description', ''),
                    external_idempotency_key=idempotency_key
                )
                
                result_serializer = self.get_serializer(new_transaction)
                return Response(result_serializer.data, status=status.HTTP_201_CREATED)
        
        except InsufficientFundsError as e:
            return Response(
                {'detail': str(e), 'amount': ['Insufficient funds for this transaction.']},
                status=status.HTTP_400_BAD_REQUEST
            )


class TransferViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet
):
    """
    ViewSet for Transfer model.
    
    Provides:
    - list: GET /api/transfers/
    - create: POST /api/transfers/
    - retrieve: GET /api/transfers/{id}/
    
    Features:
    - Atomic balance updates with select_for_update
    - Overdraft prevention for source account
    - Idempotency via external_idempotency_key
    - Creates linked debit and credit transactions
    """
    
    queryset = Transfer.objects.all()
    serializer_class = TransferSerializer
    
    def create(self, request, *args, **kwargs):
        """
        Create a new transfer with atomic balance updates.
        
        Handles:
        - Idempotency: Returns existing transfer if same key is used
        - Overdraft prevention: Rejects if source has insufficient balance
        - Atomicity: All operations are atomic, rollback on failure
        - Ordered locking: Lock accounts by UUID order to prevent deadlocks
        """
        # Check for idempotency key
        idempotency_key = request.data.get('external_idempotency_key')
        if idempotency_key:
            existing_transfer = Transfer.objects.filter(
                external_idempotency_key=idempotency_key
            ).first()
            if existing_transfer:
                serializer = self.get_serializer(existing_transfer)
                return Response(serializer.data, status=status.HTTP_200_OK)
        
        # Validate input data
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        from_account = serializer.validated_data['from_account']
        to_account = serializer.validated_data['to_account']
        amount = serializer.validated_data['amount']
        description = serializer.validated_data.get('description', '')
        
        try:
            with transaction.atomic():
                # Lock accounts in UUID order to prevent deadlocks
                if str(from_account.pk) < str(to_account.pk):
                    locked_from = Account.objects.select_for_update().get(pk=from_account.pk)
                    locked_to = Account.objects.select_for_update().get(pk=to_account.pk)
                else:
                    locked_to = Account.objects.select_for_update().get(pk=to_account.pk)
                    locked_from = Account.objects.select_for_update().get(pk=from_account.pk)
                
                # Check for sufficient funds in source account
                if locked_from.balance < amount:
                    raise InsufficientFundsError(
                        f"Insufficient funds. Available balance: {locked_from.balance}, "
                        f"requested: {amount}"
                    )
                
                # Update balances
                locked_from.balance -= amount
                locked_to.balance += amount
                locked_from.save()
                locked_to.save()
                
                # Create debit transaction (on source account)
                debit_tx = Transaction.objects.create(
                    account=locked_from,
                    transaction_type='DEBIT',
                    amount=amount,
                    description=description or f"Transfer to {locked_to.id}"
                )
                
                # Create credit transaction (on destination account)
                credit_tx = Transaction.objects.create(
                    account=locked_to,
                    transaction_type='CREDIT',
                    amount=amount,
                    description=description or f"Transfer from {locked_from.id}"
                )
                
                # Link transactions to each other
                debit_tx.related_transaction = credit_tx
                credit_tx.related_transaction = debit_tx
                # Use update() to bypass immutability check
                Transaction.objects.filter(pk=debit_tx.pk).update(related_transaction=credit_tx)
                Transaction.objects.filter(pk=credit_tx.pk).update(related_transaction=debit_tx)
                
                # Create the transfer record
                new_transfer = Transfer.objects.create(
                    from_account=locked_from,
                    to_account=locked_to,
                    amount=amount,
                    description=description,
                    external_idempotency_key=idempotency_key,
                    debit_transaction=debit_tx,
                    credit_transaction=credit_tx
                )
                
                result_serializer = self.get_serializer(new_transfer)
                return Response(result_serializer.data, status=status.HTTP_201_CREATED)
        
        except InsufficientFundsError as e:
            return Response(
                {'detail': str(e), 'error': 'Insufficient funds in source account.'},
                status=status.HTTP_400_BAD_REQUEST
            )
