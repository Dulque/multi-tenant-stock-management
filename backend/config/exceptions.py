from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler


def _extract_message(detail: Any) -> str:
    if isinstance(detail, list) and detail:
        return _extract_message(detail[0])
    if isinstance(detail, dict):
        if "detail" in detail:
            return _extract_message(detail["detail"])
        first_key = next(iter(detail))
        first_val = detail[first_key]
        if first_key == "non_field_errors":
            return _extract_message(first_val)
        return f"{first_key}: {_extract_message(first_val)}"
    return str(detail)


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Return a consistent JSON error envelope across all API endpoints."""
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        exc = ValidationError(detail=detail)

    response = exception_handler(exc, context)
    if response is None:
        return None

    code = "error"
    if isinstance(exc, Http404):
        code = "not_found"
    elif isinstance(exc, APIException):
        code = getattr(exc, "default_code", "api_error")
        if hasattr(exc, "get_codes"):
            codes = exc.get_codes()
            if isinstance(codes, str):
                code = codes
            elif isinstance(codes, dict) and "code" in codes:
                code = str(codes["code"])

    if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        code = "rate_limit_exceeded"
    elif response.status_code == status.HTTP_401_UNAUTHORIZED:
        code = "authentication_failed"
    elif response.status_code == status.HTTP_403_FORBIDDEN:
        code = "permission_denied"
    elif response.status_code == status.HTTP_404_NOT_FOUND:
        code = "not_found"
    elif response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED:
        code = "method_not_allowed"

    payload = {
        "error": {
            "code": code,
            "message": _extract_message(response.data),
            "details": response.data,
        }
    }
    response.data = payload
    return response
