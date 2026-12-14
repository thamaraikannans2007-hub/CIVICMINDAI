"""Attach request metadata used by the audit service."""

from __future__ import annotations

from core.utils import client_ip


class AuditContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.audit_ip = client_ip(request)
        return self.get_response(request)
