from rest_framework.routers import DefaultRouter

from episodes.views import CareEpisodeViewSet

router = DefaultRouter()
router.register("episodes", CareEpisodeViewSet, basename="episodes")

urlpatterns = router.urls
