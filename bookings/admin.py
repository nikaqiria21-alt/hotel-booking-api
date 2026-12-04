from django.contrib import admin

from .chat_events import broadcast_chat_message
from .models import Booking, ChatMessage, Hotel, Review, Room


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "sender", "body", "is_read", "created_at")
    list_filter = ("is_read", "created_at", "user")
    search_fields = ("body", "user__username", "sender__username")
    autocomplete_fields = ("user", "sender")

    def save_model(self, request, obj, form, change):
        # თუ sender არ არის მითითებული, მივუთითოთ მიმდინარე ადმინი
        if not obj.sender_id:
            obj.sender = request.user
        super().save_model(request, obj, form, change)

        # ბაზაში შენახვის შემდეგ ვაგზავნით real-time შეტყობინებას WebSocket ჯგუფში
        message = ChatMessage.objects.select_related("sender").get(pk=obj.pk)
        broadcast_chat_message(message)