from decimal import Decimal

from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    Booking,
    ChatMessage,
    Hotel,
    HotelImage,
    Review,
    Room,
    RoomImage,
)

User = get_user_model()


@extend_schema_field(OpenApiTypes.STR)
class UsernameStringField(serializers.CharField):
    """Swagger-ში `username` ველის მაგალითად `"string"`-ის საჩვენებლად."""


class RegisterSerializer(serializers.ModelSerializer):
    username = UsernameStringField(max_length=150)
    # პაროლი მხოლოდ ჩაწერისთვისაა (write_only), პასუხში არ ბრუნდება
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = User
        fields = ["id", "username", "email", "password"]

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            password=validated_data["password"],
        )


class EmailOrUsernameLoginSerializer(serializers.Serializer):
    """
    Login endpoint-ის სხემაში აჩვენებს `username`, `email` და `password` ველებს (`"string"`).
    მომხმარებელს შეუძლია შევიდეს როგორც `email`-ით, ისე `username`-ით.
    """

    username = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
    )
    email = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
    )
    password = serializers.CharField(
        required=True,
        write_only=True,
        style={"input_type": "password"},
    )

    def validate(self, attrs):
        username_input = (attrs.get("username") or "").strip()
        email_input = (attrs.get("email") or "").strip()
        password = attrs.get("password")

        # უპირატესობას ვაძლევთ `email`-ს თუ შევსებულია, წინააღმდეგ შემთხვევაში ვიღებთ `username`-ს
        identifier = email_input or username_input

        if not identifier or not password:
            raise serializers.ValidationError(
                {"detail": "Username or email and password are required."}
            )

        resolved_username = identifier

        # ვეძებთ მომხმარებელს email-ით (case-insensitive)
        user_by_email = User.objects.filter(email__iexact=identifier).first()
        if user_by_email:
            resolved_username = user_by_email.get_username()
        elif "@" in identifier:
            raise serializers.ValidationError({"detail": "Invalid credentials."})

        request = self.context.get("request")
        user = authenticate(request=request, username=resolved_username, password=password)

        if not user:
            raise serializers.ValidationError({"detail": "Invalid credentials."})

        if not user.is_active:
            raise serializers.ValidationError({"detail": "User account is disabled."})

        refresh = RefreshToken.for_user(user)

        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
        }


class GoogleLoginSerializer(serializers.Serializer):
    """Google Sign-In-დან მიღებული ID token-ით ავტორიზაცია."""

    id_token = serializers.CharField(
        required=True,
        write_only=True,
        help_text="Google ID token (credential) received on the client",
    )


class HotelImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = HotelImage
        fields = ["id", "hotel", "image", "image_url", "caption", "is_main", "created_at"]
        read_only_fields = ["id", "hotel", "image_url", "created_at"]

    def get_image_url(self, obj: HotelImage) -> str | None:
        if not obj.image:
            return None
        request = self.context.get("request")
        url = obj.image.url
        return request.build_absolute_uri(url) if request else url


class RoomImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = RoomImage
        fields = ["id", "room", "image", "image_url", "caption", "is_main", "created_at"]
        read_only_fields = ["id", "room", "image_url", "created_at"]

    def get_image_url(self, obj: RoomImage) -> str | None:
        if not obj.image:
            return None
        request = self.context.get("request")
        url = obj.image.url
        return request.build_absolute_uri(url) if request else url


class HotelSerializer(serializers.ModelSerializer):
    # ავტომატურად დაგენერირებული Google Maps ბმული და სასტუმროს სურათები
    google_maps_url = serializers.ReadOnlyField()
    images = HotelImageSerializer(many=True, read_only=True)

    class Meta:
        model = Hotel
        fields = [
            "id",
            "name",
            "city",
            "address",
            "description",
            "has_breakfast",
            "has_pool",
            "has_parking",
            "has_wifi",
            "google_maps_url",
            "images",
        ]

    def to_representation(self, instance: Hotel) -> dict:
        data = super().to_representation(instance)
        request = self.context.get("request")
        target_lang = (request.query_params.get("lang") or "").strip().lower() if request else ""

        if target_lang and data.get("description"):
            try:
                from .translator import HotelTranslator

                translator = HotelTranslator(target_lang=target_lang)
                data["description"] = translator.translate(data["description"], target_lang=target_lang)
            except Exception:
                # გარე თარჯიმნის პრობლემისას ორიგინალი აღწერა უცვლელად დარჩეს
                pass

        return data


class RoomSerializer(serializers.ModelSerializer):
    # დამატებითი გამოთვლადი ველები და ოთახის ფოტოები
    services = serializers.ReadOnlyField()
    average_rating = serializers.ReadOnlyField()
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    hotel_city = serializers.CharField(source="hotel.city", read_only=True)
    images = RoomImageSerializer(many=True, read_only=True)

    class Meta:
        model = Room
        fields = [
            "id",
            "hotel",
            "hotel_name",
            "hotel_city",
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
            "images",
        ]


class AvailableRoomSerializer(serializers.ModelSerializer):
    """არჩეულ თარიღებში თავისუფალი ოთახის სრული ინფორმაცია, ფასები და სასტუმროს/ოთახის ფოტოები."""

    hotel = HotelSerializer(read_only=True)
    images = RoomImageSerializer(many=True, read_only=True)
    services = serializers.ReadOnlyField()
    average_rating = serializers.ReadOnlyField()
    nights = serializers.SerializerMethodField()
    total_price = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = [
            "id",
            "number",
            "room_type",
            "price_per_night",
            "nights",
            "total_price",
            "capacity",
            "description",
            "is_active",
            "breakfast_included",
            "pool_access",
            "parking_available",
            "wifi_available",
            "services",
            "average_rating",
            "images",
            "hotel",
        ]

    def get_nights(self, obj: Room) -> int:
        check_in = self.context.get("check_in")
        check_out = self.context.get("check_out")
        if check_in and check_out and check_out > check_in:
            return (check_out - check_in).days
        return 0

    def get_total_price(self, obj: Room) -> Decimal:
        nights = self.get_nights(obj)
        return Decimal(nights) * obj.price_per_night


class BookingSerializer(serializers.ModelSerializer):
    user = serializers.StringRelatedField(read_only=True)
    nights = serializers.ReadOnlyField()
    total_price = serializers.ReadOnlyField()

    class Meta:
        model = Booking
        fields = [
            "id",
            "user",
            "room",
            "check_in",
            "check_out",
            "guests",
            "status",
            "paid_at",
            "created_at",
            "nights",
            "total_price",
        ]
        read_only_fields = ["status", "paid_at", "created_at"]

    def validate(self, attrs):
        instance = self.instance or Booking()
        for attr, value in attrs.items():
            setattr(instance, attr, value)

        if (
            self.context.get("request")
            and not instance.user_id
            and self.context["request"].user.is_authenticated
        ):
            instance.user = self.context["request"].user

        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            )

        return attrs


class ReviewSerializer(serializers.ModelSerializer):
    user = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = Review
        fields = ["id", "user", "room", "rating", "comment", "created_at"]
        read_only_fields = ["user", "room", "created_at"]


class ChatMessageSerializer(serializers.ModelSerializer):
    sender_username = serializers.CharField(source="sender.username", read_only=True)
    user_username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "user",
            "user_username",
            "sender",
            "sender_username",
            "body",
            "is_read",
            "created_at",
        ]
        read_only_fields = ["sender", "created_at"]
        extra_kwargs = {
            "user": {"required": False, "allow_null": True},
        }