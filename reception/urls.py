from rest_framework.routers import DefaultRouter

from reception.views import DeskAssignmentViewSet, QueueTicketViewSet, ServiceDeskViewSet

router = DefaultRouter()
router.register("desks", ServiceDeskViewSet, basename="reception-desks")
router.register("desk-assignments", DeskAssignmentViewSet, basename="reception-desk-assignments")
router.register("tickets", QueueTicketViewSet, basename="reception-tickets")

urlpatterns = router.urls
