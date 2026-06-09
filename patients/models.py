from datetime import date

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class PatientStatus(models.TextChoices):
    STABLE = "STABLE", "Estable"
    OBSERVATION = "OBSERVATION", "En observacion"
    ICU = "ICU", "UCI"
    DISCHARGED = "DISCHARGED", "Dado de alta"


class PatientLocation(models.TextChoices):
    ROOM = "ROOM", "En Habitacion"
    PREOP = "PREOP", "Sala Preoperatoria"
    OR = "OR", "Quirofano"
    URPA = "URPA", "URPA (Recuperacion)"
    LAB = "LAB", "Laboratorio"
    IMAGING = "IMAGING", "Imagenes/Radiologia"
    THERAPY = "THERAPY", "Terapia/Rehabilitacion"
    CONSULTATION = "CONSULTATION", "Consulta"
    EMERGENCY = "EMERGENCY", "Emergencias"
    OTHER = "OTHER", "Otro"


PATIENT_ALLOWED_TRANSITIONS = {
    PatientStatus.STABLE: {PatientStatus.OBSERVATION, PatientStatus.DISCHARGED},
    PatientStatus.OBSERVATION: {PatientStatus.STABLE, PatientStatus.ICU, PatientStatus.DISCHARGED},
    PatientStatus.ICU: {PatientStatus.OBSERVATION, PatientStatus.STABLE},
    PatientStatus.DISCHARGED: set(),
}


class Patient(models.Model):
    DOCUMENT_TYPE_CHOICES = [
        ('CC', 'Cédula de Ciudadanía'),
        ('TI', 'Tarjeta de Identidad'),
        ('CE', 'Cédula de Extranjería'),
        ('PA', 'Pasaporte'),
        ('RC', 'Registro Civil'),
        ('NIT', 'NIT'),
        ('OTHER', 'Otro'),
    ]
    GENDER_CHOICES = [
        ('M', 'Male'),
        ('F', 'Female'),
        ('O', 'Other'),
    ]

    medical_record_number = models.CharField(max_length=30, unique=True, blank=True)
    photo = models.ImageField(upload_to="patients/photos/", null=True, blank=True)
    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    document_type = models.CharField(max_length=10, choices=DOCUMENT_TYPE_CHOICES, default='CC')
    identity_document = models.CharField(max_length=30, unique=True)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, blank=True)
    blood_type = models.CharField(max_length=5, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=250, blank=True)
    emergency_contact = models.CharField(max_length=200, blank=True)  # Legacy field
    emergency_contact_name = models.CharField(max_length=120, blank=True)
    emergency_contact_relationship = models.CharField(max_length=60, blank=True)
    emergency_contact_phone = models.CharField(max_length=30, blank=True)
    eps_provider = models.CharField(max_length=120, blank=True)
    eps_member_id = models.CharField(max_length=60, blank=True)
    eps_valid_until = models.DateField(null=True, blank=True)
    eps_document = models.FileField(upload_to="patients/insurance/", null=True, blank=True)
    insurer = models.ForeignKey(
        "billing.Insurer", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="patients", verbose_name="Aseguradora"
    )
    allergy_notes = models.TextField(blank=True)
    medical_history = models.TextField(blank=True)
    primary_doctor = models.CharField(max_length=120, blank=True)
    medical_status = models.CharField(max_length=20, choices=PatientStatus.choices, default=PatientStatus.STABLE)
    current_location = models.CharField(
        max_length=20,
        choices=PatientLocation.choices,
        default=PatientLocation.ROOM,
        blank=True,
        verbose_name="Ubicacion Actual"
    )
    current_location_detail = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Detalle de Ubicacion",
        help_text="Ej: Quirofano 3, Sala de Rayos X, etc."
    )
    location_updated_at = models.DateTimeField(null=True, blank=True, verbose_name="Ultima actualizacion de ubicacion")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["last_name"]),
            models.Index(fields=["medical_status"]),
            models.Index(fields=["created_at"]),
        ]

    def can_transition_to(self, new_status: str) -> bool:
        return new_status in PATIENT_ALLOWED_TRANSITIONS.get(self.medical_status, set())

    def clean(self):
        if not self.pk:
            return
        previous = Patient.objects.filter(pk=self.pk).values_list("medical_status", flat=True).first()
        if previous and previous != self.medical_status:
            if self.medical_status not in PATIENT_ALLOWED_TRANSITIONS.get(previous, set()):
                raise ValidationError(
                    {"medical_status": f"Transicion no permitida de {previous} a {self.medical_status}."}
                )

    def save(self, *args, **kwargs):
        creating = self.pk is None
        if creating and not self.medical_record_number:
            self.full_clean(exclude=["medical_record_number"])
            # Buscar el siguiente numero secuencial disponible (llenando huecos)
            next_number = self._get_next_sequential_number()
            self.medical_record_number = f"PAC{next_number:04d}"
            super().save(*args, **kwargs)
            return self
        self.full_clean()
        return super().save(*args, **kwargs)

    @classmethod
    def _get_next_sequential_number(cls):
        """Encuentra el siguiente numero secuencial disponible, llenando huecos."""
        existing_numbers = set()
        for record in cls.objects.values_list('medical_record_number', flat=True):
            if record and record.startswith('PAC'):
                try:
                    num = int(record[3:])
                    existing_numbers.add(num)
                except ValueError:
                    continue

        # Buscar el primer hueco disponible empezando desde 1
        next_num = 1
        while next_num in existing_numbers:
            next_num += 1
        return next_num

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name} ({self.identity_document})"

    @property
    def full_name(self):
        """Return the full name of the patient."""
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def cedula(self):
        """Alias for identity_document for compatibility."""
        return self.identity_document

    @property
    def document_number(self):
        """Alias for identity_document for compatibility."""
        return self.identity_document

    @property
    def age(self):
        """Calculate age from date_of_birth."""
        from datetime import date
        if not self.date_of_birth:
            return None
        today = date.today()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )


