"""Shared response envelope, pagination and exception handling.

Every endpoint answers with the same shape so the frontend never has to guess::

    { "success": true,  "data": <payload>, "meta": {...} }
    { "success": false, "error": { "code", "message", "details" } }
"""

from __future__ import annotations

import logging

from rest_framework import status
from rest_framework.response import Response

from core.pagination import StandardPagination  # noqa: F401 - re-exported for convenience

logger = logging.getLogger("civicmind")


def ok(data=None, *, meta=None, status_code=status.HTTP_200_OK, headers=None):
    payload = {"success": True, "data": data}
    if meta is not None:
        payload["meta"] = meta
    return Response(payload, status=status_code, headers=headers)


def created(data=None, *, meta=None):
    return ok(data, meta=meta, status_code=status.HTTP_201_CREATED)


def no_content(message="Deleted"):
    return ok({"detail": message})


def error(message, *, code="error", details=None, status_code=status.HTTP_400_BAD_REQUEST):
    body = {"success": False, "error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return Response(body, status=status_code)
