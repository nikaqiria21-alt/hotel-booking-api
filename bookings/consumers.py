import json  # JSON შეტყობინებების პარსინგისა და სერიალიზაციისთვის
from channels.db import database_sync_to_async  # sync ORM ოპერაციების async კონტექსტში გასაშვებად
from channels.generic.websocket import AsyncWebsocketConsumer  # ასინქრონული WebSocket consumer-ის ბაზური კლასი
from django.contrib.auth import get_user_model  # აქტიური User მოდელის მისაღებად
from django.utils import timezone  # ISO ფორმატის timestamp-ისთვის

from .models import ChatMessage  # ჩათის შეტყობინებების მოდელი

User = get_user_model()


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")

        # 1. არაავტორიზებული მომხმარებლის კავშირს ვხურავთ
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        # 2. URL-დან ვიღებთ დიალოგის მფლობელი მომხმარებლის ID-ს (/ws/chat/<user_id>/)
        try:
            self.target_user_id = int(self.scope["url_route"]["kwargs"]["user_id"])
        except (KeyError, ValueError):
            await self.close(code=4002)
            return

        # 3. ჩვეულებრივ იუზერს შეუძლია მხოლოდ საკუთარ ოთახში შესვლა; ადმინს — ნებისმიერში
        if not user.is_staff and user.id != self.target_user_id:
            await self.close(code=4003)
            return

        # 4. ვამოწმებთ, რომ target_user ნამდვილად არსებობს ბაზაში
        target_exists = await self._user_exists(self.target_user_id)
        if not target_exists:
            await self.close(code=4004)
            return

        self.room_group_name = f"chat_user_{self.target_user_id}"

        # ვამატებთ მიმდინარე WebSocket არხს ჯგუფში
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        # კავშირის გაწყვეტისას ვშლით არხს ჯგუფიდან
        if hasattr(self, "room_group_name"):
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return

        user = self.scope["user"]

        # ვცდილობთ JSON-ის წაკითხვას; თუ plain text გამოიგზავნა, {"body": text_data}-ად აღვიქვამთ
        try:
            payload = json.loads(text_data)
            raw_body = payload.get("body", "") if isinstance(payload, dict) else ""
        except json.JSONDecodeError:
            raw_body = text_data

        body = str(raw_body).strip()
        if not body:
            await self.send(
                text_data=json.dumps({"error": "Message body cannot be empty."})
            )
            return

        # ვინახავთ შეტყობინებას PostgreSQL/SQLite ბაზაში
        message = await self._create_message(
            target_user_id=self.target_user_id,
            sender_id=user.id,
            body=body,
        )

        # ვუგზავნით შეტყობინებას მთელ ჯგუფს (მომხმარებელსა და დაკავშირებულ ადმინ(ებ)ს)
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "chat.message",
                "message": {
                    "id": message.id,
                    "user": self.target_user_id,
                    "sender": user.id,
                    "sender_username": user.username,
                    "sender_is_staff": user.is_staff,
                    "body": message.body,
                    "is_read": message.is_read,
                    "created_at": message.created_at.isoformat()
                    if message.created_at
                    else timezone.now().isoformat(),
                },
            },
        )

    async def chat_message(self, event):
        # group_send-ის `"type": "chat.message"` ავტომატურად იძახებს `chat_message` მეთოდს
        await self.send(text_data=json.dumps(event["message"]))

    @database_sync_to_async
    def _user_exists(self, user_id: int) -> bool:
        return User.objects.filter(pk=user_id).exists()

    @database_sync_to_async
    def _create_message(self, target_user_id: int, sender_id: int, body: str) -> ChatMessage:
        return ChatMessage.objects.create(
            user_id=target_user_id,
            sender_id=sender_id,
            body=body,
        )