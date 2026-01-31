"""
URL configuration for the accounts app.
"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from .views import AccountViewSet, TransactionViewSet, TransferViewSet


# Configure main router with account and transfer endpoints
router = DefaultRouter()
router.register(r'accounts', AccountViewSet, basename='account')
router.register(r'transfers', TransferViewSet, basename='transfer')

# Configure nested router for transactions under accounts
accounts_router = routers.NestedDefaultRouter(router, r'accounts', lookup='account')
accounts_router.register(r'transactions', TransactionViewSet, basename='account-transactions')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(accounts_router.urls)),
]
