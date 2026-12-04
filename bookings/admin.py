from django.contrib import admin  # Django-ს სტანდარტული Admin პანელი
from .models import Booking, Hotel, Review, Room, ChatMessage  # bookings აპლიკაციის მოდელები


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    # სასტუმროების სიაში გამოსაჩენი ველები
    list_display = (
        "name",
        "city",
        "address",
        "has_breakfast",
        "has_pool",
        "has_parking",
        "has_wifi",
    )

    # ფილტრაცია მარჯვენა პანელზე
    list_filter = (
        "city",
        "has_breakfast",
        "has_pool",
        "has_parking",
        "has_wifi",
    )

    # ძებნა სახელით, ქალაქითა და მისამართით
    search_fields = ("name", "city", "address")

    # ადმინს კოორდინატების შეყვანა არ სჭირდება — google_maps_url ავტომატურად ჩანს
    exclude = ("latitude", "longitude")
    readonly_fields = ("google_maps_url",)


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    # ნომრების სიაში გამოსაჩენი ველები
    list_display = (
        "number",
        "hotel",
        "room_type",
        "price_per_night",
        "capacity",
        "is_active",
    )

    list_filter = ("room_type", "is_active", "hotel__city")
    search_fields = ("number", "hotel__name")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    # ჯავშნების სიაში გამოსაჩენი ველები
    list_display = (
        "id",
        "user",
        "room",
        "check_in",
        "check_out",
        "guests",
        "status",
        "total_price",
        "paid_at",
    )

    list_filter = ("status", "check_in")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    # შეფასებების სიაში გამოსაჩენი ველები
    list_display = ("id", "user", "room", "rating", "created_at")
    list_filter = ("rating",)

@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    # ადმინ პანელში ჩათის შეტყობინებების მონიტორინგი და ფილტრაცია
    list_display = ("id", "user", "sender", "body", "is_read", "created_at")
    list_filter = ("is_read", "created_at", "sender__is_staff")
    search_fields = ("user__username", "sender__username", "body")