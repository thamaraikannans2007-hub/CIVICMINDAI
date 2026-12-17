"""Integration tests for JWT-authenticated notification WebSockets."""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User
from config.asgi import application
from notifications.services import group_name


class NotificationWebSocketTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_citizen(
            email="websocket.citizen@example.com",
            password="Websocket-Pass-1",
            full_name="WebSocket Citizen",
        )

    def test_jwt_connection_receives_notifications(self):
        access = str(RefreshToken.for_user(self.user).access_token)

        async def exercise_socket():
            communicator = WebsocketCommunicator(
                application,
                f"/ws/notifications/?token={access}",
            )
            connected, _ = await communicator.connect()
            self.assertTrue(connected)
            established = await communicator.receive_json_from()
            self.assertEqual(established["type"], "connection.established")
            self.assertEqual(established["user_id"], self.user.pk)

            await get_channel_layer().group_send(
                group_name(self.user.pk),
                {"type": "notification.message", "payload": {"id": 5, "title": "Evidence received"}},
            )
            event = await communicator.receive_json_from()
            self.assertEqual(event["type"], "notification")
            self.assertEqual(event["payload"]["title"], "Evidence received")
            await communicator.disconnect()

        async_to_sync(exercise_socket)()

    def test_anonymous_connection_is_rejected(self):
        async def exercise_socket():
            communicator = WebsocketCommunicator(application, "/ws/notifications/")
            connected, close_code = await communicator.connect()
            self.assertFalse(connected)
            self.assertEqual(close_code, 4401)

        async_to_sync(exercise_socket)()
