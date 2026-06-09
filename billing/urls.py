from rest_framework.routers import DefaultRouter

from billing.views import InvoiceViewSet, InsurerViewSet, ChargeViewSet

router = DefaultRouter()
router.register("invoices", InvoiceViewSet, basename="billing-invoices")
router.register("insurers", InsurerViewSet, basename="billing-insurers")
router.register("charges", ChargeViewSet, basename="billing-charges")

urlpatterns = router.urls
