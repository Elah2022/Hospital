from rest_framework import serializers

from records.models import IoTDevice, MedicalRecord, PatientAllergy, VitalSigns
from staff.models import StaffType


class MedicalRecordSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()

    class Meta:
        model = MedicalRecord
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "created_by", "patient_name")

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def validate(self, attrs):
        appointment = attrs.get("appointment", getattr(self.instance, "appointment", None))
        patient = attrs.get("patient", getattr(self.instance, "patient", None))
        doctor = attrs.get("doctor", getattr(self.instance, "doctor", None))

        if doctor and doctor.staff_type != StaffType.DOCTOR:
            raise serializers.ValidationError({"doctor": "El historial medico debe estar asociado a un medico."})
        if appointment and patient and appointment.patient_id != patient.id:
            raise serializers.ValidationError({"patient": "El paciente no coincide con la cita."})
        if appointment and doctor and appointment.doctor_id != doctor.id:
            raise serializers.ValidationError({"doctor": "El medico no coincide con la cita."})
        return attrs


class PatientAllergySerializer(serializers.ModelSerializer):
    class Meta:
        model = PatientAllergy
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "noted_by")


class IoTDeviceSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    device_type_display = serializers.CharField(source="get_device_type_display", read_only=True)

    class Meta:
        model = IoTDevice
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "last_reading_at", "last_heartbeat")

    def get_patient_name(self, obj):
        if not obj.assigned_patient:
            return None
        return f"{obj.assigned_patient.first_name} {obj.assigned_patient.last_name}".strip()


class VitalSignsSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    recorded_by_name = serializers.SerializerMethodField()
    blood_pressure = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    data_source_display = serializers.CharField(source="get_data_source_display", read_only=True)

    class Meta:
        model = VitalSigns
        fields = "__all__"
        read_only_fields = ("recorded_at", "updated_at", "status", "recorded_by")

    def get_patient_name(self, obj):
        if not obj.patient:
            return None
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def get_recorded_by_name(self, obj):
        if not obj.recorded_by:
            return None
        return f"{obj.recorded_by.first_name} {obj.recorded_by.last_name}".strip()

    def get_blood_pressure(self, obj):
        return obj.blood_pressure_display


class IoTReadingSerializer(serializers.Serializer):
    """Serializer para recibir lecturas de sensores IoT."""
    device_id = serializers.CharField(max_length=50)
    patient_id = serializers.IntegerField(required=False, allow_null=True)

    # MAX30102 readings
    heart_rate = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=300)
    spo2 = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=100)
    signal_quality = serializers.CharField(required=False, allow_blank=True, max_length=20)

    # AD8232 ECG readings
    ecg_data = serializers.ListField(child=serializers.IntegerField(), required=False, allow_null=True)
    ecg_status = serializers.CharField(required=False, allow_blank=True, max_length=50)

    # Device metadata
    timestamp = serializers.DateTimeField(required=False, allow_null=True)
    battery_level = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=100)
