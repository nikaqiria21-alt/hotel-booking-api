# bookings/urls.py
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BookingViewSet,
    HotelViewSet,
    RegisterView,
    RoomReviewListCreateView,
    RoomViewSet,
)

router = DefaultRouter()
router.register("hotels", HotelViewSet, basename="hotel")
router.register("rooms", RoomViewSet, basename="room")
router.register("bookings", BookingViewSet, basename="booking")

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="register"),
    path("rooms/<int:room_id>/reviews/", RoomReviewListCreateView.as_view(), name="room-reviews"),
    path("", include(router.urls)),
]