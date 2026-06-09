from django.utils import timezone
from rest_framework import serializers

from emergencies.models import (
    EmergencyConsultation,
    EmergencyTriage,
    EmergencyVisit,
    EmergencyVisitStatus,
    MedicalOrder,
    MedicalOrderMedication,
    MedicalOrderStatus,
    MedicalOrderType,
    PharmacyDispense,
)
from records.models import PatientAllergy


class EmergencyVisitSerializer(serializers.ModelSerializer):
    allergy_alerts = serializers.SerializerMethodField()
    patient_name = serializers.SerializerMethodField()
    unit_name = serializers.CharField(source="unit.name", read_only=True)

    class Meta:
        model = EmergencyVisit
        fields = "__all__"
        read_only_fields = (
            "created_at",
            "updated_at",
            "registered_by",
            "closed_at",
            "allergy_alerts",
            "patient_name",
            "unit_name",
        )

    ACTIVE_STATUSES = [
        EmergencyVisitStatus.REGISTERED,
        EmergencyVisitStatus.WAITING,
        EmergencyVisitStatus.CALLED,
        EmergencyVisitStatus.IN_CONSULTATION,
        EmergencyVisitStatus.PENDING_PHARMACY,
    ]

    def validate(self, attrs):
        # Prevent the IntegrityError from the unique-active-visit constraint:
        # validate here and return a clean 400 JSON error instead of a 500.
        patient = attrs.get("patient") or getattr(self.instance, "patient", None)
        status = attrs.get("status")
        if status is None:
            # On create the view sets REGISTERED; treat create as an active visit
            status = getattr(self.instance, "status", None) or EmergencyVisitStatus.REGISTERED
        if patient and status in self.ACTIVE_STATUSES:
            existing = EmergencyVisit.objects.filter(
                patient=patient, status__in=self.ACTIVE_STATUSES
            )
            if self.instance is not None:
                existing = existing.exclude(pk=self.instance.pk)
            existing_visit = existing.select_related("department").first()
            if existing_visit:
                dept = existing_visit.department.name if existing_visit.department_id else "emergencias"
                raise serializers.ValidationError({
                    "patient": (
                        f"Este paciente ya tiene una visita de emergencias activa en "
                        f"{dept} (estado: {existing_visit.get_status_display()}). "
                        f"Debe completarse o darse de alta antes de registrar una nueva."
                    )
                })
        return attrs

    def get_allergy_alerts(self, obj):
        return list(
            PatientAllergy.objects.filter(patient=obj.patient, is_active=True).values(
                "allergen", "reaction", "severity"
            )
        )

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()


class EmergencyTriageSerializer(serializers.ModelSerializer):
    # Write-only fields to update the visit
    unit_id = serializers.IntegerField(write_only=True, required=False, allow_null=True)
    attending_doctor_id = serializers.IntegerField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = EmergencyTriage
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "recorded_by")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Add extra fields that aren't on the model
        self.fields['unit_id'] = serializers.IntegerField(write_only=True, required=False, allow_null=True)
        self.fields['attending_doctor_id'] = serializers.IntegerField(write_only=True, required=False, allow_null=True)

    def validate(self, attrs):
        # When registering a triage, the patient cannot be left without a place
        # (unit) nor without a responsible doctor.
        if self.instance is None:
            if not attrs.get('unit_id'):
                raise serializers.ValidationError({
                    "unit_id": "Debe asignar un consultorio/sala (lugar donde estara el paciente)."
                })
            if not attrs.get('attending_doctor_id'):
                raise serializers.ValidationError({
                    "attending_doctor_id": "Debe asignar un doctor responsable del paciente."
                })
        return attrs

    def create(self, validated_data):
        # These are handled by the view (perform_create); they are not model fields.
        validated_data.pop('unit_id', None)
        validated_data.pop('attending_doctor_id', None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop('unit_id', None)
        validated_data.pop('attending_doctor_id', None)
        return super().update(instance, validated_data)


class EmergencyConsultationSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()

    class Meta:
        model = EmergencyConsultation
        fields = "__all__"
        read_only_fields = ("created_at", "patient_name")

    def get_patient_name(self, obj):
        if not obj.visit_id or not obj.visit.patient_id:
            return ""
        return f"{obj.visit.patient.first_name} {obj.visit.patient.last_name}".strip()


class MedicalOrderMedicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalOrderMedication
        fields = ("id", "medication_name", "dose", "frequency", "duration", "quantity", "comments")


class MedicalOrderSerializer(serializers.ModelSerializer):
    medications = MedicalOrderMedicationSerializer(many=True, required=False)
    patient_name = serializers.SerializerMethodField()

    class Meta:
        model = MedicalOrder
        fields = "__all__"
        read_only_fields = ("code", "status", "delivered_at", "delivered_by", "created_at", "updated_at", "patient_name")

    def validate(self, attrs):
        order_type = attrs.get("order_type", getattr(self.instance, "order_type", None))
        visit = attrs.get("visit", getattr(self.instance, "visit", None))
        patient = attrs.get("patient", getattr(self.instance, "patient", None))
        expires_at = attrs.get("expires_at", getattr(self.instance, "expires_at", None))
        medications = self.initial_data.get("medications")

        if visit and patient and visit.patient_id != patient.id:
            raise serializers.ValidationError({"patient": "La orden debe usar el paciente de la visita."})

        if order_type == MedicalOrderType.MEDICATION and (not medications or len(medications) == 0):
            raise serializers.ValidationError({"medications": "La orden de medicamento requiere items de medicamentos."})

        if order_type != MedicalOrderType.MEDICATION and medications:
            raise serializers.ValidationError({"medications": "Solo las ordenes MEDICATION aceptan medicamentos."})

        if expires_at and expires_at <= timezone.now():
            raise serializers.ValidationError({"expires_at": "La fecha de vencimiento debe estar en el futuro."})
        return attrs

    def create(self, validated_data):
        medications = validated_data.pop("medications", [])
        order = super().create(validated_data)
        for medication in medications:
            MedicalOrderMedication.objects.create(medical_order=order, **medication)
        return order

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def update(self, instance, validated_data):
        medications = validated_data.pop("medications", None)
        order = super().update(instance, validated_data)
        if medications is not None:
            if order.status != MedicalOrderStatus.PENDING:
                raise serializers.ValidationError("Solo se pueden editar medicamentos mientras la orden esta pendiente.")
            order.medications.all().delete()
            for medication in medications:
                MedicalOrderMedication.objects.create(medical_order=order, **medication)
        return order


class PharmacyDispenseSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()

    class Meta:
        model = PharmacyDispense
        fields = "__all__"
        read_only_fields = ("dispensed_at", "patient_name")

    def get_patient_name(self, obj):
        if not obj.medical_order_id or not obj.medical_order.patient_id:
            return ""
        patient = obj.medical_order.patient
        return f"{patient.first_name} {patient.last_name}".strip()
