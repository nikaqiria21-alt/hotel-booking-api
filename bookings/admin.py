from django.contrib import admin

from .models import (
    Booking,
    ChatMessage,
    Hotel,
    HotelImage,
    Review,
    Room,
    RoomAvailability,
    RoomImage,
)


class HotelImageInline(admin.TabularInline):
    model = HotelImage
    extra = 1


class RoomImageInline(admin.TabularInline):
    model = RoomImage
    extra = 1


class RoomAvailabilityInline(admin.TabularInline):
    model = RoomAvailability
    extra = 1


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "city", "has_breakfast", "has_pool", "has_parking", "has_wifi")
    list_filter = ("city", "has_breakfast", "has_pool", "has_parking", "has_wifi")
    search_fields = ("name", "city", "address")
    inlines = [HotelImageInline]


@admin.register(HotelImage)
class HotelImageAdmin(admin.ModelAdmin):
    list_display = ("id", "hotel", "caption", "is_main", "created_at")
    list_filter = ("is_main", "hotel")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("id", "hotel", "number", "room_type", "price_per_night", "capacity", "is_active")
    list_filter = ("hotel", "room_type", "is_active")
    search_fields = ("number", "hotel__name", "hotel__city")
    inlines = [RoomAvailabilityInline, RoomImageInline]


@admin.register(RoomImage)
class RoomImageAdmin(admin.ModelAdmin):
    list_display = ("id", "room", "caption", "is_main", "created_at")
    list_filter = ("is_main",)


@admin.register(RoomAvailability)
class RoomAvailabilityAdmin(admin.ModelAdmin):
    list_display = ("id", "room", "available_from", "available_to", "created_at")
    list_filter = ("room__hotel", "available_from", "available_to")
    search_fields = ("room__number", "room__hotel__name", "room__hotel__city")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "room", "check_in", "check_out", "guests", "status", "created_at")
    list_filter = ("status", "check_in", "check_out")
    search_fields = ("user__username", "user__email", "room__number", "room__hotel__name")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "room", "rating", "created_at")
    list_filter = ("rating",)


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "sender", "is_read", "created_at")
    list_filter = ("is_read",)