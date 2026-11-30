# bookings/admin.py
from django.contrib import admin
from .models import Booking, Hotel, Review, Room


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "has_breakfast", "has_pool", "has_parking", "has_wifi")
    list_filter = ("city", "has_breakfast", "has_pool", "has_parking", "has_wifi")
    search_fields = ("name", "city")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("number", "hotel", "room_type", "price_per_night", "capacity", "is_active")
    list_filter = ("room_type", "is_active", "hotel__city")
    search_fields = ("number", "hotel__name")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "room", "check_in", "check_out", "guests", "status", "total_price", "paid_at")
    list_filter = ("status", "check_in")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "room", "rating", "created_at")
    list_filter = ("rating",)