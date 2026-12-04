from django.contrib import admin

from .chat_events import broadcast_chat_message
from .models import Booking, ChatMessage, Hotel, Review, Room


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "city", "has_breakfast", "has_pool", "has_parking", "has_wifi")
    list_filter = ("city", "has_breakfast", "has_pool", "has_parking", "has_wifi")
    search_fields = ("name", "city", "address")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("id", "hotel", "number", "room_type", "price_per_night", "capacity", "is_active")
    list_filter = ("is_active", "room_type", "hotel")
    search_fields = ("number", "hotel__name", "hotel__city")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "room", "check_in", "check_out", "guests", "status", "created_at")
    list_filter = ("status", "check_in", "created_at")
    search_fields = ("user__username", "room__number", "room__hotel__name")
    raw_id_fields = ("user", "room")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "room", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("user__username", "room__number", "room__hotel__name", "comment")
    raw_id_fields = ("user", "room")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "sender", "body", "is_read", "created_at")
    list_filter = ("is_read", "created_at", "user")
    search_fields = ("body", "user__username", "sender__username")
    raw_id_fields = ("user", "sender")

    def save_model(self, request, obj, form, change):
        # თუ sender არ არის მითითებული, ავტომატურად იწერება მიმდინარე ადმინი
        if not obj.sender_id:
            obj.sender = request.user
        super().save_model(request, obj, form, change)

        # ბაზაში შენახვისთანავე ვაგზავნით real-time შეტყობინებას WebSocket ჯგუფში (chat_user_<user_id>),
        # რომ მომხმარებელმა GET /api/chat/-ის გარეშე მიიღოს შეტყობინება
        message = ChatMessage.objects.select_related("sender").get(pk=obj.pk)
        broadcast_chat_message(message)