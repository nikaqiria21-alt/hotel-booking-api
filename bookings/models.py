from decimal import Decimal
from urllib.parse import quote_plus

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.utils import timezone


class Hotel(models.Model):
    name = models.CharField(max_length=120)
    city = models.CharField(max_length=100)
    address = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)

    has_breakfast = models.BooleanField(default=False)
    has_pool = models.BooleanField(default=False)
    has_parking = models.BooleanField(default=False)
    has_wifi = models.BooleanField(default=True)

    class Meta:
        ordering = ["city", "name"]

    @property
    def google_maps_url(self) -> str | None:
        parts = [p.strip() for p in (self.name, self.address, self.city) if p and p.strip()]
        if not parts:
            return None
        query = ", ".join(parts)
        return f"https://www.google.com/maps/search/?api=1&query={quote_plus(query)}"

    def __str__(self) -> str:
        return f"{self.name} ({self.city})"


class HotelImage(models.Model):
    hotel = models.ForeignKey(
        Hotel,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(upload_to="hotels/")
    caption = models.CharField(max_length=255, blank=True)
    is_main = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_main", "id"]

    def __str__(self) -> str:
        return f"{self.hotel.name} - Image #{self.pk}"


class Room(models.Model):
    class RoomType(models.TextChoices):
        SINGLE = "single", "Single"
        DOUBLE = "double", "Double"
        SUITE = "suite", "Suite"
        FAMILY = "family", "Family"

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="rooms")
    number = models.CharField(max_length=20)
    room_type = models.CharField(max_length=20, choices=RoomType.choices, default=RoomType.SINGLE)
    price_per_night = models.DecimalField(max_digits=8, decimal_places=2)
    capacity = models.PositiveIntegerField(default=1)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    breakfast_included = models.BooleanField(null=True, blank=True)
    pool_access = models.BooleanField(null=True, blank=True)
    parking_available = models.BooleanField(null=True, blank=True)
    wifi_available = models.BooleanField(null=True, blank=True)

    class Meta:
        ordering = ["hotel__city", "hotel__name", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["hotel", "number"],
                name="unique_room_number_per_hotel",
            )
        ]

    def __str__(self) -> str:
        guest_label = "guest" if self.capacity == 1 else "guests"
        return (
            f"{self.hotel.name} - Room {self.number} "
            f"({self.get_room_type_display()}, {self.capacity} {guest_label})"
        )

    @property
    def services(self) -> dict[str, bool]:
        return {
            "breakfast": self.hotel.has_breakfast if self.breakfast_included is None else self.breakfast_included,
            "pool": self.hotel.has_pool if self.pool_access is None else self.pool_access,
            "parking": self.hotel.has_parking if self.parking_available is None else self.parking_available,
            "wifi": self.hotel.has_wifi if self.wifi_available is None else self.wifi_available,
        }

    def is_available_for_dates(self, check_in, check_out) -> bool:
        if not self.is_active:
            return False

        has_open_window = self.availabilities.filter(
            available_from__lte=check_in,
            available_to__gte=check_out,
        ).exists()
        if not has_open_window:
            return False

        overlapping = self.bookings.filter(
            status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.PAID],
            check_in__lt=check_out,
            check_out__gt=check_in,
        )
        return not overlapping.exists()

    @property
    def average_rating(self) -> float | None:
        avg = self.reviews.aggregate(avg_rating=Avg("rating"))["avg_rating"]
        return round(float(avg), 1) if avg is not None else None


class RoomImage(models.Model):
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(upload_to="rooms/")
    caption = models.CharField(max_length=255, blank=True)
    is_main = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_main", "id"]

    def __str__(self) -> str:
        return f"{self.room} - Image #{self.pk}"


class RoomAvailability(models.Model):
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name="availabilities",
    )
    available_from = models.DateField()
    available_to = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["available_from", "available_to"]
        verbose_name = "Room availability"
        verbose_name_plural = "Room availabilities"

    def clean(self) -> None:
        if self.available_to <= self.available_from:
            raise ValidationError("available_to date must be after available_from date.")

        if self.room_id:
            overlapping = RoomAvailability.objects.filter(
                room=self.room,
                available_from__lt=self.available_to,
                available_to__gt=self.available_from,
            ).exclude(pk=self.pk)
            if overlapping.exists():
                raise ValidationError("This room already has an overlapping availability window.")

    def save(self, *args, **kwargs) -> None:
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.room}: {self.available_from} -> {self.available_to}"


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending Payment"
        CONFIRMED = "confirmed", "Confirmed"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    check_in = models.DateField()
    check_out = models.DateField()
    guests = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def clean(self) -> None:
        if not self.room_id:
            return
        if not self.room.is_active:
            raise ValidationError("This room is currently unavailable.")
        if self.check_out <= self.check_in:
            raise ValidationError("check_out date must be after check_in date.")
        if self.guests < 1 or self.guests > self.room.capacity:
            raise ValidationError(
                f"Number of guests must be between 1 and {self.room.capacity}."
            )

        if self.status != self.Status.CANCELLED:
            has_open_window = RoomAvailability.objects.filter(
                room=self.room,
                available_from__lte=self.check_in,
                available_to__gte=self.check_out,
            ).exists()
            if not has_open_window:
                raise ValidationError("This room is not open for booking on the selected dates.")

            overlapping = Booking.objects.filter(
                room=self.room,
                status__in=[self.Status.PENDING, self.Status.CONFIRMED, self.Status.PAID],
                check_in__lt=self.check_out,
                check_out__gt=self.check_in,
            ).exclude(pk=self.pk)

            if overlapping.exists():
                raise ValidationError("This room is already booked for the selected dates.")

    def save(self, *args, **kwargs) -> None:
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def nights(self) -> int:
        return max((self.check_out - self.check_in).days, 0)

    @property
    def total_price(self) -> Decimal:
        return Decimal(self.nights) * self.room.price_per_night

    def cancel(self) -> None:
        if self.status == self.Status.CANCELLED:
            raise ValidationError("Booking is already cancelled.")
        self.status = self.Status.CANCELLED
        self.save()

    def mark_paid(self) -> None:
        if self.status == self.Status.CANCELLED:
            raise ValidationError("Cannot pay for a cancelled booking.")
        self.status = self.Status.PAID
        self.paid_at = timezone.now()
        self.save()

    def __str__(self) -> str:
        return f"Booking #{self.pk} - {self.room} ({self.status})"


class Review(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "room"],
                name="unique_review_per_user_room",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user.username} -> {self.room} ({self.rating}/5)"


class ChatMessage(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_threads",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_chat_messages",
    )
    body = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Chat({self.user.username}) from {self.sender.username}: {self.body[:30]}"