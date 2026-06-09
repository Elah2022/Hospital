from rest_framework import serializers

from reception.models import DeskAssignment, QueueTicket, ServiceDesk


class ServiceDeskSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceDesk
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")


class DeskAssignmentSerializer(serializers.ModelSerializer):
    desk_code = serializers.CharField(source="desk.code", read_only=True)
    staff_name = serializers.SerializerMethodField()

    class Meta:
        model = DeskAssignment
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")

    def get_staff_name(self, obj):
        if not obj.staff_id:
            return ""
        return f"{obj.staff.first_name} {obj.staff.last_name}".strip()


class QueueTicketSerializer(serializers.ModelSerializer):
    ticket_label = serializers.CharField(read_only=True)
    patient_name = serializers.SerializerMethodField()
    desk_code = serializers.SerializerMethodField()
    admission_type_label = serializers.CharField(source="get_admission_type_display", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = QueueTicket
        fields = "__all__"
        read_only_fields = (
            "created_at",
            "updated_at",
            "ticket_label",
            "called_at",
            "started_at",
            "closed_at",
        )
        extra_kwargs = {
            "patient": {"required": False, "allow_null": True},
        }

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def get_desk_code(self, obj):
        return obj.desk.code if obj.desk_id else ""
