from decimal import Decimal
from urllib.parse import quote_plus

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.utils import timezone


class Hotel(models.Model):
    name = models.CharField(max_length=120)  # სასტუმროს სახელი
    city = models.CharField(max_length=100)  # ქალაქი ან რეგიონი
    address = models.CharField(max_length=255, blank=True)  # ზუსტი მისამართი
    description = models.TextField(blank=True)  # სასტუმროს აღწერა

    # სერვისები / მომსახურებები
    has_breakfast = models.BooleanField(default=False)  # საუზმე
    has_pool = models.BooleanField(default=False)  # აუზი
    has_parking = models.BooleanField(default=False)  # პარკინგი
    has_wifi = models.BooleanField(default=True)  # უფასო Wi-Fi

    class Meta:
        ordering = ["city", "name"]  # სორტირება ქალაქისა და სახელის მიხედვით

    @property
    def google_maps_url(self) -> str | None:
        # ავტომატურად აგენერირებს Google Maps საძიებო ბმულს სახელით, მისამართით და ქალაქით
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
    )  # სასტუმრო, რომელსაც ეკუთვნის სურათი
    image = models.ImageField(upload_to="hotels/")  # ატვირთული სურათი (MEDIA_ROOT/hotels/)
    caption = models.CharField(max_length=255, blank=True)  # სურათის მოკლე აღწერა
    is_main = models.BooleanField(default=False)  # მთავარი სურათის მონიშვნა
    created_at = models.DateTimeField(auto_now_add=True)  # ატვირთვის დრო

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

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="rooms")  # კავშირი სასტუმროსთან
    number = models.CharField(max_length=20)  # ნომრის ნომერი
    room_type = models.CharField(max_length=20, choices=RoomType.choices, default=RoomType.SINGLE)  # ნომრის ტიპი
    price_per_night = models.DecimalField(max_digits=8, decimal_places=2)  # ფასი ერთ ღამეზე
    capacity = models.PositiveIntegerField(default=1)  # მაქსიმალური სტუმრების რაოდენობა
    description = models.TextField(blank=True)  # ნომრის აღწერა
    is_active = models.BooleanField(default=True)  # ადმინის კონტროლი (აქტიურია თუ არა ნომერი)

    # ნომრის დონეზე სერვისების გადაფარვა ან სასტუმროდან მემკვიდრეობა (None = სასტუმროს მნიშვნელობა)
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
            )  # ერთ სასტუმროში ერთი და იგივე ნომერი არ განმეორდეს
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
        if not self.is_active:  # არააქტიური ნომერი თავისუფალი არ არის
            return False
        overlapping = self.bookings.filter(
            status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.PAID],
            check_in__lt=check_out,
            check_out__gt=check_in,
        )
        return not overlapping.exists()

    @property
    def average_rating(self) -> float | None:
        avg = self.reviews.aggregate(avg_rating=Avg("rating"))["avg_rating"]  # საშუალო შეფასების გამოთვლა ბაზაში
        return round(float(avg), 1) if avg is not None else None


class RoomImage(models.Model):
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name="images",
    )  # ოთახი, რომელსაც ეკუთვნის სურათი
    image = models.ImageField(upload_to="rooms/")  # ატვირთული ფოტო (MEDIA_ROOT/rooms/)
    caption = models.CharField(max_length=255, blank=True)  # ფოტოს მოკლე აღწერა
    is_main = models.BooleanField(default=False)  # მთავარი ფოტოს მონიშვნა
    created_at = models.DateTimeField(auto_now_add=True)  # ატვირთვის დრო

    class Meta:
        ordering = ["-is_main", "id"]

    def __str__(self) -> str:
        return f"{self.room} - Image #{self.pk}"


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
    )  # ჯავშნის ავტორი მომხმარებელი
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name="bookings",
    )  # დაჯავშნილი ნომერი
    check_in = models.DateField()  # ჩასვლის თარიღი
    check_out = models.DateField()  # გასვლის თარიღი
    guests = models.PositiveIntegerField(default=1)  # სტუმრების რაოდენობა
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)  # ჯავშნის სტატუსი
    paid_at = models.DateTimeField(null=True, blank=True)  # გადახდის დრო
    created_at = models.DateTimeField(auto_now_add=True)  # შექმნის დრო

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

        if self.status != self.Status.CANCELLED:  # გაუქმებულ ჯავშანზე თარიღების გადაფარვას არ ვზღუდავთ
            overlapping = Booking.objects.filter(
                room=self.room,
                status__in=[self.Status.PENDING, self.Status.CONFIRMED, self.Status.PAID],
                check_in__lt=self.check_out,
                check_out__gt=self.check_in,
            ).exclude(pk=self.pk)

            if overlapping.exists():
                raise ValidationError("This room is already booked for the selected dates.")

    def save(self, *args, **kwargs) -> None:
        self.full_clean()  # შენახვამდე სრული ვალიდაციის გაშვება
        super().save(*args, **kwargs)

    @property
    def nights(self) -> int:
        return max((self.check_out - self.check_in).days, 0)  # ღამეების რაოდენობა

    @property
    def total_price(self) -> Decimal:
        return Decimal(self.nights) * self.room.price_per_night  # ჯამური ფასი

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
    )  # შემფასებელი მომხმარებელი
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name="reviews",
    )  # შეფასებული ნომერი
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )  # შეფასება 1-დან 5-მდე
    comment = models.TextField(blank=True)  # კომენტარი
    created_at = models.DateTimeField(auto_now_add=True)  # შექმნის დრო

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "room"],
                name="unique_review_per_user_room",
            )  # ერთი მომხმარებლისგან ერთ ნომერზე მხოლოდ ერთი ჩანაწერი
        ]

    def __str__(self) -> str:
        return f"{self.user.username} -> {self.room} ({self.rating}/5)"


class ChatMessage(models.Model):
    # დიალოგის მფლობელი მომხმარებელი (ადმინთან მიმოწერის "თემა/ოთახი" თითო მომხმარებელზე)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_threads",
    )
    # შეტყობინების რეალური გამგზავნი (შეიძლება იყოს თავად user ან staff/admin)
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_chat_messages",
    )
    body = models.TextField()  # შეტყობინების ტექსტი
    is_read = models.BooleanField(default=False)  # წაკითხვის სტატუსი
    created_at = models.DateTimeField(auto_now_add=True)  # გაგზავნის დრო

    class Meta:
        ordering = ["created_at"]  # შეტყობინებები ქრონოლოგიურად, ძველიდან ახლისკენ

    def __str__(self) -> str:
        return f"Chat({self.user.username}) from {self.sender.username}: {self.body[:30]}"