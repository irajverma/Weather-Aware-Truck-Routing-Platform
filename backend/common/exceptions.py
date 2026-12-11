"""Structured API exceptions and DRF exception handler."""

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class ServiceUnavailableError(Exception):
    """Raised when an upstream routing, geocoding, or weather provider fails."""

    def __init__(
        self,
        provider: str,
        message: str,
        status_code: int = status.HTTP_502_BAD_GATEWAY,
        code: str = 'upstream_service_error',
    ):
        super().__init__(message)
        self.provider = provider
        self.message = message
        self.status_code = status_code
        self.code = code


class UpstreamNotFoundError(Exception):
    """Raised when an upstream provider finds no valid location or route."""

    def __init__(self, code: str, message: str, status_code: int = status.HTTP_404_NOT_FOUND):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def custom_exception_handler(exc, context):
    """Return consistent JSON error payloads across all endpoints."""
    if isinstance(exc, ServiceUnavailableError):
        request = context.get('request') if isinstance(context, dict) else None
        logger.warning(
            'Upstream service error | provider=%s | status=%s | method=%s | path=%s | message=%s',
            exc.provider,
            exc.status_code,
            getattr(request, 'method', None),
            getattr(request, 'path', None),
            exc.message,
        )
        return Response(
            {
                'error': {
                    'code': exc.code,
                    'provider': exc.provider,
                    'message': exc.message,
                }
            },
            status=exc.status_code,
        )

    if isinstance(exc, UpstreamNotFoundError):
        return Response(
            {
                'error': {
                    'code': exc.code,
                    'message': exc.message,
                }
            },
            status=exc.status_code,
        )

    response = exception_handler(exc, context)
    if response is not None:
        return Response(
            {
                'error': {
                    'code': 'validation_error' if response.status_code == 400 else 'api_error',
                    'message': 'Request could not be processed.',
                    'details': response.data,
                }
            },
            status=response.status_code,
        )

    return response
