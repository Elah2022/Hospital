from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError


class OperatingRoomStatus(models.TextChoices):
    AVAILABLE = "AVAILABLE", "Disponible"
    RESERVED = "RESERVED", "Reservado"
    PREPARING = "PREPARING", "Preparando"
    IN_USE = "IN_USE", "En Cirugia"
    CLEANING = "CLEANING", "En Limpieza"
    STERILIZATION = "STERILIZATION", "Esterilizacion"
    MAINTENANCE = "MAINTENANCE", "En Mantenimiento"
    OUT_OF_SERVICE = "OUT_OF_SERVICE", "Fuera de Servicio"


class OperatingRoomType(models.TextChoices):
    GENERAL = "GENERAL", "General"
    ORTHOPEDICS = "ORTHOPEDICS", "Ortopedia"
    CARDIOVASCULAR = "CARDIOVASCULAR", "Cardiovascular"
    NEUROSURGERY = "NEUROSURGERY", "Neurocirugia"
    GYNECOLOGY = "GYNECOLOGY", "Ginecologia"
    AMBULATORY = "AMBULATORY", "Ambulatorio"
    HYBRID = "HYBRID", "Hibrido"
    TRAUMA = "TRAUMA", "Trauma"
    ENDOSCOPIC = "ENDOSCOPIC", "Endoscopico"
    OBSTETRICS = "OBSTETRICS", "Obstetricia"
    PEDIATRIC = "PEDIATRIC", "Pediatrico"
    OPHTHALMIC = "OPHTHALMIC", "Oftalmologico"


class SurgeryClassification(models.TextChoices):
    CLEAN = "CLEAN", "Limpia"
    CLEAN_CONTAMINATED = "CLEAN_CONTAMINATED", "Limpia-Contaminada"
    CONTAMINATED = "CONTAMINATED", "Contaminada"
    DIRTY = "DIRTY", "Septica/Sucia"


class EmergencyPriority(models.TextChoices):
    HIGH = "HIGH", "Alta"
    MEDIUM = "MEDIUM", "Media"
    LOW = "LOW", "Baja"


