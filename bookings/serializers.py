from urllib.parse import quote_plus  # ტექსტის URL-უსაფრთხო ფორმატში გადასაყვანად
from django.utils import timezone  # მიმდინარე თარიღის/დროის შესამოწმებლად
from rest_framework import serializers  # DRF სერიალიზატორების კლასები
from .models import Booking, Hotel, Payment, Review, Room  # bookings აპლიკაციის მოდელები


class HotelSerializer(serializers.ModelSerializer):
    # API-ის JSON პასუხში გენერირდება Google Maps-ის საძიებო ბმული
    google_maps_url = serializers.SerializerMethodField()

    class Meta:
        model = Hotel  # სერიალიზატორი მუშაობს Hotel მოდელზე
        fields = [
            "id",
            "name",
            "city",
            "address",
            "description",
            "latitude",
            "longitude",
            "google_maps_url",
            "has_breakfast",
            "has_pool",
            "has_parking",
            "has_wifi",
        ]
        read_only_fields = ["id", "google_maps_url"]  # ეს ველები პასუხში ავტომატურად იქმნება

    def get_google_maps_url(self, obj: Hotel) -> str:
        # ვაერთიანებთ სასტუმროს სახელს, მისამართს და ქალაქს, რომ Maps-მა ლოკაცია მოძებნოს
        raw_query = f"{obj.name}, {obj.address}, {obj.city}, Georgia"
        # ვაკოდირებთ მძიმეებს, ინტერვალებს და სპეციალურ სიმბოლოებს
        encoded_query = quote_plus(raw_query)
        # ვაბრუნებთ Google Maps-ის საძიებო ბმულს, რომელზე გადასვლისას ლოკაცია იძებნება
        return f"https://www.google.com/maps/search/?api=1&query={encoded_query}"


class RoomSerializer(serializers.ModelSerializer):
    # დამატებით ვაჩვენებთ სასტუმროს სახელს წაკითხვისას, ჩაწერისას კი გამოიყენება `hotel` ID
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
        # ნომრის ღამის ფასი უნდა იყოს დადებითი რიცხვი
        if value <= 0:
            raise serializers.ValidationError("Price per night must be greater than 0.")
        return value

    def validate_capacity(self, value):
        # ნომრის ტევადობა მინიმუმ 1 სტუმარი უნდა იყოს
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
        # ვიღებთ check_in და check_out თარიღებს (განახლებისას fallback არსებული ობიექტიდან)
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


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment  # სერიალიზატორი მუშაობს Payment მოდელზე
        fields = [
            "id",
            "booking",
            "amount",
            "method",
            "status",
            "paid_at",
        ]
        read_only_fields = ["id", "status", "paid_at"]

    def validate_amount(self, value):
        # გადახდის თანხა აუცილებლად უნდა იყოს 0-ზე მეტი
        if value <= 0:
            raise serializers.ValidationError("Payment amount must be greater than 0.")
        return value


class ReviewSerializer(serializers.ModelSerializer):
    # რეცენზიის ავტორის username ავტომატურად ივსება დაცული view-დან
    user = serializers.ReadOnlyField(source="user.username")

    class Meta:
        model = Review  # სერიალიზატორი მუშაობს Review მოდელზე
        fields = [
            "id",
            "hotel",
            "user",
            "rating",
            "comment",
            "created_at",
        ]
        read_only_fields = ["id", "user", "created_at"]

    def validate_rating(self, value):
        # შეფასება 1-დან 5-მდე დიაპაზონში უნდა მოთავსდეს
        if value < 1 or value > 5:
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value