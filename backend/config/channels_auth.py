"""JWT authentication for Django Channels WebSocket connections.

Browsers cannot set an Authorization header on a WebSocket handshake, so the
access token is passed as a query parameter (``?token=<access>``) and validated
with the same SimpleJWT signing key used by the REST API.
"""

from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from channels.sessions import CookieMiddleware, SessionMiddleware
from django.contrib.auth.models import AnonymousUser
from django.db import close_old_connections


@database_sync_to_async
def _user_from_token(raw_token: str):
    from django.contrib.auth import get_user_model
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import AccessToken

    try:
        token = AccessToken(raw_token)
        user_id = token.get("user_id")
    except TokenError:
        return AnonymousUser()

    User = get_user_model()
    try:
        user = User.objects.select_related("department").get(pk=user_id, is_active=True)
    except User.DoesNotExist:
        return AnonymousUser()
    return user


class JWTAuthMiddleware(BaseMiddleware):
    """Resolve the WebSocket user from ``?token=`` or the session cookie."""

    async def __call__(self, scope, receive, send):
        close_old_connections()
        query = parse_qs(scope.get("query_string", b"").decode())
        token = (query.get("token") or [None])[0]
        if token:
            scope["user"] = await _user_from_token(token)
        else:
            scope.setdefault("user", AnonymousUser())
        return await super().__call__(scope, receive, send)


def JWTAuthMiddlewareStack(inner):
    return CookieMiddleware(SessionMiddleware(JWTAuthMiddleware(inner)))
