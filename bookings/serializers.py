from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken
from .models import Booking, ChatMessage, Hotel, Review, Room

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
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


class HotelSerializer(serializers.ModelSerializer):
    # ავტომატურად დაგენერირებული Google Maps ბმული (name, address, city-ის მიხედვით)
    google_maps_url = serializers.ReadOnlyField()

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
        ]

    def to_representation(self, instance: Hotel) -> dict:
        data = super().to_representation(instance)
        request = self.context.get("request")
        target_lang = (request.query_params.get("lang") or "").strip().lower() if request else ""

        # ვთარგმნით მხოლოდ მაშინ, როცა GET მოთხოვნაში გადაცემულია ?lang=... (მაგ. ?lang=ka ან ?lang=en)
        if target_lang and data.get("description"):
            translator = HotelTranslator(target_lang=target_lang)
            data["description"] = translator.translate(data["description"], target_lang=target_lang)

        return data


class RoomSerializer(serializers.ModelSerializer):
    # დამატებითი გამოთვლადი ველები მოდელიდან
    services = serializers.ReadOnlyField()
    average_rating = serializers.ReadOnlyField()
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    hotel_city = serializers.CharField(source="hotel.city", read_only=True)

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
        ]


class BookingSerializer(serializers.ModelSerializer):
    # user ავტომატურად ივსება perform_create-ში; nights და total_price მოდელის property-ებია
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
        # ვქმნით დროებით (ან არსებულ) instance-ს და ვუშვებთ Booking.clean()-ს,
        # რომ თარიღების გადაფარვა და guests ლიმიტი API-დანაც 400 შეცდომად დაბრუნდეს
        instance = self.instance or Booking()
        for attr, value in attrs.items():
            setattr(instance, attr, value)

        if self.context.get("request") and not instance.user_id and self.context["request"].user.is_authenticated:
            instance.user = self.context["request"].user

        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)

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
            # ჩვეულებრივ მომხმარებელს არ სჭირდება 'user'-ის გაგზავნა (ავტომატურად request.user ხდება),
            # ხოლო ადმინისთვის perform_create-ში ვამოწმებთ, რომ გადაცემული იყოს
            "user": {"required": False, "allow_null": True},
        }
class EmailOrUsernameLoginSerializer(serializers.Serializer):
    # სამივე ველი ჩანს სქემაში (`username`, `email`, `password`) და არცერთი არ არის მკაცრად სავალდებულო ცალ-ცალკე,
    # რადგან მომხმარებელს შეუძლია შევიდეს ან `username`-ით, ან `email`-ით
    username = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        default="",
    )
    email = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        default="",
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

        # ვიღებთ მნიშვნელობას `email` ან `username` ველიდან (ან თუ `username` ველში ჩაწერეს email)
        identifier = email_input or username_input

        if not identifier or not password:
            raise serializers.ValidationError(
                {"detail": "Username or email and password are required."}
            )

        resolved_username = identifier

        # ვეძებთ მომხმარებელს email-ით (დიდი/პატარა ასოების გარეშე)
        user_by_email = User.objects.filter(email__iexact=identifier).first()
        if user_by_email:
            resolved_username = user_by_email.get_username()
        elif "@" in identifier:
            # თუ email ფორმატია და ბაზაში ასეთი email არ არსებობს
            raise serializers.ValidationError({"detail": "Invalid credentials."})

        # Django-ს `authenticate()` ამოწმებს `username` და `password` წყვილს
        request = self.context.get("request")
        user = authenticate(request=request, username=resolved_username, password=password)

        if not user:
            raise serializers.ValidationError({"detail": "Invalid credentials."})

        if not user.is_active:
            raise serializers.ValidationError({"detail": "User account is disabled."})

        # SimpleJWT ტოკენების გენერაცია
        refresh = RefreshToken.for_user(user)

        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
        }