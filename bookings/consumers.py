import json
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth import get_user_model

from .chat_events import broadcast_chat_message
from .models import ChatMessage

User = get_user_model()


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        try:
            self.target_user_id = int(self.scope["url_route"]["kwargs"]["user_id"])
        except (KeyError, ValueError, TypeError):
            await self.close(code=4004)
            return

        # ჩვეულებრივ მომხმარებელს შეუძლია მხოლოდ საკუთარ ჩათში შესვლა, staff/admin-ს — ნებისმიერში
        if not user.is_staff and user.id != self.target_user_id:
            await self.close(code=4003)
            return

        target_exists = await self._user_exists(self.target_user_id)
        if not target_exists:
            await self.close(code=4004)
            return

        self.room_group_name = f"chat_user_{self.target_user_id}"

        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "room_group_name"):
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return

        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            await self.send(text_data=json.dumps({"error": "Invalid JSON"}))
            return

        body = (data.get("body") or "").strip()
        if not body:
            await self.send(text_data=json.dumps({"error": "Message body cannot be empty"}))
            return

        sender = self.scope["user"]
        await self._create_and_broadcast(
            target_user_id=self.target_user_id,
            sender_id=sender.id,
            body=body,
        )

    async def chat_message(self, event):
        # აგზავნის მესიჯს დაკავშირებულ WebSocket კლიენტთან (ბრაუზერში / WS კლიენტში)
        await self.send(text_data=json.dumps(event["message"]))

    @database_sync_to_async
    def _user_exists(self, user_id: int) -> bool:
        return User.objects.filter(id=user_id).exists()

    @database_sync_to_async
    def _create_and_broadcast(self, target_user_id: int, sender_id: int, body: str) -> None:
        message = ChatMessage.objects.create(
            user_id=target_user_id,
            sender_id=sender_id,
            body=body,
        )
        # select_related-ით წამოღება, რომ sender.username ბაზის დამატებითი query-ს გარეშე წაიკითხოს
        message = ChatMessage.objects.select_related("sender").get(id=message.id)
        broadcast_chat_message(message)