class NursePatientAssignment(models.Model):
    """Assigns patients to nurses for their shift."""
    nurse = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="patient_assignments",
        limit_choices_to={"role__code": "NURSE"}
    )
    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name="nurse_assignments"
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        unique_together = ["nurse", "patient", "is_active"]
        indexes = [
            models.Index(fields=["nurse", "is_active"]),
            models.Index(fields=["patient", "is_active"]),
        ]

    def __str__(self):
        return f"{self.nurse.get_full_name()} -> {self.patient}"


class CarePlan(models.Model):
    """Plan de cuidados de enfermeria para un paciente."""
    PRIORITY_CHOICES = [
        ('high', 'Alta'),
        ('medium', 'Media'),
        ('low', 'Baja'),
    ]

    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name="care_plans"
    )
    nurse = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_care_plans",
        limit_choices_to={"role__code": "NURSE"}
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    scheduled_time = models.TimeField(null=True, blank=True)
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="completed_care_plans"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-priority', 'scheduled_time', '-created_at']
        indexes = [
            models.Index(fields=["patient", "is_completed"]),
            models.Index(fields=["nurse"]),
        ]

    def __str__(self):
        return f"{self.title} - {self.patient}"


class NursingNote(models.Model):
    """Notas de enfermeria para un paciente."""
    NOTE_TYPE_CHOICES = [
        ('evolucion', 'Evolucion'),
        ('incidencia', 'Incidencia'),
        ('observacion', 'Observacion'),
        ('alerta', 'Alerta'),
    ]

    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name="nursing_notes"
    )
    nurse = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="nursing_notes"
    )
    note_type = models.CharField(max_length=20, choices=NOTE_TYPE_CHOICES, default='evolucion')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=["patient", "created_at"]),
            models.Index(fields=["nurse"]),
            models.Index(fields=["note_type"]),
        ]

    def __str__(self):
        return f"{self.get_note_type_display()} - {self.patient} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"


