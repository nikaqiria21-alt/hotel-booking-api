from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    BookingViewSet,
    ChatMessageViewSet,
    GoogleLoginView,
    HotelViewSet,
    LoginView,
    RegisterView,
    RoomReviewListCreateView,
    RoomViewSet,
)

router = DefaultRouter()
router.register("hotels", HotelViewSet, basename="hotel")  # /api/hotels/ და /api/hotels/{id}/
router.register("rooms", RoomViewSet, basename="room")  # /api/rooms/ და /api/rooms/{id}/
router.register("bookings", BookingViewSet, basename="booking")  # /api/bookings/ და /api/bookings/{id}/
router.register(r"chat", ChatMessageViewSet, basename="chat")

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="register"),  # მომხმარებლის რეგისტრაცია
    path("auth/login/", LoginView.as_view(), name="login"),  # დალოგინება username-ით ან email-ით (SimpleJWT)
    path("auth/google/", GoogleLoginView.as_view(), name="google-login"),  # დალოგინება Google ID token-ით (SimpleJWT)
    path("auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),  # access ტოკენის განახლება
    path("rooms/<int:room_id>/reviews/", RoomReviewListCreateView.as_view(), name="room-reviews"),  # ნომრის შეფასებები
    path("", include(router.urls)),
]