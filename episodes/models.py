from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class EpisodeType(models.TextChoices):
    EMERGENCY = "EMERGENCY", "Episodio de urgencias"
    OUTPATIENT = "OUTPATIENT", "Episodio ambulatorio"
    HOSPITALIZATION = "HOSPITALIZATION", "Episodio hospitalario"
    TRANSFER = "TRANSFER", "Traslado interno"
    READMISSION = "READMISSION", "Reingreso"


class EpisodeStatus(models.TextChoices):
    WAITING = "WAITING", "En espera"
    IN_PROGRESS = "IN_PROGRESS", "En consulta"
    COMPLETED = "COMPLETED", "Finalizado"
    CANCELLED = "CANCELLED", "Cancelado"


class CareEpisode(models.Model):
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="episodes")
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="episodes")
    episode_type = models.CharField(max_length=30, choices=EpisodeType.choices)
    status = models.CharField(max_length=20, choices=EpisodeStatus.choices, default=EpisodeStatus.WAITING)
    reason = models.TextField(blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_episodes",
    )
    source_ticket = models.ForeignKey(
        "reception.QueueTicket",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="episodes",
    )
    appointment = models.ForeignKey(
        "appointments.Appointment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="episodes",
    )
    transfer_to_department = models.ForeignKey(
        "departments.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incoming_transfers",
    )
    previous_episode = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="readmissions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-started_at",)
        indexes = [
            models.Index(fields=["patient", "started_at"]),
            models.Index(fields=["department", "status"]),
            models.Index(fields=["episode_type", "status"]),
        ]

    def clean(self):
        if self.episode_type == EpisodeType.TRANSFER and not self.transfer_to_department_id:
            raise ValidationError({"transfer_to_department": "Debes indicar el departamento destino del traslado."})
        if self.episode_type == EpisodeType.READMISSION and not self.previous_episode_id:
            raise ValidationError({"previous_episode": "Debes indicar el episodio anterior para reingreso."})
        if self.ended_at and self.ended_at <= self.started_at:
            raise ValidationError({"ended_at": "La fecha fin debe ser mayor que la fecha inicio."})

    def save(self, *args, **kwargs):
        if self.status == EpisodeStatus.COMPLETED and not self.ended_at:
            self.ended_at = timezone.now()
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Episodio {self.episode_type} - {self.patient}"
