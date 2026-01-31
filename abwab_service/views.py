"""
Views for the abwab_service project.
"""

from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.utils import extend_schema, OpenApiResponse


@extend_schema(
    summary="Health check endpoint",
    description="Returns the health status of the API service",
    responses={
        200: OpenApiResponse(
            description="Service is healthy",
            response={
                'type': 'object',
                'properties': {
                    'status': {'type': 'string', 'example': 'healthy'},
                    'service': {'type': 'string', 'example': 'abwab-api'},
                }
            }
        )
    },
    tags=['Health'],
)
@api_view(['GET'])
def health_check(request):
    """
    Health check endpoint.
    
    Returns a simple health status response to verify the service is running.
    """
    return Response(
        {
            'status': 'healthy',
            'service': 'abwab-api',
        },
        status=status.HTTP_200_OK
    )
