from django.urls import include, path
from rest_framework.routers import DefaultRouter

from rooms.views import RoomViewSet, RoomAllotmentViewSet, FloorShiftViewSet, ShiftNurseAssignmentViewSet

router = DefaultRouter()
router.register(r"rooms", RoomViewSet, basename="room")
router.register(r"allotments", RoomAllotmentViewSet, basename="allotment")
router.register(r"floor-shifts", FloorShiftViewSet, basename="floor-shift")
router.register(r"nurse-assignments", ShiftNurseAssignmentViewSet, basename="nurse-assignment")

urlpatterns = [
    path("", include(router.urls)),
]
