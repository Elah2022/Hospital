from django.urls import include, path
from rest_framework.routers import DefaultRouter

from appointments.views import AppointmentRequestViewSet, AppointmentViewSet

router = DefaultRouter()
router.register("", AppointmentViewSet, basename="appointments")

request_router = DefaultRouter()
request_router.register("", AppointmentRequestViewSet, basename="appointment-requests")

urlpatterns = router.urls
