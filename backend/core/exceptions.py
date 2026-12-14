"""Uniform exception handling for the whole API surface."""

from __future__ import annotations

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import IntegrityError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    Throttled,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("civicmind")


def _flatten(detail):
    """Turn DRF's nested error detail into a JSON-safe structure."""
    if isinstance(detail, dict):
        return {key: _flatten(value) for key, value in detail.items()}
    if isinstance(detail, (list, tuple)):
        return [_flatten(item) for item in detail]
    return str(detail)


def _first_message(detail) -> str:
    flat = _flatten(detail)
    if isinstance(flat, dict):
        for value in flat.values():
            message = _first_message(value)
            if message:
                return message
        return "Request could not be processed."
    if isinstance(flat, list):
        for value in flat:
            message = _first_message(value)
            if message:
                return message
        return "Request could not be processed."
    return str(flat)


def civic_exception_handler(exc, context):
    """Return the platform error envelope and log unexpected failures."""

    if isinstance(exc, IntegrityError):
        logger.exception("Database integrity error", exc_info=exc)
        return Response(
            {
                "success": False,
                "error": {
                    "code": "integrity_error",
                    "message": "The request conflicts with existing data.",
                },
            },
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, Http404):
        exc = NotFound("The requested resource was not found.")

    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API exception", exc_info=exc)
        return Response(
            {
                "success": False,
                "error": {
                    "code": "server_error",
                    "message": "An unexpected server error occurred.",
                },
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    detail = getattr(exc, "detail", None)
    code = "error"
    if isinstance(exc, ValidationError):
        code = "validation_error"
    elif isinstance(exc, (AuthenticationFailed, NotAuthenticated)):
        code = "authentication_error"
    elif isinstance(exc, (PermissionDenied, DjangoPermissionDenied)):
        code = "permission_denied"
    elif isinstance(exc, NotFound):
        code = "not_found"
    elif isinstance(exc, Throttled):
        code = "throttled"
        response.data = {
            "success": False,
            "error": {
                "code": code,
                "message": f"Too many requests. Retry in {exc.wait or 0:.0f} seconds.",
            },
        }
        return response
    elif isinstance(exc, APIException):
        code = getattr(exc, "default_code", "error")

    body = {
        "success": False,
        "error": {
            "code": code,
            "message": _first_message(detail) if detail is not None else "Request failed.",
        },
    }
    if isinstance(exc, ValidationError) and isinstance(detail, (dict, list)):
        body["error"]["details"] = _flatten(detail)
    response.data = body
    return response
