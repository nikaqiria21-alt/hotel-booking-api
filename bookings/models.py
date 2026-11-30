from decimal import Decimal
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

    # სერვისები / მომსახურებები
    has_breakfast = models.BooleanField(default=False)
    has_pool = models.BooleanField(default=False)
    has_parking = models.BooleanField(default=False)
    has_wifi = models.BooleanField(default=True)

    class Meta:
        ordering = ["city", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.city})"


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
    is_active = models.BooleanField(default=True)  # ადმინის კონტროლი (აქტიურია თუ არა ნომერი)

    # ნომრის დონეზეც შეგვიძლია სერვისების გადაფარვა ან მემკვიდრეობა
    breakfast_included = models.BooleanField(null=True, blank=True)
    pool_access = models.BooleanField(null=True, blank=True)
    parking_available = models.BooleanField(null=True, blank=True)
    wifi_available = models.BooleanField(null=True, blank=True)

    class Meta:
        ordering = ["hotel__city", "hotel__name", "number"]
        constraints = [
            models.UniqueConstraint(fields=["hotel", "number"], name="unique_room_number_per_hotel")
        ]

    def __str__(self) -> str:
        return f"{self.hotel.name} - Room {self.number}"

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
            raise ValidationError("ეს ნომერი ამჟამად მიუწვდომელია.")
        if self.check_out <= self.check_in:
            raise ValidationError("check_out თარიღი უნდა იყოს check_in თარიღზე გვიანი.")
        if self.guests < 1 or self.guests > self.room.capacity:
            raise ValidationError(
                f"სტუმრების რაოდენობა უნდა იყოს 1-დან {self.room.capacity}-მდე."
            )

        if self.status != self.Status.CANCELLED:
            overlapping = Booking.objects.filter(
                room=self.room,
                status__in=[self.Status.PENDING, self.Status.CONFIRMED, self.Status.PAID],
                check_in__lt=self.check_out,
                check_out__gt=self.check_in,
            ).exclude(pk=self.pk)

            if overlapping.exists():
                raise ValidationError("ეს ნომერი მითითებულ თარიღებში უკვე დაჯავშნილია.")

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
            raise ValidationError("ჯავშანი უკვე გაუქმებულია.")
        self.status = self.Status.CANCELLED
        self.save()

    def mark_paid(self) -> None:
        if self.status == self.Status.CANCELLED:
            raise ValidationError("გაუქმებული ჯავშნის გადახდა შეუძლებელია.")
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
            models.UniqueConstraint(fields=["user", "room"], name="unique_review_per_user_room")
        ]

    def __str__(self) -> str:
        return f"{self.user.username} -> {self.room} ({self.rating}/5)"