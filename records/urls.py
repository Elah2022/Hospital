from django.urls import include, path
from rest_framework.routers import DefaultRouter

from records.views import (
    IoTDeviceViewSet,
    MedicalRecordViewSet,
    PatientAllergyViewSet,
    VitalSignsViewSet,
    iot_reading,
    patient_realtime_vitals,
)

router = DefaultRouter()
router.register("vitals", VitalSignsViewSet, basename="vitals")
router.register("iot-devices", IoTDeviceViewSet, basename="iot-devices")
router.register("", MedicalRecordViewSet, basename="records")

allergy_list = PatientAllergyViewSet.as_view({"get": "list", "post": "create"})
allergy_detail = PatientAllergyViewSet.as_view(
    {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
)

urlpatterns = [
    path("allergies/", allergy_list, name="allergy-list"),
    path("allergies/<int:pk>/", allergy_detail, name="allergy-detail"),
    path("iot/reading/", iot_reading, name="iot-reading"),
    path("iot/realtime/<int:patient_id>/", patient_realtime_vitals, name="patient-realtime-vitals"),
    path("", include(router.urls)),
]
