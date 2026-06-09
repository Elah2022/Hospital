from rest_framework.routers import DefaultRouter

from staff.views import JobPositionViewSet, MedicalStaffViewSet, SpecialtyViewSet

router = DefaultRouter()
router.register("", MedicalStaffViewSet, basename="staff")
router.register("job-positions", JobPositionViewSet, basename="job-positions")
router.register("specialties", SpecialtyViewSet, basename="specialties")

urlpatterns = router.urls