class OperatingRoom(models.Model):
    """Quirofano del hospital - Recurso critico hospitalario"""

    # === INFORMACION BASICA ===
    name = models.CharField(max_length=100, unique=True, verbose_name="Nombre")
    code = models.CharField(max_length=20, unique=True, verbose_name="Codigo Interno")

    # Ubicacion - enlace con unidades del hospital
    unit = models.ForeignKey(
        "departments.DepartmentUnit", on_delete=models.PROTECT,
        related_name="operating_rooms", verbose_name="Ubicacion/Unidad",
        null=True, blank=True
    )
    floor = models.CharField(max_length=50, blank=True, verbose_name="Piso")
    section = models.CharField(max_length=100, blank=True, verbose_name="Seccion/Ala")

    room_type = models.CharField(
        max_length=20, choices=OperatingRoomType.choices,
        default=OperatingRoomType.GENERAL, verbose_name="Tipo de Quirofano"
    )
    department = models.ForeignKey(
        "departments.Department", on_delete=models.PROTECT,
        related_name="operating_rooms", verbose_name="Departamento Asociado"
    )

    # === CAPACIDAD Y RECURSOS ===
    max_capacity = models.PositiveIntegerField(default=10, verbose_name="Capacidad Maxima Personas")
    size_sqm = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True,
        verbose_name="Tamaño (m²)"
    )

    # === ESTADO OPERATIVO ===
    status = models.CharField(
        max_length=20, choices=OperatingRoomStatus.choices,
        default=OperatingRoomStatus.AVAILABLE, verbose_name="Estado"
    )
    allow_scheduling = models.BooleanField(default=True, verbose_name="Permitir Programacion")
    emergency_priority = models.CharField(
        max_length=10, choices=EmergencyPriority.choices,
        default=EmergencyPriority.MEDIUM, verbose_name="Prioridad Emergencias"
    )

    # === HORARIOS OPERATIVOS ===
    schedule_start = models.TimeField(default="06:00", verbose_name="Horario Inicio")
    schedule_end = models.TimeField(default="20:00", verbose_name="Horario Fin")
    is_24_hours = models.BooleanField(default=False, verbose_name="Disponible 24 Horas")
    cleaning_time_minutes = models.PositiveIntegerField(
        default=30, verbose_name="Tiempo Limpieza (min)"
    )
    turnover_time_minutes = models.PositiveIntegerField(
        default=45, verbose_name="Tiempo Turnover Total (min)",
        help_text="Tiempo total entre cirugias (limpieza + preparacion)"
    )

    # === RESTRICCIONES CLINICAS ===
    handles_isolation = models.BooleanField(default=False, verbose_name="Manejo de Aislamiento")
    requires_positive_pressure = models.BooleanField(default=False, verbose_name="Requiere Presion Positiva")
    allows_ambulatory = models.BooleanField(default=True, verbose_name="Permite Cirugia Ambulatoria")

    # === PERSONAL ASOCIADO ===
    coordinator = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="coordinated_or",
        verbose_name="Coordinador Quirurgico"
    )
    head_nurse = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="head_nurse_or",
        verbose_name="Enfermera Jefe"
    )

    # === CONFIGURACION ADMINISTRATIVA ===
    cost_center = models.CharField(max_length=50, blank=True, verbose_name="Centro de Costos")

    # === INTEGRACIONES TECNICAS ===
    has_iot_devices = models.BooleanField(default=False, verbose_name="Dispositivos IoT Conectados")
    has_integrated_display = models.BooleanField(default=False, verbose_name="Pantalla Quirurgica Integrada")

    # === CAMPOS ADICIONALES ===
    other_equipment = models.TextField(
        blank=True, verbose_name="Otro Equipamiento",
        help_text="Equipamiento adicional no listado"
    )
    other_surgery_types = models.TextField(
        blank=True, verbose_name="Otros Tipos de Cirugia",
        help_text="Tipos de cirugia adicionales no listados"
    )

    # === OBSERVACIONES ===
    description = models.TextField(blank=True, verbose_name="Observaciones")

    # === METADATA ===
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name = "Quirofano"
        verbose_name_plural = "Quirofanos"
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["department", "status"]),
            models.Index(fields=["room_type"]),
            models.Index(fields=["allow_scheduling"]),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"

    @classmethod
    def generate_next_code(cls):
        """Genera el siguiente codigo automatico QX-XXX"""
        last_room = cls.objects.filter(code__startswith='QX-').order_by('-code').first()
        if last_room:
            try:
                last_num = int(last_room.code.split('-')[1])
                return f"QX-{last_num + 1:03d}"
            except (ValueError, IndexError):
                pass
        return "QX-001"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = self.generate_next_code()
        super().save(*args, **kwargs)

    @property
    def available_hours(self):
        """Retorna las horas disponibles del quirofano"""
        if self.is_24_hours:
            return "24 horas"
        return f"{self.schedule_start.strftime('%H:%M')} - {self.schedule_end.strftime('%H:%M')}"

    @property
    def other_equipment_list(self):
        """Retorna lista de otro equipamiento"""
        if self.other_equipment:
            return [item.strip() for item in self.other_equipment.split(',') if item.strip()]
        return []

    @property
    def other_surgery_types_list(self):
        """Retorna lista de otros tipos de cirugia"""
        if self.other_surgery_types:
            return [item.strip() for item in self.other_surgery_types.split(',') if item.strip()]
        return []