class PatientCrisis(models.Model):
    """Alerta de crisis de un paciente (suena/vibra en el movil de la enfermera)."""
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="crises")
    message = models.CharField(max_length=200, default="Paciente en crisis")
    triggered_by = models.ForeignKey("users.User", null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Crisis {self.patient} ({self.created_at:%Y-%m-%d %H:%M})"


class NurseTask(models.Model):
    """Tareas asignadas a enfermeras durante su turno."""
    STATUS_CHOICES = [
        ('todo', 'Por Hacer'),
        ('in_progress', 'En Curso'),
        ('completed', 'Completado'),
    ]
    PRIORITY_CHOICES = [
        ('high', 'Alta'),
        ('medium', 'Media'),
        ('low', 'Baja'),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='todo')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    due_date = models.DateField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="assigned_tasks"
    )
    created_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_tasks"
    )
    patient = models.ForeignKey(
        Patient,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="nurse_tasks",
        help_text="Paciente relacionado (opcional)"
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-priority', 'due_date', '-created_at']
        indexes = [
            models.Index(fields=["assigned_to", "status"]),
            models.Index(fields=["due_date"]),
            models.Index(fields=["created_by"]),
        ]

    def __str__(self):
        return f"{self.title} - {self.assigned_to.get_full_name() or self.assigned_to.username}"


class HospitalOrderType(models.TextChoices):
    MEDICATION = 'MEDICATION', 'Medicamento'
    LAB = 'LAB', 'Laboratorio'
    IMAGING = 'IMAGING', 'Imagenes/Radiologia'
    THERAPY = 'THERAPY', 'Terapia Fisica'
    PSYCHOLOGY = 'PSYCHOLOGY', 'Psicologia'
    NUTRITION = 'NUTRITION', 'Nutricion'
    RESPIRATORY = 'RESPIRATORY', 'Terapia Respiratoria'
    INTERCONSULT = 'INTERCONSULT', 'Interconsulta'
    PROCEDURE = 'PROCEDURE', 'Procedimiento'
    SAMPLE = 'SAMPLE', 'Muestra/Cultivo'
    OTHER = 'OTHER', 'Otro'


class HospitalOrderStatus(models.TextChoices):
    PENDING = 'PENDING', 'Pendiente'
    IN_PROGRESS = 'IN_PROGRESS', 'En Proceso'
    COMPLETED = 'COMPLETED', 'Completado'
    CANCELLED = 'CANCELLED', 'Cancelado'


class HospitalOrderPriority(models.TextChoices):
    STAT = 'STAT', 'Urgente (STAT)'
    URGENT = 'URGENT', 'Urgente'
    ROUTINE = 'ROUTINE', 'Rutina'


class HospitalOrder(models.Model):
    """Ordenes medicas para pacientes hospitalizados."""
    order_number = models.CharField(max_length=20, unique=True, blank=True)
    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name="hospital_orders"
    )
    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.SET_NULL,
        null=True,
        related_name="hospital_orders"
    )
    order_type = models.CharField(max_length=20, choices=HospitalOrderType.choices)
    priority = models.CharField(max_length=10, choices=HospitalOrderPriority.choices, default=HospitalOrderPriority.ROUTINE)
    status = models.CharField(max_length=20, choices=HospitalOrderStatus.choices, default=HospitalOrderStatus.PENDING)

    # Common fields
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    notes = models.TextField(blank=True, help_text="Notas adicionales para el personal")

    # For MEDICATION orders
    medication_name = models.CharField(max_length=200, blank=True)
    medication_dosage = models.CharField(max_length=100, blank=True)
    medication_route = models.CharField(max_length=50, blank=True)  # oral, IV, IM, etc.
    medication_frequency = models.CharField(max_length=100, blank=True)  # cada 8h, cada 12h, etc.
    medication_duration = models.CharField(max_length=100, blank=True)  # 5 dias, hasta nueva orden, etc.

    # For THERAPY/PSYCHOLOGY/NUTRITION orders
    specialty = models.CharField(max_length=100, blank=True, help_text="Especialidad para interconsulta o terapia")
    sessions = models.PositiveIntegerField(null=True, blank=True, help_text="Numero de sesiones")
    frequency = models.CharField(max_length=100, blank=True, help_text="Frecuencia de sesiones")
    objectives = models.TextField(blank=True, help_text="Objetivos de la terapia")

    # For LAB/IMAGING orders
    exam_type = models.CharField(max_length=200, blank=True, help_text="Tipo de examen o estudio")
    body_part = models.CharField(max_length=100, blank=True, help_text="Parte del cuerpo para imagenes")
    clinical_indication = models.TextField(blank=True, help_text="Indicacion clinica")

    # Tracking
    scheduled_for = models.DateTimeField(null=True, blank=True, help_text="Fecha/hora programada")
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="completed_hospital_orders"
    )
    result_notes = models.TextField(blank=True, help_text="Resultados o notas de completado")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-priority', '-created_at']
        indexes = [
            models.Index(fields=['patient', 'status']),
            models.Index(fields=['order_type', 'status']),
            models.Index(fields=['doctor']),
            models.Index(fields=['created_at']),
        ]

    def save(self, *args, **kwargs):
        if not self.order_number:
            prefix_map = {
                HospitalOrderType.MEDICATION: 'MED',
                HospitalOrderType.LAB: 'LAB',
                HospitalOrderType.IMAGING: 'IMG',
                HospitalOrderType.THERAPY: 'TER',
                HospitalOrderType.PSYCHOLOGY: 'PSI',
                HospitalOrderType.NUTRITION: 'NUT',
                HospitalOrderType.RESPIRATORY: 'RES',
                HospitalOrderType.INTERCONSULT: 'INT',
                HospitalOrderType.PROCEDURE: 'PRO',
                HospitalOrderType.SAMPLE: 'MUE',
                HospitalOrderType.OTHER: 'OTR',
            }
            prefix = prefix_map.get(self.order_type, 'ORD')
            last = HospitalOrder.objects.filter(order_number__startswith=prefix).order_by('-id').first()
            if last and last.order_number:
                try:
                    num = int(last.order_number.split('-')[-1]) + 1
                except ValueError:
                    num = 1
            else:
                num = 1
            self.order_number = f"{prefix}-{num:05d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.order_number} - {self.get_order_type_display()} - {self.patient}"


