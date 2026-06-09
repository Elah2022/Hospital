from rest_framework import serializers

from episodes.models import CareEpisode


class CareEpisodeSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    department_name = serializers.CharField(source="department.name", read_only=True)
    episode_type_label = serializers.CharField(source="get_episode_type_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    source_ticket_label = serializers.CharField(source="source_ticket.ticket_label", read_only=True)

    class Meta:
        model = CareEpisode
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "patient_name", "department_name")

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()
