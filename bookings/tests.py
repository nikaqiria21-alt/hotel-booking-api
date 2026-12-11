from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from bookings.models import Booking, Hotel, Review, Room, RoomAvailability

User = get_user_model()


class BookingsAPITestCase(APITestCase):
    """ინტეგრაციული ტესტები Hotel Booking API-ის ძირითადი სცენარებისთვის."""

    def setUp(self):
        self.password = "TestPass123!"

        self.guest = User.objects.create_user(
            username="guest_test",
            email="guest_test@example.com",
            password=self.password,
        )
        self.admin = User.objects.create_user(
            username="admin_test",
            email="admin_test@example.com",
            password=self.password,
            is_staff=True,
            is_superuser=True,
        )

        self.register_url = "/api/auth/register/"
        self.login_url = "/api/auth/login/"
        self.hotels_url = "/api/hotels/"
        self.rooms_url = "/api/rooms/"
        self.bookings_url = "/api/bookings/"

        self.tbilisi_hotel = Hotel.objects.create(
            name="Tbilisi Palace",
            city="Tbilisi",
            address="Shota Rustaveli Ave 24",
            description="City center hotel",
            has_breakfast=True,
            has_wifi=True,
            has_parking=True,
            has_pool=False,
        )
        self.batumi_hotel = Hotel.objects.create(
            name="Batumi Pearl",
            city="Batumi",
            address="Kobaladze St 8",
            description="Hotel near the sea",
            has_breakfast=False,
            has_wifi=True,
            has_parking=True,
            has_pool=True,
        )

        # ვალიდური room_type მნიშვნელობების ამოღება მოდელის choices-დან
        room_type_field = Room._meta.get_field("room_type")
        valid_room_types = [
            choice_value
            for choice_value, _choice_label in (room_type_field.choices or [])
        ]
        self.default_room_type = valid_room_types[0] if valid_room_types else "double"
        self.second_room_type = (
            valid_room_types[1] if len(valid_room_types) > 1 else self.default_room_type
        )

        self.room_1 = Room.objects.create(
            hotel=self.tbilisi_hotel,
            number="101",
            room_type=self.default_room_type,
            price_per_night=Decimal("120.00"),
            capacity=2,
            description="Comfortable room",
        )
        self.room_2 = Room.objects.create(
            hotel=self.batumi_hotel,
            number="305",
            room_type=self.second_room_type,
            price_per_night=Decimal("250.00"),
            capacity=4,
            description="Spacious room with pool access",
        )

        # ადმინის მიერ გახსნილი თავისუფალი პერიოდები ტესტირებისთვის
        window_start = date.today() + timedelta(days=1)
        window_end = date.today() + timedelta(days=60)
        RoomAvailability.objects.create(
            room=self.room_1,
            available_from=window_start,
            available_to=window_end,
        )
        RoomAvailability.objects.create(
            room=self.room_2,
            available_from=window_start,
            available_to=window_end,
        )

    def _login_and_set_token(self, username: str, password: str) -> dict:
        """ასრულებს JWT login-ს და აყენებს Bearer ტოკენს test client-ზე."""
        res = self.client.post(
            self.login_url,
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        access_token = res.data.get("access")
        self.assertIsNotNone(access_token, "Expected 'access' token in login response")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        return res.data

    @staticmethod
    def _extract_status(response_data):
        """პოულობს სტატუსს როგორც top-level, ისე nested dictionary-ში."""
        if not isinstance(response_data, dict):
            return None
        if "status" in response_data:
            return response_data["status"]
        for key in ("booking", "data", "result"):
            nested = response_data.get(key)
            if isinstance(nested, dict) and "status" in nested:
                return nested["status"]
        return None

    def test_auth_register_and_login(self):
        """მომხმარებლის რეგისტრაცია და JWT access/refresh ტოკენების მიღება."""
        reg_res = self.client.post(
            self.register_url,
            {
                "username": "new_guest",
                "email": "new_guest@example.com",
                "password": self.password,
            },
            format="json",
        )
        self.assertIn(reg_res.status_code, [status.HTTP_200_OK, status.HTTP_201_CREATED])

        tokens = self._login_and_set_token("new_guest", self.password)
        self.assertIn("access", tokens)
        self.assertIn("refresh", tokens)

    def test_only_admin_can_create_hotel_and_room(self):
        """სასტუმროსა და ოთახის შექმნა შეუძლია მხოლოდ admin/staff-ს."""
        hotel_payload = {
            "name": "Gudauri Peak",
            "city": "Gudauri",
            "address": "Slope Rd 12",
            "description": "Ski hotel",
            "has_breakfast": True,
            "has_wifi": True,
            "has_parking": True,
            "has_pool": True,
        }

        self._login_and_set_token(self.guest.username, self.password)
        denied_res = self.client.post(self.hotels_url, hotel_payload, format="json")
        self.assertIn(denied_res.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

        self._login_and_set_token(self.admin.username, self.password)
        created_hotel_res = self.client.post(self.hotels_url, hotel_payload, format="json")
        self.assertEqual(created_hotel_res.status_code, status.HTTP_201_CREATED)

        hotel_id = created_hotel_res.data["id"]
        created_room_res = self.client.post(
            self.rooms_url,
            {
                "hotel": hotel_id,
                "number": "501",
                "room_type": self.default_room_type,
                "price_per_night": "200.00",
                "capacity": 3,
                "description": "Mountain view room",
            },
            format="json",
        )
        self.assertEqual(
            created_room_res.status_code,
            status.HTTP_201_CREATED,
            msg=f"Room creation failed: {created_room_res.data}",
        )

    def test_room_filtering_by_city_service_and_availability(self):
        """ოთახების ფილტრაცია ქალაქით, სერვისით და თავისუფალი თარიღებით."""
        check_in = date.today() + timedelta(days=7)
        check_out = date.today() + timedelta(days=9)

        Booking.objects.create(
            user=self.guest,
            room=self.room_1,
            check_in=check_in,
            check_out=check_out,
            guests=2,
            status="paid",
        )

        res = self.client.get(
            self.rooms_url,
            {
                "city": "Tbilisi",
                "has_breakfast": "true",
                "check_in": check_in.isoformat(),
                "check_out": check_out.isoformat(),
            },
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        items = res.data.get("results", res.data) if isinstance(res.data, dict) else res.data
        ids = [item["id"] for item in items]
        self.assertNotIn(self.room_1.id, ids)

        free_check_in = date.today() + timedelta(days=15)
        free_check_out = date.today() + timedelta(days=17)
        free_res = self.client.get(
            self.rooms_url,
            {
                "city": "Tbilisi",
                "has_breakfast": "true",
                "check_in": free_check_in.isoformat(),
                "check_out": free_check_out.isoformat(),
            },
        )
        self.assertEqual(free_res.status_code, status.HTTP_200_OK)
        free_items = (
            free_res.data.get("results", free_res.data)
            if isinstance(free_res.data, dict)
            else free_res.data
        )
        free_ids = [item["id"] for item in free_items]
        self.assertIn(self.room_1.id, free_ids)

    def test_booking_create_pay_and_cancel_workflow(self):
        """ჯავშნის შექმნა, გადახდა (/pay/) და გაუქმება (/cancel/)."""
        self._login_and_set_token(self.guest.username, self.password)

        # ღია შუალედის გარეთ დაჯავშნა უნდა დაიბლოკოს (400 Bad Request)
        out_of_window_res = self.client.post(
            self.bookings_url,
            {
                "room": self.room_1.id,
                "check_in": (date.today() + timedelta(days=90)).isoformat(),
                "check_out": (date.today() + timedelta(days=92)).isoformat(),
                "guests": 2,
            },
            format="json",
        )
        self.assertEqual(out_of_window_res.status_code, status.HTTP_400_BAD_REQUEST)

        d1 = date.today() + timedelta(days=30)
        d2 = date.today() + timedelta(days=32)

        create_res = self.client.post(
            self.bookings_url,
            {
                "room": self.room_1.id,
                "check_in": d1.isoformat(),
                "check_out": d2.isoformat(),
                "guests": 2,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        booking_id = create_res.data["id"]

        pay_res = self.client.post(f"{self.bookings_url}{booking_id}/pay/", format="json")
        self.assertEqual(pay_res.status_code, status.HTTP_200_OK)

        booking_after_pay = Booking.objects.get(pk=booking_id)
        paid_status = self._extract_status(pay_res.data) or booking_after_pay.status
        self.assertEqual(paid_status, "paid")

        d3 = date.today() + timedelta(days=35)
        d4 = date.today() + timedelta(days=37)
        create_res_2 = self.client.post(
            self.bookings_url,
            {
                "room": self.room_2.id,
                "check_in": d3.isoformat(),
                "check_out": d4.isoformat(),
                "guests": 2,
            },
            format="json",
        )
        self.assertEqual(create_res_2.status_code, status.HTTP_201_CREATED)
        booking_2_id = create_res_2.data["id"]

        cancel_res = self.client.post(f"{self.bookings_url}{booking_2_id}/cancel/", format="json")
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)

        booking_after_cancel = Booking.objects.get(pk=booking_2_id)
        cancelled_status = self._extract_status(cancel_res.data) or booking_after_cancel.status
        self.assertEqual(cancelled_status, "cancelled")

    def test_room_reviews_1_to_5_stars(self):
        """1-დან 5 ვარსკვლავამდე შეფასების შექმნა და ვალიდაცია."""
        self._login_and_set_token(self.guest.username, self.password)
        reviews_url = f"{self.rooms_url}{self.room_1.id}/reviews/"

        valid_res = self.client.post(
            reviews_url,
            {"rating": 5, "comment": "Very clean and great location"},
            format="json",
        )
        self.assertEqual(valid_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Review.objects.filter(room=self.room_1, user=self.guest, rating=5).exists())

        invalid_res = self.client.post(
            reviews_url,
            {"rating": 0, "comment": "Invalid rating"},
            format="json",
        )
        self.assertEqual(invalid_res.status_code, status.HTTP_400_BAD_REQUEST)