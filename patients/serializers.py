from rest_framework import serializers

from patients.models import PATIENT_ALLOWED_TRANSITIONS, Patient


class PatientSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "medical_record_number")

    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}".strip()

    def validate_medical_status(self, value):
        instance = getattr(self, "instance", None)
        if not instance:
            return value
        if value == instance.medical_status:
            return value
        allowed = PATIENT_ALLOWED_TRANSITIONS.get(instance.medical_status, set())
        if value not in allowed:
            raise serializers.ValidationError(
                f"Transicion no permitida de {instance.medical_status} a {value}."
            )
        return value
