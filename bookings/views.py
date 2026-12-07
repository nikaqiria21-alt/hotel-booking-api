from datetime import date  # თარიღების პარსინგისთვის (check_in / check_out query პარამეტრები)
from django.core.exceptions import ValidationError as DjangoValidationError  # მოდელის clean()/save() ვალიდაციის შეცდომები
from django.shortcuts import get_object_or_404  # ობიექტის პოვნა ან 404 დაბრუნება
from drf_spectacular.utils import OpenApiParameter, extend_schema  # OpenAPI / Swagger დოკუმენტაციის ანოტაციები
from rest_framework import generics, permissions, serializers, status, viewsets  # DRF views, permissions, serializers, HTTP სტატუსები და viewset-ები
from rest_framework.decorators import action  # ViewSet-ში დამატებითი endpoint-ების (/pay/, /cancel/) დეკორატორი
from rest_framework.response import Response  # DRF JSON პასუხის კლასი
from .chat_events import broadcast_chat_message  # WebSocket ჯგუფში (chat_user_<id>) რეალურ დროში მესიჯის გაგზავნის helper
from .filters import RoomFilter  # ოთახების custom ფილტრი
from .models import Booking, ChatMessage, Hotel, Review, Room  # bookings აპლიკაციის მოდელები
from .permissions import IsAdminOrReadOnly, IsOwnerOrAdmin  # წვდომის უფლებების კლასები
from rest_framework.views import APIView
from .serializers import EmailOrUsernameLoginSerializer
from .serializers import (
    BookingSerializer,
    ChatMessageSerializer,
    HotelSerializer,
    RegisterSerializer,
    ReviewSerializer,
    RoomSerializer,
)


@extend_schema(tags=["Auth"])
class RegisterView(generics.CreateAPIView):
    # ახალი მომხმარებლის რეგისტრაციის endpoint
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]  # რეგისტრაცია ღიაა ყველასთვის


@extend_schema(tags=["Hotels"])
class HotelViewSet(viewsets.ModelViewSet):
    # სასტუმროების სრული CRUD (GET, POST, PUT, PATCH, DELETE)
    queryset = Hotel.objects.all()
    serializer_class = HotelSerializer
    permission_classes = [IsAdminOrReadOnly]  # კითხულობს ყველა, ცვლის/ქმნის/შლის მხოლოდ admin/staff
    filterset_fields = ["city", "has_breakfast", "has_pool", "has_parking", "has_wifi"]  # ზუსტი ფილტრები
    search_fields = ["name", "city", "address", "description"]  # ტექსტური ძებნა მისამართის ჩათვლით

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


@extend_schema(tags=["Rooms"])
class RoomViewSet(viewsets.ModelViewSet):
    # ნომრების CRUD + ფილტრაცია, ძებნა, სორტირება და თავისუფალი თარიღების შემოწმება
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
        # Swagger-ში check_in და check_out query პარამეტრების აღწერისთვის
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        # ვაოპტიმალებთ SQL მოთხოვნებს select_related და prefetch_related-ით
        qs = Room.objects.select_related("hotel").prefetch_related("reviews")

        # არა-ადმინ მომხმარებელს მხოლოდ აქტიური ნომრები უჩანს
        if not (self.request.user.is_authenticated and self.request.user.is_staff):
            qs = qs.filter(is_active=True)

        # თუ მითითებულია check_in და check_out, გამოვრიცხავთ მაგ პერიოდში დაკავებულ ნომრებს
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
                    qs = qs.exclude(id__in=busy_room_ids)
            except ValueError:
                # არასწორი თარიღის ფორმატისას თარიღის ფილტრს უგულებელვყოფთ
                pass

        return qs


