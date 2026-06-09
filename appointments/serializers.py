from rest_framework import serializers

from appointments.models import APPOINTMENT_ALLOWED_TRANSITIONS, Appointment, AppointmentRequest, AppointmentStatus


class AppointmentSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    doctor_name = serializers.SerializerMethodField()
    patient_phone = serializers.SerializerMethodField()
    patient_email = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "cancelled_by", "patient_name", "doctor_name", "patient_phone", "patient_email")

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def get_doctor_name(self, obj):
        if not obj.doctor_id or not obj.doctor.user:
            return ""
        return f"Dr. {obj.doctor.user.first_name} {obj.doctor.user.last_name}".strip()

    def get_patient_phone(self, obj):
        if not obj.patient_id:
            return ""
        return obj.patient.phone or ""

    def get_patient_email(self, obj):
        if not obj.patient_id:
            return ""
        return obj.patient.email or ""

    def validate(self, attrs):
        instance = getattr(self, "instance", None)
        start_at = attrs.get("start_at", getattr(instance, "start_at", None))
        end_at = attrs.get("end_at", getattr(instance, "end_at", None))
        doctor = attrs.get("doctor", getattr(instance, "doctor", None))
        status = attrs.get("status", getattr(instance, "status", AppointmentStatus.PENDING))

        if start_at and end_at and start_at >= end_at:
            raise serializers.ValidationError("La hora fin debe ser mayor que la hora inicio.")

        if instance and status != instance.status:
            allowed = APPOINTMENT_ALLOWED_TRANSITIONS.get(instance.status, set())
            if status not in allowed:
                raise serializers.ValidationError(
                    {"status": f"Transicion no permitida de {instance.status} a {status}."}
                )

        active_statuses = [AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED]
        if doctor and start_at and end_at and status in active_statuses:
            conflict = Appointment.objects.filter(
                doctor=doctor,
                status__in=active_statuses,
                start_at__lt=end_at,
                end_at__gt=start_at,
            )
            if instance:
                conflict = conflict.exclude(pk=instance.pk)
            if conflict.exists():
                raise serializers.ValidationError({"start_at": "El medico ya tiene una cita en ese horario."})

        if status == AppointmentStatus.CANCELLED:
            cancellation_reason = attrs.get("cancellation_reason", getattr(instance, "cancellation_reason", ""))
            if not cancellation_reason:
                raise serializers.ValidationError(
                    {"cancellation_reason": "Debes indicar motivo de cancelacion para cancelar la cita."}
                )
        return attrs


class AppointmentRequestSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    doctor_name = serializers.SerializerMethodField()

    class Meta:
        model = AppointmentRequest
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "reviewed_by", "reviewed_at", "created_appointment")

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def get_doctor_name(self, obj):
        if not obj.preferred_doctor_id or not obj.preferred_doctor.user:
            return ""
        return f"Dr. {obj.preferred_doctor.user.first_name} {obj.preferred_doctor.user.last_name}".strip()
