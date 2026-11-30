from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Booking, Hotel, Review, Room

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ("id", "username", "email", "password")

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            password=validated_data["password"],
        )


class HotelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Hotel
        fields = (
            "id",
            "name",
            "city",
            "address",
            "description",
            "has_breakfast",
            "has_pool",
            "has_parking",
            "has_wifi",
        )


class RoomSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    city = serializers.CharField(source="hotel.city", read_only=True)
    hotel_description = serializers.CharField(source="hotel.description", read_only=True)
    services = serializers.DictField(read_only=True)
    average_rating = serializers.FloatField(read_only=True)
    is_available = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = (
            "id",
            "hotel",
            "hotel_name",
            "city",
            "hotel_description",
            "number",
            "room_type",
            "price_per_night",
            "capacity",
            "description",
            "is_active",
            "breakfast_included",
            "pool_access",
            "parking_available",
            "wifi_available",
            "services",
            "average_rating",
            "is_available",
        )

    def get_is_available(self, obj: Room) -> bool:
        request = self.context.get("request")
        check_in = request.query_params.get("check_in") if request else None
        check_out = request.query_params.get("check_out") if request else None
        if check_in and check_out:
            return obj.is_available_for_dates(check_in, check_out)
        return obj.is_active


class BookingSerializer(serializers.ModelSerializer):
    user = serializers.ReadOnlyField(source="user.username")
    room_number = serializers.CharField(source="room.number", read_only=True)
    hotel_name = serializers.CharField(source="room.hotel.name", read_only=True)
    city = serializers.CharField(source="room.hotel.city", read_only=True)
    nights = serializers.IntegerField(read_only=True)
    total_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Booking
        fields = (
            "id",
            "user",
            "room",
            "room_number",
            "hotel_name",
            "city",
            "check_in",
            "check_out",
            "guests",
            "status",
            "nights",
            "total_price",
            "paid_at",
            "created_at",
        )
        read_only_fields = ("id", "user", "nights", "total_price", "paid_at", "created_at")

    def validate(self, attrs):
        room = attrs.get("room", getattr(self.instance, "room", None))
        check_in = attrs.get("check_in", getattr(self.instance, "check_in", None))
        check_out = attrs.get("check_out", getattr(self.instance, "check_out", None))
        guests = attrs.get("guests", getattr(self.instance, "guests", None))
        status = attrs.get("status", getattr(self.instance, "status", Booking.Status.PENDING))

        temp_booking = Booking(
            pk=self.instance.pk if self.instance else None,
            user=self.instance.user if self.instance else self.context["request"].user,
            room=room,
            check_in=check_in,
            check_out=check_out,
            guests=guests,
            status=status,
        )
        try:
            temp_booking.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict or exc.messages)

        return attrs


class ReviewSerializer(serializers.ModelSerializer):
    user = serializers.ReadOnlyField(source="user.username")

    class Meta:
        model = Review
        fields = ("id", "user", "room", "rating", "comment", "created_at")
        read_only_fields = ("id", "user", "room", "created_at")