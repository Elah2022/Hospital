from rest_framework.routers import DefaultRouter

from appointments.views import AppointmentRequestViewSet

router = DefaultRouter()
router.register("", AppointmentRequestViewSet, basename="appointment-requests")

urlpatterns = router.urls
