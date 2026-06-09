from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from audit.services import log_activity
from episodes.models import CareEpisode, EpisodeStatus
from episodes.serializers import CareEpisodeSerializer
from users.permissions import IsAdmin, IsAdminDoctorOrReception


class CareEpisodeViewSet(viewsets.ModelViewSet):
    queryset = CareEpisode.objects.select_related("patient", "department").all()
    serializer_class = CareEpisodeSerializer
    filterset_fields = ("patient", "department", "status", "episode_type")
    search_fields = ("patient__first_name", "patient__last_name", "reason")
    ordering_fields = ("started_at", "created_at")

    def get_permissions(self):
        if self.action in ("destroy",):
            return [IsAdmin()]
        return [IsAdminDoctorOrReception()]

    def perform_create(self, serializer):
        instance = serializer.save(created_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_EPISODE",
            entity_type="CareEpisode",
            entity_id=instance.id,
            details={"episode_type": instance.episode_type, "department_id": instance.department_id},
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_EPISODE",
            entity_type="CareEpisode",
            entity_id=instance.id,
            details={"status": instance.status},
            request=self.request,
        )

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        episode = self.get_object()
        episode.status = EpisodeStatus.IN_PROGRESS
        episode.save()
        return Response(self.get_serializer(episode).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        episode = self.get_object()
        episode.status = EpisodeStatus.COMPLETED
        episode.save()
        return Response(self.get_serializer(episode).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        episode = self.get_object()
        episode.status = EpisodeStatus.CANCELLED
        episode.save()
        return Response(self.get_serializer(episode).data)