class OperatingRoomEquipment(models.Model):
    """Equipamiento disponible en el quirofano"""

    class EquipmentType(models.TextChoices):
        C_ARM = "C_ARM", "Arco en C"
        LAPAROSCOPY = "LAPAROSCOPY", "Torre Laparoscopia"
        MICROSCOPE = "MICROSCOPE", "Microscopio Quirurgico"
        ANESTHESIA_VENTILATOR = "ANESTHESIA_VENTILATOR", "Ventilador Anestesia"
        ORTHOPEDIC_TABLE = "ORTHOPEDIC_TABLE", "Mesa Ortopedica"
        XRAY = "XRAY", "Equipo Rayos X"
        ROBOT = "ROBOT", "Robot Quirurgico"
        HEMODYNAMIC_MONITOR = "HEMODYNAMIC_MONITOR", "Monitor Hemodinamico"
        ELECTROCAUTERY = "ELECTROCAUTERY", "Electrocauterio"
        MULTIPARAMETER_MONITOR = "MULTIPARAMETER_MONITOR", "Monitor Multiparametro"
        DEFIBRILLATOR = "DEFIBRILLATOR", "Desfibrilador"
        INFUSION_PUMP = "INFUSION_PUMP", "Bomba de Infusion"
        ULTRASOUND = "ULTRASOUND", "Ecografo"
        ARTHROSCOPY = "ARTHROSCOPY", "Torre Artroscopia"
        NEURONAVIGATION = "NEURONAVIGATION", "Neuronavegador"
        OTHER = "OTHER", "Otro"

    operating_room = models.ForeignKey(
        OperatingRoom, on_delete=models.CASCADE,
        related_name="equipment", verbose_name="Quirofano"
    )
    equipment_type = models.CharField(
        max_length=30, choices=EquipmentType.choices,
        verbose_name="Tipo de Equipo"
    )
    name = models.CharField(max_length=100, blank=True, verbose_name="Nombre/Modelo")
    serial_number = models.CharField(max_length=50, blank=True, verbose_name="Numero de Serie")
    is_operational = models.BooleanField(default=True, verbose_name="Operativo")
    last_maintenance = models.DateField(null=True, blank=True, verbose_name="Ultimo Mantenimiento")
    next_maintenance = models.DateField(null=True, blank=True, verbose_name="Proximo Mantenimiento")
    notes = models.TextField(blank=True, verbose_name="Notas")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["operating_room", "equipment_type"]
        verbose_name = "Equipo de Quirofano"
        verbose_name_plural = "Equipos de Quirofano"

    def __str__(self):
        return f"{self.operating_room.code} - {self.get_equipment_type_display()}"


class OperatingRoomSurgeryType(models.Model):
    """Tipos de cirugia permitidos en el quirofano"""

    operating_room = models.ForeignKey(
        OperatingRoom, on_delete=models.CASCADE,
        related_name="allowed_surgery_types", verbose_name="Quirofano"
    )
    surgery_classification = models.CharField(
        max_length=20, choices=SurgeryClassification.choices,
        verbose_name="Clasificacion de Cirugia"
    )
    is_allowed = models.BooleanField(default=True, verbose_name="Permitido")
    notes = models.CharField(max_length=200, blank=True, verbose_name="Notas")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["operating_room", "surgery_classification"]
        verbose_name = "Tipo de Cirugia Permitido"
        verbose_name_plural = "Tipos de Cirugia Permitidos"
        unique_together = ("operating_room", "surgery_classification")

    def __str__(self):
        status = "Permitido" if self.is_allowed else "No permitido"
        return f"{self.operating_room.code} - {self.get_surgery_classification_display()} ({status})"


class OperatingRoomMaintenanceLog(models.Model):
    """Registro de mantenimiento del quirofano"""

    class MaintenanceType(models.TextChoices):
        PREVENTIVE = "PREVENTIVE", "Preventivo"
        CORRECTIVE = "CORRECTIVE", "Correctivo"
        CLEANING = "CLEANING", "Limpieza Profunda"
        STERILIZATION = "STERILIZATION", "Esterilizacion"
        CALIBRATION = "CALIBRATION", "Calibracion"
        INSPECTION = "INSPECTION", "Inspeccion"

    operating_room = models.ForeignKey(
        OperatingRoom, on_delete=models.CASCADE,
        related_name="maintenance_logs", verbose_name="Quirofano"
    )
    maintenance_type = models.CharField(
        max_length=20, choices=MaintenanceType.choices,
        verbose_name="Tipo de Mantenimiento"
    )
    description = models.TextField(verbose_name="Descripcion")
    performed_by = models.CharField(max_length=100, verbose_name="Realizado por")
    performed_at = models.DateTimeField(verbose_name="Fecha/Hora")
    duration_minutes = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Duracion (min)"
    )
    cost = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        verbose_name="Costo"
    )
    next_scheduled = models.DateField(null=True, blank=True, verbose_name="Proximo Programado")
    notes = models.TextField(blank=True, verbose_name="Notas")
    created_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL,
        null=True, blank=True, verbose_name="Registrado por"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-performed_at"]
        verbose_name = "Registro de Mantenimiento"
        verbose_name_plural = "Registros de Mantenimiento"

    def __str__(self):
        return f"{self.operating_room.code} - {self.get_maintenance_type_display()} ({self.performed_at.date()})"


