from rest_framework.routers import DefaultRouter

from emergencies.views import (
    EmergencyConsultationViewSet,
    EmergencyTriageViewSet,
    EmergencyVisitViewSet,
    MedicalOrderViewSet,
    PharmacyDispenseViewSet,
)

router = DefaultRouter()
router.register("visits", EmergencyVisitViewSet, basename="emergency-visits")
router.register("triage", EmergencyTriageViewSet, basename="emergency-triage")
router.register("consultations", EmergencyConsultationViewSet, basename="emergency-consultations")
router.register("orders", MedicalOrderViewSet, basename="medical-orders")
router.register("pharmacy-dispenses", PharmacyDispenseViewSet, basename="pharmacy-dispenses")

urlpatterns = router.urls