@extend_schema(tags=["Bookings"])
class BookingViewSet(viewsets.ModelViewSet):
    # ჯავშნების მართვა: ავტორიზებული მომხმარებელი ხედავს მხოლოდ თავის ჯავშნებს, ადმინი — ყველას
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrAdmin]

    def get_queryset(self):
        # Swagger schema გენერირებისას ან არაავტორიზებული მოთხოვნისას ცარიელ queryset-ს ვაბრუნებთ
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return Booking.objects.none()
        qs = Booking.objects.select_related("room", "room__hotel", "user")
        if self.request.user.is_staff:
            return qs.all()
        return qs.filter(user=self.request.user)

    def perform_create(self, serializer):
        # ჯავშნის ავტორად ყოველთვის იწერება მიმდინარე ავტორიზებული მომხმარებელი
        serializer.save(user=self.request.user)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        # ჯავშნის გაუქმება (/api/bookings/<id>/cancel/)
        booking = self.get_object()
        try:
            booking.cancel()
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(BookingSerializer(booking).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        # ჯავშნის გადახდულად მონიშვნა (/api/bookings/<id>/pay/)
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
    # კონკრეტული ნომრის შეფასებების სია და დამატება/განახლება (/api/rooms/<room_id>/reviews/)
    serializer_class = ReviewSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        room_id = self.kwargs.get("room_id")
        return Review.objects.select_related("user", "room").filter(room_id=room_id)

    def perform_create(self, serializer):
        room = get_object_or_404(Room, pk=self.kwargs["room_id"])
        # თუ მომხმარებელს ამ ნომერზე უკვე აქვს შეფასება, ვაახლებთ, სხვა შემთხვევაში ვქმნით ახალს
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
    # ჩათის შეტყობინებების REST API ViewSet.
    # ჩვეულებრივი მომხმარებელი ხედავს მხოლოდ საკუთარ დიალოგს (user=request.user) და შეუძლია შექმნას (POST).
    # მესიჯების განახლება (PUT/PATCH) და წაშლა (DELETE) შეუძლია მხოლოდ ადმინს (is_staff).
    # ადმინი ხედავს ყველა დიალოგს ან ფილტრავს ?user_id=<id>-ით.

    serializer_class = ChatMessageSerializer
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_permissions(self):
        # შეტყობინების განახლება და წაშლა ნებადართულია მხოლოდ staff/admin-ისთვის
        if self.action in ("update", "partial_update", "destroy"):
            return [permissions.IsAuthenticated(), permissions.IsAdminUser()]
        # წაკითხვა და ახალი შეტყობინების შექმნა — ნებისმიერ ავტორიზებულ იუზერს (queryset მაინც ზღუდავს საკუთარზე)
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return ChatMessage.objects.none()

        user = self.request.user
        qs = ChatMessage.objects.select_related("user", "sender").order_by("created_at", "id")

        if user.is_staff:
            # ადმინს შეუძლია გაფილტროს კონკრეტული მომხმარებლის დიალოგი: GET /api/chat/?user_id=5
            target_user_id = self.request.query_params.get("user_id")
            if target_user_id:
                qs = qs.filter(user_id=target_user_id)
            return qs

        # ჩვეულებრივი მომხმარებელი ხედავს მხოლოდ საკუთარ ჩათს (სხვის მესიჯებს ვერ ხედავს)
        return qs.filter(user=user)

    def perform_create(self, serializer):
        request_user = self.request.user

        # ადმინმა უნდა მიუთითოს 'user' (ვისთანაც მიდის დიალოგი), ხოლო ჩვეულებრივ იუზერზე
        # დიალოგის მფლობელად ავტომატურად თავად request_user იწერება.
        if request_user.is_staff:
            target_user = serializer.validated_data.get("user")
            if target_user is None:
                raise serializers.ValidationError(
                    {"user": "Admin must specify 'user' ID when sending a message."}
                )
            message = serializer.save(sender=request_user, user=target_user)
        else:
            message = serializer.save(sender=request_user, user=request_user)

        # ბაზაში შენახვისთანავე ვაგზავნით real-time event-ს WebSocket ჯგუფში (chat_user_<user_id>),
        # რომ მომხმარებელმა GET /api/chat/-ის გარეშე მიიღოს შეტყობინება.
        broadcast_chat_message(
            ChatMessage.objects.select_related("sender").get(pk=message.pk)
        )
@extend_schema(tags=["auth"])
class LoginView(APIView):
    # Login endpoint ყველასთვის ხელმისაწვდომია (`AllowAny`)
    permission_classes = [permissions.AllowAny]
    serializer_class = EmailOrUsernameLoginSerializer

    def post(self, request):
        # ვალიდაციას ვუკეთებთ შემოსულ მონაცემებს (`username`, `email`, `password`)
        serializer = self.serializer_class(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        # ვაბრუნებთ SimpleJWT-ის `refresh` და `access` ტოკენებს (`200 OK`)
        return Response(serializer.validated_data, status=status.HTTP_200_OK)