from django.contrib import admin

from .models import (
    Booking,
    ChatMessage,
    Hotel,
    HotelImage,
    Review,
    Room,
    RoomImage,
)


class HotelImageInline(admin.TabularInline):
    # პირდაპირ სასტუმროს რედაქტირების/დამატების გვერდზე ჩნდება ფოტოების ასატვირთი ბლოკი
    model = HotelImage
    extra = 1
    fields = ["image", "caption", "is_main"]


class RoomImageInline(admin.TabularInline):
    # პირდაპირ ოთახის რედაქტირების/დამატების გვერდზე ჩნდება ფოტოების ასატვირთი ბლოკი
    model = RoomImage
    extra = 1
    fields = ["image", "caption", "is_main"]


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "address", "has_breakfast", "has_pool", "has_parking", "has_wifi"]
    list_filter = ["city", "has_breakfast", "has_pool", "has_parking", "has_wifi"]
    search_fields = ["name", "city", "address"]
    inlines = [HotelImageInline]


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ["number", "hotel", "room_type", "price_per_night", "capacity", "is_active"]
    list_filter = ["room_type", "is_active", "hotel__city"]
    search_fields = ["number", "hotel__name", "hotel__city"]
    inlines = [RoomImageInline]


@admin.register(HotelImage)
class HotelImageAdmin(admin.ModelAdmin):
    list_display = ["id", "hotel", "caption", "is_main", "created_at"]
    list_filter = ["is_main", "hotel"]


@admin.register(RoomImage)
class RoomImageAdmin(admin.ModelAdmin):
    list_display = ["id", "room", "caption", "is_main", "created_at"]
    list_filter = ["is_main", "room__hotel"]


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "room", "check_in", "check_out", "guests", "status", "created_at"]
    list_filter = ["status", "check_in"]
    search_fields = ["user__username", "room__number", "room__hotel__name"]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "room", "rating", "created_at"]
    list_filter = ["rating"]


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "sender", "is_read", "created_at"]
    list_filter = ["is_read"]