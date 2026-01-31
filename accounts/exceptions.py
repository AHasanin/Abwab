"""
Custom exception handling for the accounts app.
"""

from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status


def custom_exception_handler(exc, context):
    """
    Custom exception handler that provides consistent error responses.
    """
    # Call REST framework's default exception handler first
    response = exception_handler(exc, context)

    if response is not None:
        # Customize the response format
        custom_response_data = {
            'error': {
                'code': response.status_code,
                'message': get_error_message(response.data),
                'details': response.data if isinstance(response.data, dict) else {'detail': response.data}
            }
        }
        response.data = custom_response_data

    return response


def get_error_message(data):
    """
    Extract a human-readable error message from the response data.
    """
    if isinstance(data, dict):
        if 'detail' in data:
            return str(data['detail'])
        # Get the first error message from validation errors
        for key, value in data.items():
            if isinstance(value, list) and value:
                return f"{key}: {value[0]}"
            elif isinstance(value, str):
                return f"{key}: {value}"
    elif isinstance(data, list) and data:
        return str(data[0])
    return "An error occurred"


class InsufficientFundsError(Exception):
    """
    Raised when an account has insufficient funds for a debit operation.
    """
    def __init__(self, message=None, account_id=None, requested_amount=None, available_balance=None):
        if message:
            self.message = message
        else:
            self.account_id = account_id
            self.requested_amount = requested_amount
            self.available_balance = available_balance
            self.message = (
                f"Insufficient funds in account {account_id}. "
                f"Requested: {requested_amount}, Available: {available_balance}"
            )
        super().__init__(self.message)


class DuplicateTransactionError(Exception):
    """
    Raised when a transaction with the same idempotency key already exists.
    """
    def __init__(self, idempotency_key, existing_transaction_id):
        self.idempotency_key = idempotency_key
        self.existing_transaction_id = existing_transaction_id
        self.message = f"Transaction with idempotency key '{idempotency_key}' already exists"
        super().__init__(self.message)
