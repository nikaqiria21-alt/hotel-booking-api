from django.urls import re_path  # regex მარშრუტებისთვის WebSocket URL-ებში
from . import consumers  # ჩვენი ChatConsumer

websocket_urlpatterns = [
    # მაგალითად: ws://127.0.0.1:8000/ws/chat/3/
    re_path(r"^ws/chat/(?P<user_id>\d+)/$", consumers.ChatConsumer.as_asgi()),
]