class MedicationAdministration(models.Model):
    """Registro de administracion de medicamentos por enfermeria."""
    STATUS_CHOICES = [
        ('given', 'Administrado'),
        ('refused', 'Rechazado por paciente'),
        ('held', 'Retenido'),
        ('not_available', 'No disponible'),
    ]

    hospital_order = models.ForeignKey(
        HospitalOrder,
        on_delete=models.CASCADE,
        related_name="administrations",
        limit_choices_to={'order_type': HospitalOrderType.MEDICATION}
    )
    nurse = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="medication_administrations"
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='given')
    administered_at = models.DateTimeField()
    scheduled_time = models.TimeField(null=True, blank=True, help_text="Hora programada")
    actual_dosage = models.CharField(max_length=100, blank=True, help_text="Dosis real administrada")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-administered_at']
        indexes = [
            models.Index(fields=['hospital_order', 'administered_at']),
            models.Index(fields=['nurse']),
        ]

    def __str__(self):
        return f"{self.hospital_order.medication_name} - {self.administered_at}"


class PositionChange(models.Model):
    """Registro de cambios de posicion del paciente (prevencion de ulceras por presion)."""
    POSITION_CHOICES = [
        ('supino', 'Decubito supino (boca arriba)'),
        ('prono', 'Decubito prono (boca abajo)'),
        ('lateral_izq', 'Lateral izquierdo'),
        ('lateral_der', 'Lateral derecho'),
        ('fowler', 'Fowler (semisentado)'),
        ('semifowler', 'Semi-Fowler'),
        ('sentado', 'Sentado'),
    ]
    SKIN_CHOICES = [
        ('integra', 'Piel integra'),
        ('enrojecimiento', 'Enrojecimiento'),
        ('lesion', 'Lesion / ulcera'),
    ]

    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name="position_changes"
    )
    nurse = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="position_changes"
    )
    position = models.CharField(max_length=20, choices=POSITION_CHOICES)
    skin_condition = models.CharField(max_length=20, choices=SKIN_CHOICES, default='integra')
    observations = models.TextField(blank=True)
    changed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at']
        indexes = [
            models.Index(fields=['patient', 'changed_at']),
            models.Index(fields=['nurse']),
        ]

    def __str__(self):
        return f"{self.get_position_display()} - {self.patient} ({self.changed_at:%d/%m %H:%M})"


class CareChecklistItem(models.Model):
    """Item del checklist de cuidados de enfermeria de un paciente (por turno)."""
    CATEGORY_CHOICES = [
        ('higiene', 'Higiene'),
        ('alimentacion', 'Alimentacion'),
        ('movilidad', 'Movilidad'),
        ('eliminacion', 'Eliminacion'),
        ('medicacion', 'Medicacion'),
        ('curacion', 'Curacion'),
        ('seguridad', 'Seguridad'),
        ('otro', 'Otro'),
    ]

    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name="care_checklist_items"
    )
    nurse = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_checklist_items"
    )
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='otro')
    task = models.CharField(max_length=200)
    is_done = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="completed_checklist_items"
    )
    shift_date = models.DateField(default=date.today)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['is_done', 'category', '-created_at']
        indexes = [
            models.Index(fields=['patient', 'shift_date']),
            models.Index(fields=['patient', 'is_done']),
        ]

    def __str__(self):
        return f"{self.task} - {self.patient} ({'OK' if self.is_done else 'pendiente'})"


class ShiftHandover(models.Model):
    """Solicitud de entrega de turno entre enfermeras. La enfermera entrante debe
    aceptar ('recibir turno') para que se transfieran los pacientes."""
    STATUS_PENDING = 'PENDING'
    STATUS_ACCEPTED = 'ACCEPTED'
    STATUS_REJECTED = 'REJECTED'
    STATUS_CANCELLED = 'CANCELLED'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pendiente'),
        (STATUS_ACCEPTED, 'Aceptado'),
        (STATUS_REJECTED, 'Rechazado'),
        (STATUS_CANCELLED, 'Cancelado'),
    ]

    from_nurse = models.ForeignKey(
        "users.User", on_delete=models.CASCADE, related_name="handovers_sent"
    )
    to_nurse = models.ForeignKey(
        "users.User", on_delete=models.CASCADE, related_name="handovers_received"
    )
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PENDING)
    patient_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['to_nurse', 'status']),
            models.Index(fields=['from_nurse', 'status']),
        ]

    def __str__(self):
        return f"Entrega {self.from_nurse} -> {self.to_nurse} ({self.status})"


