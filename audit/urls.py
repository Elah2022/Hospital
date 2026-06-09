from rest_framework.routers import DefaultRouter

from audit.views import AccessLogViewSet, ActivityLogViewSet

router = DefaultRouter()
router.register("activity", ActivityLogViewSet, basename="audit-activity")
router.register("access", AccessLogViewSet, basename="audit-access")

urlpatterns = router.urls
