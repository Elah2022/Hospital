from django.core.exceptions import ValidationError
from django.db import models

from staff.models import StaffType


class AppointmentStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    CONFIRMED = "CONFIRMED", "Confirmada"
    LATE = "LATE", "Retrasada"  # Patient hasn't arrived 10+ min after scheduled time
    IN_PROGRESS = "IN_PROGRESS", "En Curso"  # Doctor is attending this patient
    ATTENDED = "ATTENDED", "Atendida"
    CANCELLED = "CANCELLED", "Cancelada"
    NO_SHOW = "NO_SHOW", "No Asistio"
    EXPIRED = "EXPIRED", "Vencida"


class AppointmentType(models.TextChoices):
    CHECKUP = "checkup", "Check-up"
    CONSULTATION = "consultation", "Consulta"
    FOLLOWUP = "followup", "Seguimiento"
    EMERGENCY = "emergency", "Emergencia"
    PROCEDURE = "procedure", "Procedimiento"


APPOINTMENT_ALLOWED_TRANSITIONS = {
    AppointmentStatus.PENDING: {AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED, AppointmentStatus.EXPIRED},
    AppointmentStatus.CONFIRMED: {AppointmentStatus.ATTENDED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW, AppointmentStatus.LATE, AppointmentStatus.IN_PROGRESS},
    AppointmentStatus.LATE: {AppointmentStatus.IN_PROGRESS, AppointmentStatus.ATTENDED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW},  # Late can still start or be cancelled
    AppointmentStatus.IN_PROGRESS: {AppointmentStatus.ATTENDED, AppointmentStatus.CANCELLED},  # In progress can only end or be cancelled
    AppointmentStatus.ATTENDED: set(),
    AppointmentStatus.CANCELLED: set(),
    AppointmentStatus.NO_SHOW: set(),
    AppointmentStatus.EXPIRED: set(),
}


class Appointment(models.Model):
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="appointments")
    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.PROTECT,
        related_name="appointments",
        limit_choices_to={"staff_type": StaffType.DOCTOR},
    )
    appointment_type = models.CharField(
        max_length=20,
        choices=AppointmentType.choices,
        default=AppointmentType.CONSULTATION,
        verbose_name="Tipo de Cita"
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True, verbose_name="Notas para el Personal")
    status = models.CharField(max_length=20, choices=AppointmentStatus.choices, default=AppointmentStatus.PENDING)
    cancellation_reason = models.TextField(blank=True)
    cancelled_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cancelled_appointments",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["doctor", "start_at"]),
            models.Index(fields=["patient", "start_at"]),
            models.Index(fields=["status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_at__lt=models.F("end_at")),
                name="appointment_start_before_end",
            )
        ]

    def can_transition_to(self, new_status: str) -> bool:
        return new_status in APPOINTMENT_ALLOWED_TRANSITIONS.get(self.status, set())

    def clean(self):
        if self.start_at >= self.end_at:
            raise ValidationError({"end_at": "La hora fin debe ser mayor que la hora inicio."})

        if self.pk:
            previous = Appointment.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if previous and previous != self.status:
                allowed = APPOINTMENT_ALLOWED_TRANSITIONS.get(previous, set())
                if self.status not in allowed:
                    raise ValidationError({"status": f"Transicion no permitida de {previous} a {self.status}."})

        active_statuses = [AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED, AppointmentStatus.LATE, AppointmentStatus.IN_PROGRESS]
        if self.status in active_statuses:
            overlap_qs = Appointment.objects.filter(
                doctor=self.doctor,
                status__in=active_statuses,
                start_at__lt=self.end_at,
                end_at__gt=self.start_at,
            )
            if self.pk:
                overlap_qs = overlap_qs.exclude(pk=self.pk)
            if overlap_qs.exists():
                raise ValidationError({"start_at": "El medico ya tiene una cita en ese horario."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Cita #{self.id} - {self.patient} - {self.doctor} - {self.status}"


class AppointmentRequestStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    APPROVED = "APPROVED", "Aprobada"
    REJECTED = "REJECTED", "Rechazada"


class AppointmentRequest(models.Model):
    """Solicitudes de citas enviadas por pacientes para aprobación."""
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="appointment_requests")
    preferred_doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appointment_requests",
        limit_choices_to={"staff_type": StaffType.DOCTOR},
    )
    appointment_type = models.CharField(
        max_length=20,
        choices=AppointmentType.choices,
        default=AppointmentType.CONSULTATION,
    )
    preferred_date = models.DateField()
    preferred_time = models.TimeField(null=True, blank=True)
    reason = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=AppointmentRequestStatus.choices,
        default=AppointmentRequestStatus.PENDING,
    )
    rejection_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_appointment_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_appointment = models.ForeignKey(
        Appointment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="source_request",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["patient", "status"]),
        ]

    def __str__(self) -> str:
        return f"Solicitud #{self.id} - {self.patient} - {self.status}"


