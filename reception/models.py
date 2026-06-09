from datetime import date as date_module
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Max
from django.utils import timezone

from staff.models import MedicalStaff


def get_today():
    """Return today's date for model field default."""
    return date_module.today()


class AdmissionType(models.TextChoices):
    EMERGENCY = "EMERGENCY", "Emergencias"
    HOSPITALIZATION = "HOSPITALIZATION", "Hospitalizacion"
    OUTPATIENT = "OUTPATIENT", "Consulta externa"


class QueueStatus(models.TextChoices):
    WAITING = "WAITING", "En espera"
    CALLED = "CALLED", "Llamado"
    IN_SERVICE = "IN_SERVICE", "En servicio"
    COMPLETED = "COMPLETED", "Atendido"
    CANCELLED = "CANCELLED", "Cancelado"


class ServiceDesk(models.Model):
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="service_desks")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("department__name", "code")
        unique_together = ("department", "code")
        indexes = [models.Index(fields=["department", "is_active"])]

    def __str__(self) -> str:
        return f"{self.department.code} - {self.code}"


class DeskAssignment(models.Model):
    desk = models.ForeignKey(ServiceDesk, on_delete=models.CASCADE, related_name="assignments")
    staff = models.ForeignKey(MedicalStaff, on_delete=models.CASCADE, related_name="desk_assignments")
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-starts_at",)
        indexes = [models.Index(fields=["desk", "is_active"]), models.Index(fields=["staff", "is_active"])]
        constraints = [
            models.UniqueConstraint(
                fields=["desk"],
                condition=models.Q(is_active=True),
                name="unique_active_desk_assignment",
            ),
            models.UniqueConstraint(
                fields=["staff"],
                condition=models.Q(is_active=True),
                name="unique_active_staff_desk_assignment",
            ),
        ]

    def clean(self):
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "La fecha fin debe ser mayor que la fecha inicio."})
        if not self.desk.is_active:
            raise ValidationError({"desk": "La caja no esta activa."})
        if self.staff and self.staff.user_id and self.staff.user.role not in ("RECEPTION", "ADMIN", "ADMINISTRATIVE"):
            raise ValidationError({"staff": "Solo recepcion o administrativo puede atender caja."})

    def save(self, *args, **kwargs):
        if self.ends_at and self.is_active:
            self.is_active = False
        self.full_clean()
        return super().save(*args, **kwargs)


class QueueTicket(models.Model):
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="queue_tickets",
        null=True,
        blank=True,
    )
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="queue_tickets")
    admission_type = models.CharField(max_length=20, choices=AdmissionType.choices, default=AdmissionType.EMERGENCY)
    ticket_date = models.DateField(default=get_today)
    sequence_number = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=QueueStatus.choices, default=QueueStatus.WAITING)
    document_input = models.CharField(max_length=30, blank=True)
    desk = models.ForeignKey(ServiceDesk, on_delete=models.SET_NULL, null=True, blank=True, related_name="tickets")
    created_by = models.ForeignKey("users.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="created_tickets")
    called_by = models.ForeignKey("users.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="called_tickets")
    called_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("ticket_date", "sequence_number")
        indexes = [
            models.Index(fields=["department", "ticket_date", "status"]),
            models.Index(fields=["ticket_date", "sequence_number"]),
        ]
        unique_together = ("department", "ticket_date", "admission_type", "sequence_number")

    def clean(self):
        if not self.department.is_active:
            raise ValidationError({"department": "El departamento no esta activo."})
        if self.status in (QueueStatus.IN_SERVICE, QueueStatus.COMPLETED) and not self.patient_id:
            raise ValidationError({"patient": "Debe asignar un paciente antes de iniciar la atencion."})

    def save(self, *args, **kwargs):
        if not self.ticket_date:
            from datetime import date
            self.ticket_date = date.today()
        if not self.sequence_number:
            with transaction.atomic():
                last = (
                    QueueTicket.objects.select_for_update()
                    .filter(
                        department=self.department,
                        ticket_date=self.ticket_date,
                        admission_type=self.admission_type,
                    )
                    .aggregate(max_seq=Max("sequence_number"))
                )
                next_seq = (last["max_seq"] or 0) + 1
                self.sequence_number = next_seq
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def ticket_label(self) -> str:
        prefix_map = {
            AdmissionType.EMERGENCY: "EC",
            AdmissionType.HOSPITALIZATION: "HO",
            AdmissionType.OUTPATIENT: "CE",
        }
        prefix = prefix_map.get(self.admission_type, "T")
        return f"{prefix}-{self.sequence_number}"

    def __str__(self) -> str:
        return self.ticket_label