class OperatingRoomStaffRole(models.TextChoices):
    COORDINATOR = "COORDINATOR", "Coordinador Quirurgico"
    HEAD_NURSE = "HEAD_NURSE", "Enfermera Jefe"
    INSTRUMENTIST = "INSTRUMENTIST", "Instrumentista"
    CIRCULATING = "CIRCULATING", "Enfermera Circulante"
    ANESTHESIA_TECH = "ANESTHESIA_TECH", "Tecnico Anestesia"
    SURGICAL_TECH = "SURGICAL_TECH", "Tecnico Quirurgico"
    BIOMEDICAL = "BIOMEDICAL", "Ingeniero Biomedico"
    OTHER = "OTHER", "Otro"


class OperatingRoomStaff(models.Model):
    """Personal asignado habitualmente al quirofano"""

    operating_room = models.ForeignKey(
        OperatingRoom, on_delete=models.CASCADE,
        related_name="staff_team", verbose_name="Quirofano"
    )
    staff = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.CASCADE,
        related_name="assigned_operating_rooms", verbose_name="Personal"
    )
    role = models.CharField(
        max_length=20, choices=OperatingRoomStaffRole.choices,
        verbose_name="Rol"
    )
    is_primary = models.BooleanField(default=False, verbose_name="Principal")
    shift = models.CharField(max_length=50, blank=True, verbose_name="Turno")
    notes = models.CharField(max_length=200, blank=True, verbose_name="Notas")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["operating_room", "role"]
        verbose_name = "Personal de Quirofano"
        verbose_name_plural = "Personal de Quirofano"
        unique_together = ("operating_room", "staff", "role")

    def __str__(self):
        return f"{self.operating_room.code} - {self.staff} ({self.get_role_display()})"


class SurgeryType(models.TextChoices):
    ELECTIVE = "ELECTIVE", "Electiva"
    URGENT = "URGENT", "Urgente"
    EMERGENCY = "EMERGENCY", "Emergencia"
    AMBULATORY = "AMBULATORY", "Ambulatoria"


class SurgeryStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Programada"
    IN_PREOP = "IN_PREOP", "En Sala Preoperatoria"
    IN_TRANSFER = "IN_TRANSFER", "En Traslado a Quirofano"
    IN_OR = "IN_OR", "En Quirofano"
    IN_URPA = "IN_URPA", "En URPA"
    IN_ROOM = "IN_ROOM", "En Habitacion"
    COMPLETED = "COMPLETED", "Completada/Alta"
    CANCELLED = "CANCELLED", "Cancelada"
    POSTPONED = "POSTPONED", "Pospuesta"
    # Mantener compatibilidad con estados anteriores
    PREOP = "PREOP", "En Preparacion"  # Alias para IN_PREOP
    RECOVERY = "RECOVERY", "En Recuperacion"  # Alias para IN_URPA


class SurgeryPriority(models.TextChoices):
    NORMAL = "NORMAL", "Normal"
    HIGH = "HIGH", "Alta"
    CRITICAL = "CRITICAL", "Critica"


