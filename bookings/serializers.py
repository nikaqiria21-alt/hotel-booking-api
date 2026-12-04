from urllib.parse import quote_plus  # მისამართის ტექსტის URL-უსაფრთხო ფორმატში გადასაყვანად
from django.contrib.auth import get_user_model  # პროექტის აქტიური User მოდელის მისაღებად
from django.contrib.auth.password_validation import validate_password  # პაროლის სირთულის შესამოწმებლად
from django.utils import timezone  # მიმდინარე თარიღის შესამოწმებლად
from rest_framework import serializers  # DRF სერიალიზატორების ბაზური კლასები
from .models import Booking, ChatMessage, Hotel, Review, Room # bookings აპლიკაციის მოდელები

User = get_user_model()  # ვიღებთ User მოდელს (custom ან სტანდარტულს)


class RegisterSerializer(serializers.ModelSerializer):
    # password ველი მხოლოდ ჩასაწერად არის და API-ის პასუხში არ ბრუნდება
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = User  # სერიალიზატორი მუშაობს User მოდელზე
        fields = [
            "id",
            "username",
            "email",
            "password",
        ]
        read_only_fields = ["id"]  # id ავტომატურად ენიჭება ბაზაში შენახვისას

    def validate_password(self, value: str) -> str:
        # ვამოწმებთ პაროლს Django-ს AUTH_PASSWORD_VALIDATORS წესების მიხედვით
        validate_password(value)
        return value

    def create(self, validated_data: dict):
        # ვიყენებთ create_user()-ს, რათა პაროლი დაჰეშდეს და ღია ტექსტად არ შეინახოს
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            password=validated_data["password"],
        )


class HotelSerializer(serializers.ModelSerializer):
    # ვირტუალური ველი, რომელიც მოდელში არ ინახება და API პასუხში მისამართიდან გენერირდება
    google_maps_url = serializers.SerializerMethodField()

    class Meta:
        model = Hotel  # სერიალიზატორი მუშაობს Hotel მოდელზე
        fields = [
            "id",
            "name",
            "city",
            "address",
            "description",
            "google_maps_url",
            "has_breakfast",
            "has_pool",
            "has_parking",
            "has_wifi",
        ]
        read_only_fields = ["id", "google_maps_url"]  # id და google_maps_url ავტომატურად იქმნება

    def get_google_maps_url(self, obj: Hotel) -> str:
        # ვადგენთ საძიებო მისამართს სასტუმროს სახელიდან, მისამართიდან, ქალაქიდან და ქვეყნიდან
        country = "Georgia"
        raw_parts = [obj.name, obj.address, obj.city, country]
        clean_parts = []

        for part in raw_parts:
            # ვამოწმებთ, რომ ველი ცარიელი არ იყოს და დუბლირებული სიტყვები არ ჩაიწეროს
            if part and str(part).strip():
                text = str(part).strip()
                if text.lower() not in " ".join(clean_parts).lower():
                    clean_parts.append(text)

        if not clean_parts:
            return "https://www.google.com/maps/search/?api=1&query="

        # ვაკოდირებთ შეკრებილ მისამართს URL-უსაფრთხო ფორმატში
        encoded_query = quote_plus(", ".join(clean_parts))
        return f"https://www.google.com/maps/search/?api=1&query={encoded_query}"


class RoomSerializer(serializers.ModelSerializer):
    # წაკითხვისას აჩვენებს სასტუმროს სახელს, ხოლო ჩაწერისას გამოიყენება `hotel` ID
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)

    class Meta:
        model = Room  # სერიალიზატორი მუშაობს Room მოდელზე
        fields = [
            "id",
            "hotel",
            "hotel_name",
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
        ]
        read_only_fields = ["id", "hotel_name"]

    def validate_price_per_night(self, value):
        # ნომრის ღამის ფასი უნდა იყოს 0-ზე მეტი
        if value <= 0:
            raise serializers.ValidationError("Price per night must be greater than 0.")
        return value

    def validate_capacity(self, value):
        # ტევადობა მინიმუმ 1 სტუმარი უნდა იყოს
        if value < 1:
            raise serializers.ValidationError("Capacity must be at least 1.")
        return value


class BookingSerializer(serializers.ModelSerializer):
    # ავტორიზებული მომხმარებლის username ავტომატურად მოდის request.user-დან
    user = serializers.ReadOnlyField(source="user.username")

    class Meta:
        model = Booking  # სერიალიზატორი მუშაობს Booking მოდელზე
        fields = [
            "id",
            "user",
            "room",
            "check_in",
            "check_out",
            "guests",
            "status",
            "total_price",
            "created_at",
        ]
        read_only_fields = ["id", "user", "status", "total_price", "created_at"]

    def validate(self, attrs):
        # ვიღებთ თარიღებს, ნომერს და სტუმრების რაოდენობას (განახლებისას fallback არსებული ობიექტიდან)
        check_in = attrs.get("check_in", getattr(self.instance, "check_in", None))
        check_out = attrs.get("check_out", getattr(self.instance, "check_out", None))
        room = attrs.get("room", getattr(self.instance, "room", None))
        guests = attrs.get("guests", getattr(self.instance, "guests", None))

        if check_in and check_out:
            # გასვლის თარიღი აუცილებლად უნდა იყოს შესვლის თარიღზე გვიან
            if check_out <= check_in:
                raise serializers.ValidationError(
                    {"check_out": "Check-out date must be after check-in date."}
                )
            # ახალი ჯავშნისას წარსული check_in თარიღი იბლოკება
            if self.instance is None and check_in < timezone.localdate():
                raise serializers.ValidationError(
                    {"check_in": "Check-in date cannot be in the past."}
                )

        if room and guests is not None:
            # სტუმრების რაოდენობა არ უნდა აღემატებოდეს ნომრის capacity-ს
            if guests > room.capacity:
                raise serializers.ValidationError(
                    {"guests": f"Room capacity is {room.capacity} guests."}
                )

        return attrs


class ReviewSerializer(serializers.ModelSerializer):
    # რეცენზიის ავტორის username ავტომატურად ივსება view-დან
    user = serializers.ReadOnlyField(source="user.username")

    class Meta:
        model = Review  # სერიალიზატორი მუშაობს Review მოდელზე
        fields = [
            "id",
            "room",
            "user",
            "rating",
            "comment",
            "created_at",
        ]
        read_only_fields = ["id", "room", "user", "created_at"]

    def validate_rating(self, value):
        # შეფასება 1-დან 5-მდე დიაპაზონში უნდა მოთავსდეს
        if value < 1 or value > 5:
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value
class ChatMessageSerializer(serializers.ModelSerializer):
    # კითხვისას ვაბრუნებთ username-ებს და ავტოტრანსფორმირებულ მონაცემებს
    user_username = serializers.CharField(source="user.username", read_only=True)
    sender_username = serializers.CharField(source="sender.username", read_only=True)
    sender_is_staff = serializers.BooleanField(source="sender.is_staff", read_only=True)

    # ადმინს შეუძლია POST-ში გადასცეს `user` (რომელ მომხმარებელს სწერს); ჩვეულებრივ იუზერს არ სჭირდება
    user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        required=False,
    )

    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "user",
            "user_username",
            "sender",
            "sender_username",
            "sender_is_staff",
            "body",
            "is_read",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "user_username",
            "sender",
            "sender_username",
            "sender_is_staff",
            "is_read",
            "created_at",
        ]

    def validate_body(self, value: str) -> str:
        # ცარიელი ან მხოლოდ space-ებისგან შემდგარი შეტყობინება იბლოკება
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Message body cannot be empty.")
        return cleaned