class PatientNotificationType(models.TextChoices):
    APPOINTMENT = 'appointment', 'Cita'
    APPOINTMENT_CONFIRMED = 'appointment_confirmed', 'Cita Confirmada'
    APPOINTMENT_CANCELLED = 'appointment_cancelled', 'Cita Cancelada'
    APPOINTMENT_NO_SHOW = 'appointment_no_show', 'No Asistió'
    APPOINTMENT_REMINDER = 'appointment_reminder', 'Recordatorio de Cita'
    REMINDER = 'reminder', 'Recordatorio'
    SURVEY = 'survey', 'Encuesta'
    MESSAGE = 'message', 'Mensaje'
    SYSTEM = 'system', 'Sistema'


class PatientNotification(models.Model):
    """Notificaciones para pacientes en la app movil."""
    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name="mobile_notifications"
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=30,
        choices=PatientNotificationType.choices,
        default=PatientNotificationType.SYSTEM
    )
    is_read = models.BooleanField(default=False)
    data = models.JSONField(default=dict, blank=True, help_text="Datos adicionales en formato JSON")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['patient', 'is_read']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"{self.title} - {self.patient}"

    @classmethod
    def notify_appointment_created(cls, patient, appointment):
        """Crear notificacion cuando se crea una cita."""
        doctor_name = ''
        if appointment.doctor and appointment.doctor.user:
            doctor_name = f"{appointment.doctor.user.first_name} {appointment.doctor.user.last_name}"

        return cls.objects.create(
            patient=patient,
            title="Nueva Cita Programada",
            message=f"Tu cita con Dr. {doctor_name} ha sido programada para el {appointment.start_at.strftime('%d/%m/%Y')} a las {appointment.start_at.strftime('%H:%M')}.",
            notification_type=PatientNotificationType.APPOINTMENT_CONFIRMED,
            data={
                'appointment_id': appointment.id,
                'doctor_name': doctor_name,
                'date': appointment.start_at.isoformat(),
            }
        )

    @classmethod
    def notify_appointment_cancelled(cls, patient, appointment, reason=''):
        """Crear notificacion cuando se cancela una cita."""
        return cls.objects.create(
            patient=patient,
            title="Cita Cancelada",
            message=f"Tu cita del {appointment.start_at.strftime('%d/%m/%Y')} ha sido cancelada. {reason}",
            notification_type=PatientNotificationType.APPOINTMENT_CANCELLED,
            data={
                'appointment_id': appointment.id,
                'reason': reason,
            }
        )


class MobileDeviceToken(models.Model):
    """
    Token de notificaciones push (Expo) de un dispositivo movil.

    Sirve para los 4 roles con app: como un paciente no siempre tiene cuenta
    de usuario, guardamos al dueno de forma generica con owner_kind + owner_id
    ('staff' -> users.User.id, 'patient' -> patients.Patient.id).
    """
    KIND_CHOICES = (
        ("staff", "Personal"),
        ("patient", "Paciente"),
    )

    owner_kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    owner_id = models.IntegerField()
    expo_token = models.CharField(max_length=255, unique=True)
    platform = models.CharField(max_length=20, blank=True, default="")  # ios / android
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["owner_kind", "owner_id"]),
        ]

    def __str__(self):
        return f"{self.owner_kind}:{self.owner_id} ({self.platform})"


class ConciergeTask(models.Model):
    """
    Tarea del conserje (limpieza, transporte, mantenimiento).
    Creada por el sistema (ej. al dar de alta -> limpiar cama) o por el propio
    conserje (reportar incidencia).
    """
    TYPE_CHOICES = [
        ("cleaning", "Limpieza"),
        ("transport", "Transporte"),
        ("maintenance", "Mantenimiento"),
        ("other", "Otro"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pendiente"),
        ("done", "Hecho"),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    task_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="cleaning")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    room_number = models.CharField(max_length=20, blank=True, default="")

    assigned_to = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="concierge_tasks",
    )
    created_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="created_concierge_tasks",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["status", "-created_at"]
        indexes = [models.Index(fields=["status", "task_type"])]

    def __str__(self):
        return f"{self.get_task_type_display()}: {self.title} ({self.status})"
