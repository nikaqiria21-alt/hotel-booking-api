from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


def broadcast_chat_message(message) -> None:
    """
    აგზავნის ახალ ChatMessage-ს შესაბამისი მომხმარებლის WebSocket ჯგუფში
    (chat_user_<user_id>), რომ მომხმარებელმა GET /api/chat/-ის გარეშე მიიღოს.
    """
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return

    group_name = f"chat_user_{message.user_id}"
    payload = {
        "type": "chat.message",
        "message": {
            "id": message.id,
            "user": message.user_id,
            "sender": message.sender_id,
            "sender_username": message.sender.username if message.sender else None,
            "body": message.body,
            "is_read": message.is_read,
            "created_at": message.created_at.isoformat() if message.created_at else None,
        },
    }
    async_to_sync(channel_layer.group_send)(group_name, payload)