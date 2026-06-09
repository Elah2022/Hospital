import secrets
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from departments.models import DepartmentCareModel
from staff.models import StaffType


def generate_order_code() -> str:
    return secrets.token_hex(8).upper()


def default_order_expiry():
    return timezone.now() + timedelta(hours=12)


class EmergencyVisitStatus(models.TextChoices):
    REGISTERED = "REGISTERED", "Registrado"
    WAITING = "WAITING", "En espera"
    CALLED = "CALLED", "Llamado"
    IN_CONSULTATION = "IN_CONSULTATION", "En consulta"
    PENDING_PHARMACY = "PENDING_PHARMACY", "Pendiente farmacia"
    DISCHARGED = "DISCHARGED", "Alta"
    REFERRED = "REFERRED", "Remitido"


EMERGENCY_VISIT_ALLOWED_TRANSITIONS = {
    EmergencyVisitStatus.REGISTERED: {EmergencyVisitStatus.WAITING, EmergencyVisitStatus.IN_CONSULTATION},
    EmergencyVisitStatus.WAITING: {EmergencyVisitStatus.CALLED, EmergencyVisitStatus.IN_CONSULTATION},
    EmergencyVisitStatus.CALLED: {EmergencyVisitStatus.WAITING, EmergencyVisitStatus.IN_CONSULTATION},
    EmergencyVisitStatus.IN_CONSULTATION: {
        EmergencyVisitStatus.WAITING,
        EmergencyVisitStatus.PENDING_PHARMACY,
        EmergencyVisitStatus.DISCHARGED,
        EmergencyVisitStatus.REFERRED,
    },
    EmergencyVisitStatus.PENDING_PHARMACY: {EmergencyVisitStatus.DISCHARGED, EmergencyVisitStatus.REFERRED},
    EmergencyVisitStatus.DISCHARGED: set(),
    EmergencyVisitStatus.REFERRED: set(),
}


class MedicalOrderType(models.TextChoices):
    MEDICATION = "MEDICATION", "Medicamento"
    REFERRAL = "REFERRAL", "Remision"
    DISCHARGE = "DISCHARGE", "Alta"


class MedicalOrderStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    DELIVERED = "DELIVERED", "Entregado"
    EXPIRED = "EXPIRED", "Vencido"
    CANCELLED = "CANCELLED", "Cancelado"