class ConsultationOrderType(models.TextChoices):
    REFERRAL = "REFERRAL", "Referencia a Especialista"
    LAB = "LAB", "Exámenes de Laboratorio"
    IMAGING = "IMAGING", "Estudios de Imagen"
    THERAPY = "THERAPY", "Terapia/Rehabilitación"
    OTHER = "OTHER", "Otro"


class ConsultationOrderStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    IN_PROGRESS = "IN_PROGRESS", "En Proceso"
    COMPLETED = "COMPLETED", "Completada"
    CANCELLED = "CANCELLED", "Cancelada"


class TherapyType(models.TextChoices):
    FISIOTERAPIA = "FISIOTERAPIA", "Fisioterapia"
    TERAPIA_OCUPACIONAL = "TERAPIA_OCUPACIONAL", "Terapia Ocupacional"
    TERAPIA_LENGUAJE = "TERAPIA_LENGUAJE", "Terapia de Lenguaje"
    TERAPIA_RESPIRATORIA = "TERAPIA_RESPIRATORIA", "Terapia Respiratoria"
    REHABILITACION_CARDIACA = "REHABILITACION_CARDIACA", "Rehabilitación Cardíaca"
    REHABILITACION_NEUROLOGICA = "REHABILITACION_NEUROLOGICA", "Rehabilitación Neurológica"
    HIDROTERAPIA = "HIDROTERAPIA", "Hidroterapia"
    ELECTROTERAPIA = "ELECTROTERAPIA", "Electroterapia"
    OTRA = "OTRA", "Otra"


class TherapyFrequency(models.TextChoices):
    DIARIA = "DIARIA", "Diaria"
    DOS_VECES_SEMANA = "2_VECES_SEMANA", "2 veces por semana"
    TRES_VECES_SEMANA = "3_VECES_SEMANA", "3 veces por semana"
    SEMANAL = "SEMANAL", "Semanal"
    QUINCENAL = "QUINCENAL", "Quincenal"
    SEGUN_NECESIDAD = "SEGUN_NECESIDAD", "Según necesidad"


class ConsultationOrder(models.Model):
    """Órdenes médicas emitidas por doctores durante consultas."""
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.CASCADE,
        related_name="consultation_orders"
    )
    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.PROTECT,
        related_name="consultation_orders_issued",
        limit_choices_to={"staff_type": StaffType.DOCTOR},
    )
    appointment = models.ForeignKey(
        Appointment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="consultation_orders"
    )
    order_type = models.CharField(
        max_length=20,
        choices=ConsultationOrderType.choices,
        default=ConsultationOrderType.OTHER,
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    notes = models.TextField(blank=True, verbose_name="Notas adicionales")
    referral_specialty = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Especialidad de referencia"
    )
    # Therapy/Rehabilitation specific fields
    therapy_type = models.CharField(
        max_length=30,
        choices=TherapyType.choices,
        blank=True,
        verbose_name="Tipo de terapia"
    )
    therapy_sessions = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Número de sesiones"
    )
    therapy_frequency = models.CharField(
        max_length=20,
        choices=TherapyFrequency.choices,
        blank=True,
        verbose_name="Frecuencia"
    )
    therapy_duration = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Duración por sesión (minutos)"
    )
    therapy_objectives = models.TextField(
        blank=True,
        verbose_name="Objetivos de la terapia"
    )
    therapy_precautions = models.TextField(
        blank=True,
        verbose_name="Precauciones/Contraindicaciones"
    )
    status = models.CharField(
        max_length=20,
        choices=ConsultationOrderStatus.choices,
        default=ConsultationOrderStatus.PENDING,
    )
    valid_until = models.DateField(
        null=True,
        blank=True,
        verbose_name="Válido hasta"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["patient", "status"]),
            models.Index(fields=["doctor", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"Orden #{self.id} - {self.get_order_type_display()} - {self.patient}"
