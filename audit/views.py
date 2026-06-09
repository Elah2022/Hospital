from rest_framework import viewsets

from audit.models import AccessLog, ActivityLog
from audit.serializers import AccessLogSerializer, ActivityLogSerializer
from users.permissions import IsAdmin


class ActivityLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ActivityLog.objects.select_related("user").all()
    serializer_class = ActivityLogSerializer
    permission_classes = (IsAdmin,)
    filterset_fields = ("action", "entity_type", "user")
    search_fields = ("action", "entity_type", "user__username")
    ordering_fields = ("created_at",)


class AccessLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AccessLog.objects.select_related("user").all()
    serializer_class = AccessLogSerializer
    permission_classes = (IsAdmin,)
    filterset_fields = ("action", "user", "username")
    search_fields = ("username", "user__username", "ip_address")
    ordering_fields = ("created_at",)