class EmergencyVisit(models.Model):
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="emergency_visits")
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="emergency_visits")
    unit = models.ForeignKey(
        "departments.DepartmentUnit",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="emergency_visits",
    )
    reason_for_visit = models.TextField()
    arrival_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=30, choices=EmergencyVisitStatus.choices, default=EmergencyVisitStatus.REGISTERED)
    registered_by = models.ForeignKey("users.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="registered_visits")
    attending_doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="emergency_attendances",
        limit_choices_to={"staff_type": StaffType.DOCTOR},
    )
    referral_department = models.ForeignKey(
        "departments.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="referred_emergency_visits",
    )
    discharge_notes = models.TextField(blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("arrival_at",)
        indexes = [
            models.Index(fields=["department", "status"]),
            models.Index(fields=["arrival_at"]),
            models.Index(fields=["patient", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["patient"],
                condition=models.Q(status__in=[
                    EmergencyVisitStatus.REGISTERED,
                    EmergencyVisitStatus.WAITING,
                    EmergencyVisitStatus.CALLED,
                    EmergencyVisitStatus.IN_CONSULTATION,
                    EmergencyVisitStatus.PENDING_PHARMACY,
                ]),
                name="unique_active_emergency_visit_per_patient",
            )
        ]

    def clean(self):
        if self.department.care_model != DepartmentCareModel.ACUTE_CARE:
            raise ValidationError({"department": "Las visitas de emergencias deben asignarse a departamentos de atencion aguda."})
        if self.unit and self.unit.department_id != self.department_id:
            raise ValidationError({"unit": "La unidad debe pertenecer al mismo departamento."})

        if self.status == EmergencyVisitStatus.REFERRED and not self.referral_department:
            raise ValidationError({"referral_department": "Debes indicar el departamento de remision."})

        if self.status in (EmergencyVisitStatus.DISCHARGED, EmergencyVisitStatus.REFERRED) and not self.closed_at:
            self.closed_at = timezone.now()

        if self.pk:
            previous = EmergencyVisit.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if previous and previous != self.status:
                allowed = EMERGENCY_VISIT_ALLOWED_TRANSITIONS.get(previous, set())
                if self.status not in allowed:
                    raise ValidationError({"status": f"Transicion no permitida de {previous} a {self.status}."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Emergencia #{self.id} - {self.patient} - {self.status}"


class EmergencyTriage(models.Model):
    visit = models.OneToOneField(EmergencyVisit, on_delete=models.CASCADE, related_name="triage")
    recorded_by = models.ForeignKey("users.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="triage_records")
    triage_level = models.PositiveSmallIntegerField()
    blood_pressure = models.CharField(max_length=20, blank=True)
    heart_rate = models.PositiveSmallIntegerField(null=True, blank=True)
    respiratory_rate = models.PositiveSmallIntegerField(null=True, blank=True)
    temperature = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    oxygen_saturation = models.PositiveSmallIntegerField(null=True, blank=True)
    observations = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["triage_level"]), models.Index(fields=["created_at"])]

    def clean(self):
        if self.triage_level < 1 or self.triage_level > 5:
            raise ValidationError({"triage_level": "El nivel de triage debe estar entre 1 y 5."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Triage visita {self.visit_id} - nivel {self.triage_level}"


class EmergencyConsultation(models.Model):
    visit = models.ForeignKey(EmergencyVisit, on_delete=models.CASCADE, related_name="consultations")
    doctor = models.ForeignKey("staff.MedicalStaff", on_delete=models.PROTECT, related_name="emergency_consultations")
    preliminary_diagnosis = models.TextField()
    medical_conduct = models.TextField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["visit", "created_at"]), models.Index(fields=["doctor", "created_at"])]

    def clean(self):
        if self.doctor.staff_type != StaffType.DOCTOR:
            raise ValidationError({"doctor": "La consulta de emergencias debe ser registrada por un medico."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Consulta emergencia #{self.id} - visita {self.visit_id}"


class MedicalOrder(models.Model):
    visit = models.ForeignKey(EmergencyVisit, on_delete=models.CASCADE, related_name="medical_orders")
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="medical_orders")
    prescribed_by = models.ForeignKey("staff.MedicalStaff", on_delete=models.PROTECT, related_name="prescribed_medical_orders")
    order_type = models.CharField(max_length=20, choices=MedicalOrderType.choices, default=MedicalOrderType.MEDICATION)
    code = models.CharField(max_length=20, unique=True, default=generate_order_code, editable=False)
    instructions = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=MedicalOrderStatus.choices, default=MedicalOrderStatus.PENDING)
    expires_at = models.DateTimeField(default=default_order_expiry)
    delivered_at = models.DateTimeField(null=True, blank=True)
    delivered_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dispensed_medical_orders",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["code"]), models.Index(fields=["status", "expires_at"]), models.Index(fields=["order_type"])]

    def is_expired(self) -> bool:
        return timezone.now() > self.expires_at

    def clean(self):
        if self.visit.patient_id != self.patient_id:
            raise ValidationError({"patient": "La orden debe pertenecer al mismo paciente de la visita."})
        if self.prescribed_by.staff_type != StaffType.DOCTOR:
            raise ValidationError({"prescribed_by": "Las ordenes medicas deben ser emitidas por un medico."})

        if self.status == MedicalOrderStatus.DELIVERED:
            if not self.delivered_by or not self.delivered_at:
                raise ValidationError({"status": "Una orden entregada requiere profesional y fecha de entrega."})
            if self.is_expired():
                raise ValidationError({"status": "No se puede entregar una orden vencida."})

        if self.pk:
            previous = MedicalOrder.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if previous == MedicalOrderStatus.DELIVERED and self.status != MedicalOrderStatus.DELIVERED:
                raise ValidationError({"status": "Una orden entregada no puede cambiarse a otro estado."})

        if self.status == MedicalOrderStatus.PENDING and self.is_expired():
            self.status = MedicalOrderStatus.EXPIRED

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Orden {self.code} - {self.order_type} - {self.status}"


class MedicalOrderMedication(models.Model):
    medical_order = models.ForeignKey(MedicalOrder, on_delete=models.CASCADE, related_name="medications")
    medication_name = models.CharField(max_length=150)
    dose = models.CharField(max_length=80)
    frequency = models.CharField(max_length=80)
    duration = models.CharField(max_length=80)
    quantity = models.PositiveIntegerField(default=1)
    comments = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("medication_name",)
        indexes = [models.Index(fields=["medical_order"]), models.Index(fields=["medication_name"])]

    def __str__(self) -> str:
        return f"{self.medication_name} ({self.quantity})"


class PharmacyDispense(models.Model):
    medical_order = models.OneToOneField(MedicalOrder, on_delete=models.PROTECT, related_name="pharmacy_dispense")
    validated_by = models.ForeignKey("users.User", on_delete=models.PROTECT, related_name="pharmacy_validations")
    pharmacy_department = models.ForeignKey(
        "departments.Department",
        on_delete=models.PROTECT,
        related_name="pharmacy_dispensations",
    )
    dispensed_at = models.DateTimeField(default=timezone.now)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("-dispensed_at",)
        indexes = [models.Index(fields=["dispensed_at"]), models.Index(fields=["pharmacy_department"])]

    def clean(self):
        if self.medical_order.order_type != MedicalOrderType.MEDICATION:
            raise ValidationError({"medical_order": "Solo las ordenes de medicamentos pueden validarse en farmacia."})
        if self.medical_order.status != MedicalOrderStatus.DELIVERED:
            raise ValidationError({"medical_order": "La orden debe estar en estado DELIVERED para registrar la dispensacion."})
        if self.pharmacy_department.care_model != DepartmentCareModel.ADMINISTRATIVE:
            raise ValidationError({"pharmacy_department": "La farmacia debe pertenecer a un departamento administrativo."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Dispensacion {self.medical_order.code}"

# Create your models here.
