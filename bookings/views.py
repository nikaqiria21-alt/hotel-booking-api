from datetime import date
from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .filters import RoomFilter
from .models import Booking, Hotel, Review, Room
from .permissions import IsAdminOrReadOnly, IsOwnerOrAdmin
from .serializers import (
    BookingSerializer,
    HotelSerializer,
    RegisterSerializer,
    ReviewSerializer,
    RoomSerializer,
)


@extend_schema(tags=["Auth"])
class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny] # რეგისტრაცია ღიაა ყველასთვის


@extend_schema(tags=["Hotels"])
class HotelViewSet(viewsets.ModelViewSet):
    queryset = Hotel.objects.all()
    serializer_class = HotelSerializer
    permission_classes = [IsAdminOrReadOnly] # წაკითხვა ყველასთვის, შექმნა/შეცვლა/წაშლა მხოლოდ ადმინისთვის
    filterset_fields = ["city", "has_breakfast", "has_pool", "has_parking", "has_wifi"] # ფილტრაციის ველები
    search_fields = ["name", "city", "address", "description"] # საძიებო ველები (მისამართის ჩათვლით)


@extend_schema(tags=["Rooms"])
class RoomViewSet(viewsets.ModelViewSet):
    serializer_class = RoomSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_class = RoomFilter
    search_fields = ["number", "description", "hotel__name", "hotel__city", "hotel__address"]
    ordering_fields = ["price_per_night", "capacity", "number"]

    @extend_schema(
        parameters=[
            OpenApiParameter("check_in", date, description="Check-in date (YYYY-MM-DD)"),
            OpenApiParameter("check_out", date, description="Check-out date (YYYY-MM-DD)"),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = Room.objects.select_related("hotel").prefetch_related("reviews")
        if not (self.request.user.is_authenticated and self.request.user.is_staff):
            qs = qs.filter(is_active=True) # არა-სტაფ მომხმარებელს მხოლოდ აქტიური ნომრები უჩანს

        check_in_str = self.request.query_params.get("check_in")
        check_out_str = self.request.query_params.get("check_out")
        if check_in_str and check_out_str:
            try:
                check_in = date.fromisoformat(check_in_str)
                check_out = date.fromisoformat(check_out_str)
                if check_out > check_in:
                    busy_room_ids = Booking.objects.filter(
                        status__in=[
                            Booking.Status.PENDING,
                            Booking.Status.CONFIRMED,
                            Booking.Status.PAID,
                        ],
                        check_in__lt=check_out,
                        check_out__gt=check_in,
                    ).values_list("room_id", flat=True)
                    qs = qs.exclude(id__in=busy_room_ids) # გამოვრიცხავთ მოცემულ თარიღებში დაკავებულ ნომრებს
            except ValueError:
                pass
        return qs


@extend_schema(tags=["Bookings"])
class BookingViewSet(viewsets.ModelViewSet):
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrAdmin]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return Booking.objects.none()
        qs = Booking.objects.select_related("room", "room__hotel", "user")
        if self.request.user.is_staff:
            return qs.all() # ადმინი ხედავს ყველა ჯავშანს
        return qs.filter(user=self.request.user) # ჩვეულებრივი მომხმარებელი ხედავს მხოლოდ საკუთარ ჯავშნებს

    def perform_create(self, serializer):
        serializer.save(user=self.request.user) # ჯავშანს ავტომატურად მივაბამთ მიმდინარე მომხმარებელს

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = self.get_object()
        try:
            booking.cancel()
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(BookingSerializer(booking).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        booking = self.get_object()
        try:
            booking.mark_paid()
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "message": "Payment completed successfully.",
                "booking": BookingSerializer(booking).data,
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Reviews"])
class RoomReviewListCreateView(generics.ListCreateAPIView):
    serializer_class = ReviewSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        room_id = self.kwargs.get("room_id")
        return Review.objects.select_related("user", "room").filter(room_id=room_id)

    def perform_create(self, serializer):
        room = get_object_or_404(Room, pk=self.kwargs["room_id"])
        existing = Review.objects.filter(user=self.request.user, room=room).first() # ვამოწმებთ არსებულ შეფასებას
        if existing:
            existing.rating = serializer.validated_data["rating"]
            existing.comment = serializer.validated_data.get("comment", "")
            existing.save()
            serializer.instance = existing
        else:
            serializer.save(user=self.request.user, room=room)