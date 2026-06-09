from rest_framework.routers import DefaultRouter

from reports.views import ReportsViewSet

router = DefaultRouter()
router.register("", ReportsViewSet, basename="reports")

urlpatterns = router.urls
