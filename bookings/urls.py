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
router.register("hotels", HotelViewSet, basename="hotel")
router.register("rooms", RoomViewSet, basename="room")
router.register("bookings", BookingViewSet, basename="booking")
router.register("chat", ChatMessageViewSet, basename="chat")

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="register"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/google/", GoogleLoginView.as_view(), name="google-login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("rooms/<int:room_id>/reviews/", RoomReviewListCreateView.as_view(), name="room-reviews"),
    path("", include(router.urls)),
]