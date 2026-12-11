from datetime import date

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from drf_spectacular.utils import OpenApiParameter, extend_schema
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from rest_framework import generics, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .chat_events import broadcast_chat_message
from .filters import RoomFilter
from .models import (
    Booking,
    ChatMessage,
    Hotel,
    HotelImage,
    Review,
    Room,
    RoomAvailability,
    RoomImage,
)
from .permissions import IsAdminOrReadOnly, IsOwnerOrAdmin
from .serializers import (
    AvailableRoomSerializer,
    BookingSerializer,
    ChatMessageSerializer,
    EmailOrUsernameLoginSerializer,
    GoogleLoginSerializer,
    HotelImageSerializer,
    HotelSerializer,
    RegisterSerializer,
    ReviewSerializer,
    RoomImageSerializer,
    RoomSerializer,
)

User = get_user_model()


@extend_schema(tags=["Auth"])
class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


@extend_schema(tags=["Auth"], request=EmailOrUsernameLoginSerializer)
class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = EmailOrUsernameLoginSerializer

    def post(self, request):
        serializer = self.serializer_class(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data, status=status.HTTP_200_OK)


@extend_schema(tags=["Auth"], request=GoogleLoginSerializer)
class GoogleLoginView(APIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = GoogleLoginSerializer

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_token = serializer.validated_data["id_token"]

        client_id = getattr(settings, "GOOGLE_CLIENT_ID", "").strip()
        if not client_id:
            return Response(
                {"detail": "GOOGLE_CLIENT_ID is not configured on the server."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        try:
            idinfo = google_id_token.verify_oauth2_token(
                raw_token,
                google_requests.Request(),
                client_id,
            )
        except Exception:
            return Response(
                {"detail": "Invalid or expired Google token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = (idinfo.get("email") or "").strip().lower()
        email_verified = bool(idinfo.get("email_verified", False))

        if not email or not email_verified:
            return Response(
                {"detail": "Google account email is not verified."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            base_username = slugify(email.split("@")[0]) or "google_user"
            username = base_username
            counter = 1
            while User.objects.filter(**{User.USERNAME_FIELD: username}).exists():
                username = f"{base_username}_{counter}"
                counter += 1

            create_kwargs = {
                User.USERNAME_FIELD: username,
                "email": email,
            }
            user = User.objects.create_user(**create_kwargs)
            user.set_unusable_password()
            user.save()

        if not user.is_active:
            return Response(
                {"detail": "User account is disabled."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Hotels"])
class HotelViewSet(viewsets.ModelViewSet):
    queryset = Hotel.objects.prefetch_related("images").all()
    serializer_class = HotelSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["city", "has_breakfast", "has_pool", "has_parking", "has_wifi"]
    search_fields = ["name", "city", "address", "description"]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "lang",
                str,
                description="Target language code for hotel description translation (e.g. ka, en, ru)",
            )
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "lang",
                str,
                description="Target language code for hotel description translation (e.g. ka, en, ru)",
            )
        ]
    )
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)

    @extend_schema(
        request=HotelImageSerializer,
        responses={201: HotelImageSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        permission_classes=[permissions.IsAdminUser],
        parser_classes=[MultiPartParser, FormParser],
        url_path="images",
    )
    def upload_image(self, request, pk=None):
        hotel = self.get_object()
        serializer = HotelImageSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save(hotel=hotel)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=["delete"],
        permission_classes=[permissions.IsAdminUser],
        url_path=r"images/(?P<image_id>\d+)",
    )
    def delete_image(self, request, pk=None, image_id=None):
        hotel = self.get_object()
        img = get_object_or_404(HotelImage, pk=image_id, hotel=hotel)
        img.image.delete(save=False)
        img.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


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
        qs = Room.objects.select_related("hotel").prefetch_related(
            "reviews", "images", "hotel__images", "availabilities"
        )

        if not (self.request.user.is_authenticated and self.request.user.is_staff):
            qs = qs.filter(is_active=True)

        check_in_str = self.request.query_params.get("check_in")
        check_out_str = self.request.query_params.get("check_out")
        if check_in_str and check_out_str:
            try:
                check_in = date.fromisoformat(check_in_str)
                check_out = date.fromisoformat(check_out_str)
                if check_out > check_in:
                    open_room_ids = RoomAvailability.objects.filter(
                        available_from__lte=check_in,
                        available_to__gte=check_out,
                    ).values_list("room_id", flat=True)

                    busy_room_ids = Booking.objects.filter(
                        status__in=[
                            Booking.Status.PENDING,
                            Booking.Status.CONFIRMED,
                            Booking.Status.PAID,
                        ],
                        check_in__lt=check_out,
                        check_out__gt=check_in,
                    ).values_list("room_id", flat=True)

                    qs = qs.filter(id__in=open_room_ids).exclude(id__in=busy_room_ids)
            except ValueError:
                pass

        return qs

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "check_in",
                date,
                required=False,
                description="Optional check-in date (YYYY-MM-DD), e.g. 2026-12-12",
            ),
            OpenApiParameter(
                "check_out",
                date,
                required=False,
                description="Optional check-out date (YYYY-MM-DD), e.g. 2026-12-20",
            ),
            OpenApiParameter(
                "city",
                str,
                required=False,
                description="Optional hotel city filter",
            ),
            OpenApiParameter(
                "guests",
                int,
                required=False,
                description="Optional minimum room capacity",
            ),
        ],
        responses={200: AvailableRoomSerializer(many=True)},
    )
    @action(detail=False, methods=["get"], url_path="available")
    def available(self, request):
        check_in_str = request.query_params.get("check_in")
        check_out_str = request.query_params.get("check_out")

        check_in = None
        check_out = None

        if check_in_str or check_out_str:
            if not check_in_str or not check_out_str:
                return Response(
                    {"detail": "Provide both 'check_in' and 'check_out' (YYYY-MM-DD), or neither."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                check_in = date.fromisoformat(check_in_str)
                check_out = date.fromisoformat(check_out_str)
            except ValueError:
                return Response(
                    {"detail": "Invalid date format. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if check_out <= check_in:
                return Response(
                    {"detail": "'check_out' must be after 'check_in'."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        queryset = (
            Room.objects.select_related("hotel")
            .prefetch_related("reviews", "images", "hotel__images", "availabilities")
            .filter(is_active=True)
        )

        if check_in and check_out:
            open_room_ids = RoomAvailability.objects.filter(
                available_from__lte=check_in,
                available_to__gte=check_out,
            ).values_list("room_id", flat=True)

            busy_room_ids = Booking.objects.filter(
                status__in=[
                    Booking.Status.PENDING,
                    Booking.Status.CONFIRMED,
                    Booking.Status.PAID,
                ],
                check_in__lt=check_out,
                check_out__gt=check_in,
            ).values_list("room_id", flat=True)

            queryset = queryset.filter(id__in=open_room_ids).exclude(id__in=busy_room_ids)
        else:
            queryset = queryset.filter(availabilities__isnull=False).distinct()

        city = (request.query_params.get("city") or "").strip()
        if city:
            queryset = queryset.filter(hotel__city__icontains=city)

        guests_str = request.query_params.get("guests")
        if guests_str:
            try:
                guests = int(guests_str)
                queryset = queryset.filter(capacity__gte=guests)
            except ValueError:
                return Response(
                    {"detail": "'guests' must be a valid integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        page = self.paginate_queryset(queryset)
        serializer_context = {
            "request": request,
            "check_in": check_in,
            "check_out": check_out,
        }

        if page is not None:
            serializer = AvailableRoomSerializer(page, many=True, context=serializer_context)
            return self.get_paginated_response(serializer.data)

        serializer = AvailableRoomSerializer(queryset, many=True, context=serializer_context)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        request=RoomImageSerializer,
        responses={201: RoomImageSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        permission_classes=[permissions.IsAdminUser],
        parser_classes=[MultiPartParser, FormParser],
        url_path="images",
    )
    def upload_image(self, request, pk=None):
        room = self.get_object()
        serializer = RoomImageSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save(room=room)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=["delete"],
        permission_classes=[permissions.IsAdminUser],
        url_path=r"images/(?P<image_id>\d+)",
    )
    def delete_image(self, request, pk=None, image_id=None):
        room = self.get_object()
        img = get_object_or_404(RoomImage, pk=image_id, room=room)
        img.image.delete(save=False)
        img.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["Bookings"])
class BookingViewSet(viewsets.ModelViewSet):
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrAdmin]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return Booking.objects.none()
        qs = (
            Booking.objects.select_related("room", "room__hotel", "user")
            .prefetch_related("room__images", "room__hotel__images")
        )
        if self.request.user.is_staff:
            return qs.all()
        return qs.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = self.get_object()
        try:
            booking.cancel()
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(BookingSerializer(booking, context={"request": request}).data, status=status.HTTP_200_OK)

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
                "booking": BookingSerializer(booking, context={"request": request}).data,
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
        existing = Review.objects.filter(user=self.request.user, room=room).first()
        if existing:
            existing.rating = serializer.validated_data["rating"]
            existing.comment = serializer.validated_data.get("comment", existing.comment)
            existing.save()
            serializer.instance = existing
        else:
            serializer.save(user=self.request.user, room=room)


@extend_schema(tags=["Chat"])
class ChatMessageViewSet(viewsets.ModelViewSet):
    serializer_class = ChatMessageSerializer
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    ##def get_permissions(self):
      #  if self.action in ("update", "partial_update", "destroy"):
      #      return [permissions.IsAuthenticated(), permissions.IsAdminUser()]
       # return [permissions.IsAuthenticated()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return ChatMessage.objects.none()

        user = self.request.user
        qs = ChatMessage.objects.select_related("user", "sender").order_by("created_at", "id")

        if user.is_staff:
            target_user_id = self.request.query_params.get("user_id")
            if target_user_id:
                qs = qs.filter(user_id=target_user_id)
            return qs

        return qs.filter(user=user)

    def perform_create(self, serializer):
        request_user = self.request.user

        if request_user.is_staff:
            target_user = serializer.validated_data.get("user")
            if target_user is None:
                raise serializers.ValidationError(
                    {"user": "Admin must specify 'user' ID when sending a message."}
                )
            message = serializer.save(sender=request_user, user=target_user)
        else:
            message = serializer.save(sender=request_user, user=request_user)

        broadcast_chat_message(
            ChatMessage.objects.select_related("sender").get(pk=message.pk)
        )