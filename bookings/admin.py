from django.contrib import admin

from .chat_events import broadcast_chat_message
from .models import Booking, ChatMessage, Hotel, Review, Room


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "city")
    search_fields = ("name", "city")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("id", "hotel", "number", "price", "is_available")
    list_filter = ("is_available", "hotel")
    search_fields = ("number", "hotel__name")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "room", "check_in", "check_out", "status")
    list_filter = ("status", "check_in")
    search_fields = ("user__username", "room__number", "room__hotel__name")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "hotel", "user", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("hotel__name", "user__username", "comment")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "sender", "body", "is_read", "created_at")
    list_filter = ("is_read", "created_at", "user")
    search_fields = ("body", "user__username", "sender__username")
    raw_id_fields = ("user", "sender")

    def save_model(self, request, obj, form, change):
        if not obj.sender_id:
            obj.sender = request.user
        super().save_model(request, obj, form, change)

        message = ChatMessage.objects.select_related("sender").get(pk=obj.pk)
        broadcast_chat_message(message)