class Surgery(models.Model):
    """Cirugia programada"""
    # Paciente
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.PROTECT,
        related_name="surgeries", verbose_name="Paciente"
    )
    # Procedimiento
    procedure_name = models.CharField(max_length=200, verbose_name="Procedimiento")
    procedure_code = models.CharField(max_length=20, blank=True, verbose_name="Codigo CIE-10")
    diagnosis = models.TextField(verbose_name="Diagnostico")
    laterality = models.CharField(
        max_length=20, blank=True, verbose_name="Lateralidad",
        help_text="Izquierda, Derecha, Bilateral, N/A"
    )
    surgery_type = models.CharField(
        max_length=20, choices=SurgeryType.choices,
        default=SurgeryType.ELECTIVE, verbose_name="Tipo"
    )
    priority = models.CharField(
        max_length=20, choices=SurgeryPriority.choices,
        default=SurgeryPriority.NORMAL, verbose_name="Prioridad"
    )
    # Programacion
    operating_room = models.ForeignKey(
        OperatingRoom, on_delete=models.PROTECT,
        related_name="surgeries", verbose_name="Quirofano"
    )
    scheduled_date = models.DateField(verbose_name="Fecha Programada")
    scheduled_start = models.TimeField(verbose_name="Hora Inicio")
    estimated_duration = models.PositiveIntegerField(
        default=60, verbose_name="Duracion Estimada (min)"
    )
    # Equipo quirurgico principal
    surgeon = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.PROTECT,
        related_name="surgeries_as_surgeon", verbose_name="Cirujano Principal"
    )
    anesthesiologist = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="surgeries_as_anesthesiologist", verbose_name="Anestesiologo"
    )
    # Estado
    status = models.CharField(
        max_length=20, choices=SurgeryStatus.choices,
        default=SurgeryStatus.SCHEDULED, verbose_name="Estado"
    )
    # Consentimiento
    consent_signed = models.BooleanField(default=False, verbose_name="Consentimiento Firmado")
    consent_signed_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha Firma")
    consent_file = models.FileField(upload_to='consents/', null=True, blank=True, verbose_name="Archivo de Consentimiento")
    # Tiempos reales
    actual_start = models.DateTimeField(null=True, blank=True, verbose_name="Inicio Real")
    actual_end = models.DateTimeField(null=True, blank=True, verbose_name="Fin Real")
    # Notas
    preop_notes = models.TextField(blank=True, verbose_name="Notas Preoperatorias")
    intraop_notes = models.TextField(blank=True, verbose_name="Notas Intraoperatorias")
    postop_notes = models.TextField(blank=True, verbose_name="Notas Postoperatorias")
    anesthesia_notes = models.TextField(blank=True, verbose_name="Notas de Anestesia")
    complications = models.TextField(blank=True, verbose_name="Complicaciones")
    # Requisitos especiales
    requires_blood = models.BooleanField(default=False, verbose_name="Requiere Sangre")
    blood_units = models.PositiveIntegerField(default=0, verbose_name="Unidades de Sangre")
    requires_icu = models.BooleanField(default=False, verbose_name="Requiere UCI Postop")
    special_equipment = models.TextField(blank=True, verbose_name="Equipo Especial")
    # Relaciones
    episode = models.ForeignKey(
        "episodes.CareEpisode", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="surgeries", verbose_name="Episodio"
    )
    room_allotment = models.ForeignKey(
        "rooms.RoomAllotment", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="surgeries", verbose_name="Asignacion de Habitacion"
    )
    # Unidades del flujo quirurgico
    preop_unit = models.ForeignKey(
        "departments.DepartmentUnit", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="surgeries_preop", verbose_name="Sala Preoperatoria",
        help_text="Unidad donde el paciente espera antes de entrar al quirofano"
    )
    recovery_unit = models.ForeignKey(
        "departments.DepartmentUnit", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="surgeries_recovery", verbose_name="Unidad URPA",
        help_text="Unidad de Recuperacion Post-Anestesica"
    )
    # Metadata
    created_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="created_surgeries", verbose_name="Creado por"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_date", "scheduled_start"]
        verbose_name = "Cirugia"
        verbose_name_plural = "Cirugias"
        indexes = [
            models.Index(fields=["scheduled_date", "status"]),
            models.Index(fields=["surgeon", "scheduled_date"]),
            models.Index(fields=["patient", "status"]),
            models.Index(fields=["operating_room", "scheduled_date"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"CX-{self.pk:04d} - {self.procedure_name} ({self.patient})"

    @property
    def scheduled_end(self):
        """Hora estimada de fin"""
        from datetime import datetime, timedelta
        dt = datetime.combine(self.scheduled_date, self.scheduled_start)
        end_dt = dt + timedelta(minutes=self.estimated_duration)
        return end_dt.time()

    @property
    def actual_duration(self):
        """Duracion real en minutos"""
        if self.actual_start and self.actual_end:
            delta = self.actual_end - self.actual_start
            return int(delta.total_seconds() / 60)
        return None

    def _is_staff_on_shift(self, staff, date, time):
        """Check if staff is on shift for given date and time."""
        if not staff or not staff.job_position:
            return False

        job = staff.job_position
        if not job.is_active or not job.shift_start_time or not job.shift_end_time:
            return False

        # Check work days
        day_mapping = {0: 'MON', 1: 'TUE', 2: 'WED', 3: 'THU', 4: 'FRI', 5: 'SAT', 6: 'SUN'}
        day_code = day_mapping[date.weekday()]
        work_days = (job.work_days or '').upper()
        if work_days and day_code not in work_days:
            return False

        # Check time within shift
        start = job.shift_start_time
        end = job.shift_end_time

        # Handle overnight shifts (e.g., 22:00 - 06:00)
        if start > end:
            return time >= start or time <= end
        else:
            return start <= time <= end

    def clean(self):
        from staff.models import StaffType
        # Validar que el cirujano sea doctor
        if self.surgeon and self.surgeon.staff_type != StaffType.DOCTOR:
            raise ValidationError({
                "surgeon": "El cirujano debe ser un medico."
            })
        # Validar que el anestesiologo sea doctor
        if self.anesthesiologist and self.anesthesiologist.staff_type != StaffType.DOCTOR:
            raise ValidationError({
                "anesthesiologist": "El anestesiologo debe ser un medico."
            })

        # Solo validar turnos al crear o modificar cirujano/fecha/hora (no al cambiar estado)
        is_new = self.pk is None
        if is_new:
            # Validar que el cirujano esté en turno durante la cirugía
            if self.surgeon and self.scheduled_date and self.scheduled_start:
                if not self._is_staff_on_shift(self.surgeon, self.scheduled_date, self.scheduled_start):
                    surgeon_name = self.surgeon.user.get_full_name() if self.surgeon.user else f"{self.surgeon.first_name} {self.surgeon.last_name}"
                    raise ValidationError({
                        "surgeon": f"El cirujano {surgeon_name} no tiene turno asignado para la fecha y hora programada."
                    })

            # Validar que el anestesiólogo esté en turno durante la cirugía
            if self.anesthesiologist and self.scheduled_date and self.scheduled_start:
                if not self._is_staff_on_shift(self.anesthesiologist, self.scheduled_date, self.scheduled_start):
                    anesth_name = self.anesthesiologist.user.get_full_name() if self.anesthesiologist.user else f"{self.anesthesiologist.first_name} {self.anesthesiologist.last_name}"
                    raise ValidationError({
                        "anesthesiologist": f"El anestesiólogo {anesth_name} no tiene turno asignado para la fecha y hora programada."
                    })

    def save(self, *args, **kwargs):
        # Skip full_clean on status changes to avoid re-validating shifts
        skip_validation = kwargs.pop('skip_validation', False)
        if not skip_validation:
            self.full_clean()
        return super().save(*args, **kwargs)


class SurgeryTeamRole(models.TextChoices):
    ASSISTANT_SURGEON = "ASSISTANT", "Cirujano Ayudante"
    ANESTHESIOLOGIST = "ANESTH", "Anestesiologo"
    INSTRUMENTIST = "INSTRUM", "Instrumentista"
    CIRCULATING = "CIRCUL", "Enfermera Circulante"
    ANESTHESIA_TECH = "ANESTH_TECH", "Tecnico Anestesia"
    OTHER = "OTHER", "Otro"


class SurgeryTeamMember(models.Model):
    """Miembro del equipo quirurgico"""
    surgery = models.ForeignKey(
        Surgery, on_delete=models.CASCADE,
        related_name="team_members", verbose_name="Cirugia"
    )
    staff = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.PROTECT,
        related_name="surgery_team_assignments", verbose_name="Personal"
    )
    role = models.CharField(
        max_length=20, choices=SurgeryTeamRole.choices,
        verbose_name="Rol"
    )
    notes = models.CharField(max_length=200, blank=True, verbose_name="Notas")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["surgery", "role"]
        verbose_name = "Miembro Equipo Quirurgico"
        verbose_name_plural = "Miembros Equipo Quirurgico"
        unique_together = ("surgery", "staff", "role")

    def _is_staff_on_shift(self, staff, date, time):
        """Check if staff is on shift for given date and time."""
        if not staff or not staff.job_position:
            return False

        job = staff.job_position
        if not job.is_active or not job.shift_start_time or not job.shift_end_time:
            return False

        # Check work days
        day_mapping = {0: 'MON', 1: 'TUE', 2: 'WED', 3: 'THU', 4: 'FRI', 5: 'SAT', 6: 'SUN'}
        day_code = day_mapping[date.weekday()]
        work_days = (job.work_days or '').upper()
        if work_days and day_code not in work_days:
            return False

        # Check time within shift
        start = job.shift_start_time
        end = job.shift_end_time

        # Handle overnight shifts (e.g., 22:00 - 06:00)
        if start > end:
            return time >= start or time <= end
        else:
            return start <= time <= end

    def clean(self):
        # Validar que el miembro del equipo esté en turno durante la cirugía
        if self.staff and self.surgery and self.surgery.scheduled_date and self.surgery.scheduled_start:
            if not self._is_staff_on_shift(self.staff, self.surgery.scheduled_date, self.surgery.scheduled_start):
                staff_name = self.staff.user.get_full_name() if self.staff.user else f"{self.staff.first_name} {self.staff.last_name}"
                raise ValidationError({
                    "staff": f"{staff_name} no tiene turno asignado para la fecha y hora de la cirugía."
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.staff} - {self.get_role_display()}"


class PreopChecklistItem(models.TextChoices):
    # Items estandar predefinidos
    CONSENT = "CONSENT", "Consentimiento informado firmado"
    FASTING = "FASTING", "Ayuno verificado (8+ horas)"
    LABS = "LABS", "Examenes de laboratorio revisados"
    IMAGING = "IMAGING", "Estudios de imagen revisados"
    ALLERGIES = "ALLERGIES", "Alergias documentadas"
    BLOOD_TYPE = "BLOOD_TYPE", "Grupo sanguineo verificado"
    BLOOD_AVAILABLE = "BLOOD_AVAIL", "Sangre disponible (si aplica)"
    IV_ACCESS = "IV_ACCESS", "Acceso venoso"
    SITE_MARKED = "SITE_MARK", "Sitio quirurgico marcado"
    PATIENT_ID = "PATIENT_ID", "Identidad del paciente verificada"
    PREOP_MEDS = "PREOP_MEDS", "Medicacion preanestesica"
    HAIR_REMOVAL = "HAIR", "Tricotomia realizada"
    VITALS = "VITALS", "Signos vitales registrados"
    # Item personalizado
    CUSTOM = "CUSTOM", "Item personalizado"


class SurgeryChecklist(models.Model):
    """Checklist preoperatorio"""
    surgery = models.ForeignKey(
        Surgery, on_delete=models.CASCADE,
        related_name="checklist_items", verbose_name="Cirugia"
    )
    item = models.CharField(
        max_length=20, choices=PreopChecklistItem.choices,
        verbose_name="Item"
    )
    custom_text = models.CharField(
        max_length=200, blank=True, verbose_name="Texto personalizado",
        help_text="Texto para items personalizados"
    )
    completed = models.BooleanField(default=False, verbose_name="Completado")
    completed_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="completed_surgery_checklist_items", verbose_name="Completado por"
    )
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha")
    notes = models.CharField(max_length=200, blank=True, verbose_name="Notas")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["surgery", "item", "custom_text"]
        verbose_name = "Item Checklist Cirugia"
        verbose_name_plural = "Items Checklist Cirugia"

    def __str__(self):
        status = "OK" if self.completed else "Pendiente"
        return f"{self.get_item_display()} - {status}"

    def get_item_display(self):
        """Retorna el texto del item (personalizado o estandar)"""
        if self.item == PreopChecklistItem.CUSTOM and self.custom_text:
            return self.custom_text
        return dict(PreopChecklistItem.choices).get(self.item, self.item)

    def mark_completed(self, user):
        """Marcar item como completado"""
        from django.utils import timezone
        self.completed = True
        self.completed_by = user
        self.completed_at = timezone.now()
        self.save()


class SurgeryAuditLog(models.Model):
    """Historial de auditoría para cirugías - registra todas las acciones"""

    class ActionType(models.TextChoices):
        CREATED = 'CREATED', 'Cirugía creada'
        STATUS_CHANGED = 'STATUS_CHANGED', 'Estado cambiado'
        EDITED = 'EDITED', 'Cirugía editada'
        CONSENT_UPLOADED = 'CONSENT_UPLOADED', 'Consentimiento subido'
        CONSENT_SIGNED = 'CONSENT_SIGNED', 'Consentimiento firmado'
        CHECKLIST_COMPLETED = 'CHECKLIST_COMPLETED', 'Item checklist completado'
        CHECKLIST_UNCOMPLETED = 'CHECKLIST_UNCOMPLETED', 'Item checklist desmarcado'
        TEAM_ADDED = 'TEAM_ADDED', 'Miembro agregado al equipo'
        TEAM_REMOVED = 'TEAM_REMOVED', 'Miembro removido del equipo'
        ROOM_ASSIGNED = 'ROOM_ASSIGNED', 'Habitación asignada'
        NOTES_UPDATED = 'NOTES_UPDATED', 'Notas actualizadas'
        CANCELLED = 'CANCELLED', 'Cirugía cancelada'
        POSTPONED = 'POSTPONED', 'Cirugía pospuesta'

    surgery = models.ForeignKey(
        Surgery, on_delete=models.CASCADE,
        related_name='audit_logs', verbose_name="Cirugía"
    )
    action = models.CharField(
        max_length=30, choices=ActionType.choices,
        verbose_name="Acción"
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, verbose_name="Realizado por"
    )
    timestamp = models.DateTimeField(auto_now_add=True, verbose_name="Fecha/Hora")
    old_value = models.TextField(blank=True, verbose_name="Valor anterior")
    new_value = models.TextField(blank=True, verbose_name="Valor nuevo")
    details = models.TextField(blank=True, verbose_name="Detalles")
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name="IP")

    class Meta:
        ordering = ["-timestamp"]
        verbose_name = "Registro de Auditoría"
        verbose_name_plural = "Registros de Auditoría"

    def __str__(self):
        user = self.performed_by.get_full_name() if self.performed_by else "Sistema"
        return f"{self.get_action_display()} - {user} - {self.timestamp.strftime('%d/%m/%Y %H:%M')}"

    @classmethod
    def log(cls, surgery, action, user=None, old_value='', new_value='', details='', request=None):
        """Método helper para crear un registro de auditoría"""
        ip_address = None
        if request:
            x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
            if x_forwarded_for:
                ip_address = x_forwarded_for.split(',')[0]
            else:
                ip_address = request.META.get('REMOTE_ADDR')

        return cls.objects.create(
            surgery=surgery,
            action=action,
            performed_by=user,
            old_value=str(old_value) if old_value else '',
            new_value=str(new_value) if new_value else '',
            details=details,
            ip_address=ip_address
        )
