from django.core.exceptions import ValidationError
from django.db import models


class AllergySeverity(models.TextChoices):
    LOW = "LOW", "Leve"
    MEDIUM = "MEDIUM", "Moderada"
    HIGH = "HIGH", "Severa"


class PatientAllergy(models.Model):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="allergies")
    allergen = models.CharField(max_length=120)
    reaction = models.CharField(max_length=255, blank=True)
    severity = models.CharField(max_length=10, choices=AllergySeverity.choices, default=AllergySeverity.MEDIUM)
    is_active = models.BooleanField(default=True)
    noted_by = models.ForeignKey("users.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="noted_allergies")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["patient", "is_active"]), models.Index(fields=["severity"])]
        constraints = [
            models.UniqueConstraint(
                fields=["patient", "allergen"],
                condition=models.Q(is_active=True),
                name="unique_active_allergen_per_patient",
            )
        ]

    def __str__(self) -> str:
        return f"{self.patient} - {self.allergen}"


class MedicalRecordStatus(models.TextChoices):
    OPEN = "OPEN", "Abierta"
    CLOSED = "CLOSED", "Cerrada"


class MedicalRecord(models.Model):
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="medical_records")
    doctor = models.ForeignKey("staff.MedicalStaff", on_delete=models.PROTECT, related_name="medical_records")
    appointment = models.OneToOneField(
        "appointments.Appointment",
        on_delete=models.SET_NULL,
        related_name="medical_record",
        null=True,
        blank=True,
    )
    waiting_ticket = models.OneToOneField(
        "ui.WaitingQueueTicket",
        on_delete=models.SET_NULL,
        related_name="medical_record",
        null=True,
        blank=True,
    )
    # Campos de consulta
    chief_complaint = models.TextField(blank=True, verbose_name="Motivo de Consulta")
    symptoms = models.TextField(blank=True, verbose_name="Síntomas")
    physical_exam = models.TextField(blank=True, verbose_name="Examen Físico")
    diagnosis = models.TextField(blank=True, verbose_name="Diagnóstico")
    treatment = models.TextField(blank=True, verbose_name="Tratamiento")
    clinical_notes = models.TextField(blank=True, verbose_name="Notas Clínicas")
    # Estado de la historia
    status = models.CharField(
        max_length=10,
        choices=MedicalRecordStatus.choices,
        default=MedicalRecordStatus.OPEN,
        verbose_name="Estado"
    )
    closed_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Cierre")
    created_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        related_name="created_medical_records",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["patient", "created_at"]),
            models.Index(fields=["doctor", "created_at"]),
            models.Index(fields=["status"]),
        ]

    def clean(self):
        if self.appointment:
            if self.appointment.patient_id != self.patient_id:
                raise ValidationError({"patient": "El paciente del historial no coincide con la cita."})
            if self.appointment.doctor_id != self.doctor_id:
                raise ValidationError({"doctor": "El medico del historial no coincide con la cita."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def close_record(self):
        """Cierra la historia clínica."""
        from django.utils import timezone
        if self.status == MedicalRecordStatus.OPEN:
            self.status = MedicalRecordStatus.CLOSED
            self.closed_at = timezone.now()
            self.save()
            return True
        return False

    @property
    def is_open(self):
        return self.status == MedicalRecordStatus.OPEN

    @property
    def is_closed(self):
        return self.status == MedicalRecordStatus.CLOSED

    def __str__(self) -> str:
        return f"Historial #{self.id} - {self.patient}"


class DataSource(models.TextChoices):
    MANUAL = "MANUAL", "Manual"
    IOT_MAX30102 = "IOT_MAX30102", "Sensor MAX30102"
    IOT_AD8232 = "IOT_AD8232", "Sensor AD8232"
    MIXED = "MIXED", "Mixto"


class VitalStatus(models.TextChoices):
    NORMAL = "NORMAL", "Normal"
    WARNING = "WARNING", "Alerta"
    CRITICAL = "CRITICAL", "Critico"


class IoTDeviceType(models.TextChoices):
    MAX30102 = "MAX30102", "MAX30102 - Pulso/SpO2"
    AD8232 = "AD8232", "AD8232 - ECG"


class IoTDeviceStatus(models.TextChoices):
    ONLINE = "ONLINE", "En linea"
    OFFLINE = "OFFLINE", "Desconectado"
    MAINTENANCE = "MAINTENANCE", "Mantenimiento"


class IoTDevice(models.Model):
    """Dispositivos IoT para monitoreo de signos vitales."""
    device_id = models.CharField(max_length=50, unique=True)
    device_type = models.CharField(max_length=20, choices=IoTDeviceType.choices)
    name = models.CharField(max_length=100)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    mac_address = models.CharField(max_length=17, blank=True)
    status = models.CharField(max_length=20, choices=IoTDeviceStatus.choices, default=IoTDeviceStatus.OFFLINE)
    assigned_patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="iot_devices"
    )
    assigned_room = models.CharField(max_length=20, blank=True)
    last_reading_at = models.DateTimeField(null=True, blank=True)
    last_heartbeat = models.DateTimeField(null=True, blank=True)
    firmware_version = models.CharField(max_length=20, blank=True)
    battery_level = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-last_reading_at",)
        indexes = [
            models.Index(fields=["device_type", "status"]),
            models.Index(fields=["assigned_patient"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.device_type})"


class MonitoringSession(models.Model):
    """Sesion de monitoreo - agrupa registros de signos vitales por cada vez que se conecta el dispositivo."""
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.CASCADE,
        related_name="monitoring_sessions"
    )
    device = models.ForeignKey(
        IoTDevice,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sessions"
    )
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ("-started_at",)
        verbose_name = "Sesion de Monitoreo"
        verbose_name_plural = "Sesiones de Monitoreo"

    def __str__(self):
        return f"Sesion {self.id} - {self.patient} ({self.started_at.strftime('%d/%m/%Y %H:%M')})"

    def end_session(self):
        from django.utils import timezone
        self.is_active = False
        self.ended_at = timezone.now()
        self.save()


class VitalSigns(models.Model):
    """Registro de signos vitales de pacientes."""
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.CASCADE,
        related_name="vital_signs"
    )
    recorded_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_vitals"
    )
    iot_device = models.ForeignKey(
        IoTDevice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="readings"
    )
    monitoring_session = models.ForeignKey(
        MonitoringSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vital_signs"
    )

    # Presion arterial
    systolic_pressure = models.PositiveIntegerField(null=True, blank=True, help_text="Presion sistolica (mmHg)")
    diastolic_pressure = models.PositiveIntegerField(null=True, blank=True, help_text="Presion diastolica (mmHg)")

    # Frecuencia cardiaca (MAX30102)
    heart_rate = models.PositiveIntegerField(null=True, blank=True, help_text="Pulso (BPM)")
    heart_rate_source = models.CharField(max_length=20, choices=DataSource.choices, default=DataSource.MANUAL)

    # Saturacion de oxigeno (MAX30102)
    spo2 = models.PositiveIntegerField(null=True, blank=True, help_text="Saturacion O2 (%)")
    spo2_source = models.CharField(max_length=20, choices=DataSource.choices, default=DataSource.MANUAL)

    # Temperatura
    temperature = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, help_text="Temperatura (°C)")

    # Frecuencia respiratoria
    respiratory_rate = models.PositiveIntegerField(null=True, blank=True, help_text="Respiraciones por minuto")

    # ECG (AD8232)
    ecg_data = models.JSONField(null=True, blank=True, help_text="Datos ECG del sensor AD8232")
    ecg_status = models.CharField(max_length=50, blank=True, help_text="Estado del ECG")
    ecg_interpretation = models.TextField(blank=True, help_text="Interpretacion del ECG")

    # Metadata
    data_source = models.CharField(max_length=20, choices=DataSource.choices, default=DataSource.MANUAL)
    status = models.CharField(max_length=20, choices=VitalStatus.choices, default=VitalStatus.NORMAL)
    signal_quality = models.CharField(max_length=20, blank=True, help_text="Calidad de senal del sensor")
    notes = models.TextField(blank=True)
    room_number = models.CharField(max_length=20, blank=True)

    recorded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-recorded_at",)
        verbose_name = "Signo Vital"
        verbose_name_plural = "Signos Vitales"
        indexes = [
            models.Index(fields=["patient", "recorded_at"]),
            models.Index(fields=["status"]),
            models.Index(fields=["data_source"]),
        ]

    def calculate_status(self):
        """Calcula el estado basado en los valores de signos vitales."""
        if self.heart_rate:
            if self.heart_rate < 50 or self.heart_rate > 120:
                return VitalStatus.CRITICAL
            if self.heart_rate < 60 or self.heart_rate > 100:
                return VitalStatus.WARNING

        if self.systolic_pressure:
            if self.systolic_pressure > 180 or self.systolic_pressure < 80:
                return VitalStatus.CRITICAL
            if self.systolic_pressure > 140 or self.systolic_pressure < 90:
                return VitalStatus.WARNING

        if self.spo2:
            if self.spo2 < 90:
                return VitalStatus.CRITICAL
            if self.spo2 < 95:
                return VitalStatus.WARNING

        if self.temperature:
            temp = float(self.temperature)
            if temp > 39.5 or temp < 35:
                return VitalStatus.CRITICAL
            if temp > 38 or temp < 36:
                return VitalStatus.WARNING

        return VitalStatus.NORMAL

    def save(self, *args, **kwargs):
        self.status = self.calculate_status()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Signos Vitales - {self.patient} ({self.recorded_at.strftime('%Y-%m-%d %H:%M')})"

    @property
    def blood_pressure_display(self):
        if self.systolic_pressure and self.diastolic_pressure:
            return f"{self.systolic_pressure}/{self.diastolic_pressure}"
        return "-"
