from django.db import models
from django.core.exceptions import ValidationError


class RoomType(models.TextChoices):
    GENERAL = "GENERAL", "General"
    PRIVATE = "PRIVATE", "Privada"
    SEMI_PRIVATE = "SEMI_PRIVATE", "Semi-privada"
    ICU = "ICU", "UCI"
    RECOVERY = "RECOVERY", "Recuperacion"
    DELUXE = "DELUXE", "Deluxe"
    VIP = "VIP", "VIP"
    EMERGENCY = "EMERGENCY", "Emergencia"
    MATERNITY = "MATERNITY", "Maternidad"
    PEDIATRIC = "PEDIATRIC", "Pediatria"


class RoomStatus(models.TextChoices):
    AVAILABLE = "AVAILABLE", "Disponible"
    OCCUPIED = "OCCUPIED", "Ocupada"
    MAINTENANCE = "MAINTENANCE", "Mantenimiento"
    CLEANING = "CLEANING", "Limpieza"
    RESERVED = "RESERVED", "Reservada"


class AllotmentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Activo"
    DISCHARGED = "DISCHARGED", "Alta"
    TRANSFERRED = "TRANSFERRED", "Transferido"
    CANCELLED = "CANCELLED", "Cancelado"


class Room(models.Model):
    """Hospital room for patient stays"""
    room_number = models.CharField(max_length=20, unique=True, verbose_name="Numero de Habitacion")
    room_type = models.CharField(
        max_length=20, choices=RoomType.choices,
        default=RoomType.GENERAL, verbose_name="Tipo"
    )
    floor = models.PositiveIntegerField(default=1, verbose_name="Piso")
    department = models.ForeignKey(
        "departments.Department", on_delete=models.PROTECT,
        related_name="hospital_rooms", verbose_name="Departamento"
    )
    capacity = models.PositiveIntegerField(default=1, verbose_name="Capacidad")
    occupied_beds = models.PositiveIntegerField(default=0, verbose_name="Camas Ocupadas")
    price_per_day = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        verbose_name="Precio por Dia"
    )
    status = models.CharField(
        max_length=20, choices=RoomStatus.choices,
        default=RoomStatus.AVAILABLE, verbose_name="Estado"
    )
    # Facilities
    has_tv = models.BooleanField(default=False, verbose_name="TV")
    has_ac = models.BooleanField(default=False, verbose_name="Aire Acondicionado")
    has_wifi = models.BooleanField(default=False, verbose_name="WiFi")
    has_bathroom = models.BooleanField(default=True, verbose_name="Bano Privado")
    has_phone = models.BooleanField(default=False, verbose_name="Telefono")
    has_fridge = models.BooleanField(default=False, verbose_name="Refrigerador")

    description = models.TextField(blank=True, verbose_name="Descripcion")
    notes = models.TextField(blank=True, verbose_name="Notas")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["floor", "room_number"]
        verbose_name = "Habitacion"
        verbose_name_plural = "Habitaciones"
        indexes = [
            models.Index(fields=["status", "room_type"]),
            models.Index(fields=["department", "status"]),
            models.Index(fields=["floor"]),
        ]

    def __str__(self):
        return f"{self.room_number} - {self.get_room_type_display()}"

    @property
    def is_available(self):
        return self.status == RoomStatus.AVAILABLE and self.occupied_beds < self.capacity

    @property
    def available_beds(self):
        return self.capacity - self.occupied_beds

    @property
    def facilities_list(self):
        """Return list of available facilities"""
        facilities = []
        if self.has_tv:
            facilities.append("TV")
        if self.has_ac:
            facilities.append("A/C")
        if self.has_wifi:
            facilities.append("WiFi")
        if self.has_bathroom:
            facilities.append("Bano")
        if self.has_phone:
            facilities.append("Telefono")
        if self.has_fridge:
            facilities.append("Refrigerador")
        return facilities

    def update_occupancy(self):
        """Update occupied_beds count based on active allotments"""
        active_count = self.allotments.filter(status=AllotmentStatus.ACTIVE).count()
        self.occupied_beds = active_count
        if self.occupied_beds >= self.capacity:
            self.status = RoomStatus.OCCUPIED
        elif self.occupied_beds == 0 and self.status == RoomStatus.OCCUPIED:
            self.status = RoomStatus.AVAILABLE
        self.save(update_fields=["occupied_beds", "status", "updated_at"])


class RoomAllotment(models.Model):
    """Patient room assignment/allotment"""
    room = models.ForeignKey(
        Room, on_delete=models.PROTECT,
        related_name="allotments", verbose_name="Habitacion"
    )
    bed_number = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Numero de Cama",
        help_text="Cama especifica dentro de la habitacion (1 hasta la capacidad)"
    )
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.PROTECT,
        related_name="room_allotments", verbose_name="Paciente"
    )
    department = models.ForeignKey(
        "departments.Department", on_delete=models.PROTECT,
        related_name="room_allotments", verbose_name="Departamento"
    )
    attending_doctor = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="patient_room_allotments", verbose_name="Medico Tratante",
        help_text="Especialista responsable del tratamiento del paciente"
    )
    floor_doctor = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="floor_patient_allotments", verbose_name="Medico de Piso",
        help_text="Hospitalista encargado del seguimiento diario"
    )
    # Alias for backwards compatibility
    @property
    def doctor(self):
        return self.attending_doctor

    @doctor.setter
    def doctor(self, value):
        self.attending_doctor = value
    # Dates
    allotment_date = models.DateTimeField(verbose_name="Fecha de Asignacion")
    expected_discharge = models.DateTimeField(
        null=True, blank=True, verbose_name="Alta Esperada"
    )
    actual_discharge = models.DateTimeField(
        null=True, blank=True, verbose_name="Alta Real"
    )
    # Status and billing
    status = models.CharField(
        max_length=20, choices=AllotmentStatus.choices,
        default=AllotmentStatus.ACTIVE, verbose_name="Estado"
    )
    daily_rate = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        verbose_name="Tarifa Diaria"
    )
    # Related records
    episode = models.ForeignKey(
        "episodes.CareEpisode", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="room_allotments", verbose_name="Episodio"
    )
    invoice = models.ForeignKey(
        "billing.Invoice", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="room_allotments", verbose_name="Factura"
    )
    # Metadata
    reason = models.TextField(blank=True, verbose_name="Motivo de Ingreso")
    notes = models.TextField(blank=True, verbose_name="Notas")
    created_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="created_room_allotments", verbose_name="Creado por"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-allotment_date"]
        verbose_name = "Asignacion de Habitacion"
        verbose_name_plural = "Asignaciones de Habitacion"
        indexes = [
            models.Index(fields=["status", "allotment_date"]),
            models.Index(fields=["patient", "status"]),
            models.Index(fields=["room", "status"]),
        ]

    def __str__(self):
        return f"{self.patient} - {self.room.room_number}"

    def clean(self):
        if self.room and self.department and self.room.department_id != self.department_id:
            raise ValidationError({
                "department": "El departamento debe coincidir con el de la habitacion."
            })
        # Check room availability for new allotments
        if not self.pk and self.room:
            if not self.room.is_available:
                raise ValidationError({
                    "room": "La habitacion no tiene camas disponibles."
                })

    def _assign_bed_number(self):
        """Assign the first free bed number in the room (1..capacity)."""
        if not self.room_id:
            return
        # Beds already taken by other ACTIVE allotments in this room
        taken = set(
            RoomAllotment.objects.filter(
                room=self.room, status=AllotmentStatus.ACTIVE
            ).exclude(pk=self.pk).values_list("bed_number", flat=True)
        )
        taken.discard(None)
        for n in range(1, (self.room.capacity or 1) + 1):
            if n not in taken:
                self.bed_number = n
                return
        # Fallback: no free bed found, leave as-is

    def save(self, *args, skip_validation=False, **kwargs):
        # Set daily rate from room if not specified
        if not self.daily_rate and self.room:
            self.daily_rate = self.room.price_per_day
        # Set department from room if not specified
        if not self.department_id and self.room:
            self.department = self.room.department
        # Assign a bed number for active allotments that don't have one
        if self.status == AllotmentStatus.ACTIVE and not self.bed_number and self.room_id:
            self._assign_bed_number()

        # full_clean validates the whole object (creation-style); skip it for
        # partial status updates like discharge to avoid spurious 500 errors.
        if not skip_validation:
            self.full_clean()
        is_new = self.pk is None
        result = super().save(*args, **kwargs)

        # Update room occupancy
        if is_new or 'status' in (kwargs.get('update_fields') or []):
            self.room.update_occupancy()

        return result

    def discharge(self, user=None):
        """Discharge patient from room.

        Also discharges any other active allotment for the same patient so a
        discharged patient never keeps occupying a bed elsewhere.
        """
        from django.utils import timezone
        now = timezone.now()
        self.status = AllotmentStatus.DISCHARGED
        self.actual_discharge = now
        self.save(update_fields=["status", "actual_discharge", "updated_at"], skip_validation=True)
        self.room.update_occupancy()
        log_room_movement(self.room, self.patient, RoomMovementType.DISCHARGE,
                          user=user, occurred_at=now, allotment=self, bed_number=self.bed_number)

        # Safeguard: discharge any other active allotment of the same patient
        others = RoomAllotment.objects.filter(
            patient=self.patient, status=AllotmentStatus.ACTIVE
        ).exclude(pk=self.pk).select_related('room')
        affected_rooms = set()
        for other in others:
            other.status = AllotmentStatus.DISCHARGED
            other.actual_discharge = now
            other.save(update_fields=["status", "actual_discharge", "updated_at"], skip_validation=True)
            log_room_movement(other.room, other.patient, RoomMovementType.DISCHARGE,
                              user=user, occurred_at=now, allotment=other, bed_number=other.bed_number)
            affected_rooms.add(other.room)
        for room in affected_rooms:
            room.update_occupancy()

    def ensure_stay_invoice(self, user=None):
        """Create (if needed) the single invoice for this hospital stay and
        link it to the allotment. All charges during the stay go to it."""
        from billing.models import Invoice, InvoiceStatus
        if self.invoice_id and self.invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.ISSUED):
            return self.invoice
        invoice = Invoice.objects.create(
            patient=self.patient,
            department=self.department or self.room.department,
            episode=self.episode,
            status=InvoiceStatus.DRAFT,
            notes=f"Cuenta de hospitalizacion - Habitacion {self.room.room_number}",
        )
        self.invoice = invoice
        super(RoomAllotment, self).save(update_fields=['invoice', 'updated_at'])
        return invoice

    @property
    def days_stayed(self):
        """Calculate number of days stayed"""
        from django.utils import timezone
        end_date = self.actual_discharge or timezone.now()
        delta = end_date - self.allotment_date
        return max(1, delta.days)

    @property
    def total_room_charge(self):
        """Calculate total room charge"""
        return self.daily_rate * self.days_stayed


class ShiftType(models.TextChoices):
    MORNING = "MORNING", "Mañana (6:00 - 14:00)"
    EVENING = "EVENING", "Tarde (14:00 - 22:00)"
    NIGHT = "NIGHT", "Noche (22:00 - 6:00)"


class FloorShift(models.Model):
    """
    Turno de guardia por piso/departamento.
    Define qué médico y enfermeras están de turno en un piso específico.
    """
    department = models.ForeignKey(
        "departments.Department", on_delete=models.PROTECT,
        related_name="floor_shifts", verbose_name="Departamento"
    )
    floor = models.PositiveIntegerField(verbose_name="Piso")
    date = models.DateField(verbose_name="Fecha")
    shift_type = models.CharField(
        max_length=20, choices=ShiftType.choices,
        verbose_name="Tipo de Turno"
    )
    # Médico de guardia del piso
    on_duty_doctor = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.PROTECT,
        related_name="floor_shifts_as_doctor", verbose_name="Medico de Guardia",
        help_text="Médico responsable del piso durante este turno"
    )
    # Enfermera jefe del turno (opcional)
    head_nurse = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="floor_shifts_as_head_nurse", verbose_name="Enfermera Jefe",
        help_text="Enfermera supervisora del turno"
    )
    # Enfermeras asignadas al turno
    nurses = models.ManyToManyField(
        "staff.MedicalStaff",
        related_name="floor_shifts_as_nurse", verbose_name="Enfermeras",
        blank=True,
        help_text="Enfermeras asignadas a este turno"
    )
    notes = models.TextField(blank=True, verbose_name="Notas")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="created_floor_shifts", verbose_name="Creado por"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "floor", "shift_type"]
        verbose_name = "Turno de Piso"
        verbose_name_plural = "Turnos de Piso"
        unique_together = ("department", "floor", "date", "shift_type")
        indexes = [
            models.Index(fields=["date", "shift_type"]),
            models.Index(fields=["department", "floor", "date"]),
            models.Index(fields=["on_duty_doctor", "date"]),
        ]

    def __str__(self):
        return f"Piso {self.floor} - {self.department.name} - {self.date} ({self.get_shift_type_display()})"

    def clean(self):
        from staff.models import StaffType
        # Validar que el médico de guardia sea médico
        if self.on_duty_doctor and self.on_duty_doctor.staff_type != StaffType.DOCTOR:
            raise ValidationError({
                "on_duty_doctor": "El médico de guardia debe ser un médico."
            })
        # Validar que la enfermera jefe sea enfermera
        if self.head_nurse and self.head_nurse.staff_type != StaffType.NURSE:
            raise ValidationError({
                "head_nurse": "La enfermera jefe debe ser personal de enfermería."
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @classmethod
    def get_current_shift_type(cls):
        """Determina el tipo de turno actual basado en la hora"""
        from django.utils import timezone
        now = timezone.localtime()
        hour = now.hour
        if 6 <= hour < 14:
            return ShiftType.MORNING
        elif 14 <= hour < 22:
            return ShiftType.EVENING
        else:
            return ShiftType.NIGHT

    @classmethod
    def get_current_shift(cls, department_id, floor):
        """Obtiene el turno actual para un piso y departamento"""
        from django.utils import timezone
        today = timezone.localtime().date()
        shift_type = cls.get_current_shift_type()
        return cls.objects.filter(
            department_id=department_id,
            floor=floor,
            date=today,
            shift_type=shift_type,
            is_active=True
        ).first()


class ShiftNurseAssignment(models.Model):
    """
    Asignación de enfermera a pacientes durante un turno específico.
    Una enfermera puede tener varios pacientes asignados por turno.
    """
    shift = models.ForeignKey(
        FloorShift, on_delete=models.CASCADE,
        related_name="shift_nurse_assignments", verbose_name="Turno"
    )
    nurse = models.ForeignKey(
        "staff.MedicalStaff", on_delete=models.PROTECT,
        related_name="shift_patient_assignments", verbose_name="Enfermera"
    )
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.PROTECT,
        related_name="shift_nurse_assignments", verbose_name="Paciente"
    )
    room_allotment = models.ForeignKey(
        RoomAllotment, on_delete=models.CASCADE,
        related_name="shift_nurse_assignments", verbose_name="Asignacion de Habitacion"
    )
    notes = models.TextField(blank=True, verbose_name="Notas del Turno")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["shift", "nurse"]
        verbose_name = "Asignacion Enfermera-Paciente (Turno)"
        verbose_name_plural = "Asignaciones Enfermera-Paciente (Turno)"
        unique_together = ("shift", "patient")  # Un paciente solo tiene una enfermera por turno
        indexes = [
            models.Index(fields=["shift", "nurse"]),
            models.Index(fields=["patient"]),
        ]

    def __str__(self):
        return f"{self.nurse} -> {self.patient} ({self.shift})"

    def clean(self):
        from staff.models import StaffType
        # Validar que sea enfermera
        if self.nurse and self.nurse.staff_type != StaffType.NURSE:
            raise ValidationError({
                "nurse": "Solo personal de enfermería puede ser asignado."
            })
        # Validar que la enfermera esté en el turno
        if self.shift and self.nurse:
            if not self.shift.nurses.filter(pk=self.nurse.pk).exists():
                raise ValidationError({
                    "nurse": "La enfermera debe estar asignada al turno."
                })
        # Validar que el paciente esté hospitalizado
        if self.room_allotment and self.room_allotment.status != AllotmentStatus.ACTIVE:
            raise ValidationError({
                "room_allotment": "El paciente debe estar hospitalizado activamente."
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


# Alias for backwards compatibility
NursePatientAssignment = ShiftNurseAssignment


class RoomMovementType(models.TextChoices):
    ADMISSION = "ADMISSION", "Ingreso a la habitacion"
    TO_SURGERY = "TO_SURGERY", "Salida a cirugia"
    TO_URPA = "TO_URPA", "Salida a URPA / recuperacion"
    RETURN = "RETURN", "Regreso a la habitacion"
    TRANSFER = "TRANSFER", "Traslado"
    DISCHARGE = "DISCHARGE", "Alta / salida de la habitacion"


class RoomMovement(models.Model):
    """Registro cronologico de movimientos del paciente en una habitacion:
    ingreso, salida a cirugia/URPA, regreso y alta. Permite ver el historial
    de ocupacion aunque el paciente entre y salga varias veces."""
    room = models.ForeignKey(
        Room, on_delete=models.CASCADE,
        related_name="movements", verbose_name="Habitacion"
    )
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.CASCADE,
        related_name="room_movements", verbose_name="Paciente"
    )
    allotment = models.ForeignKey(
        RoomAllotment, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="movements", verbose_name="Asignacion"
    )
    event_type = models.CharField(max_length=20, choices=RoomMovementType.choices)
    detail = models.CharField(max_length=255, blank=True)
    bed_number = models.PositiveSmallIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="room_movements_created"
    )
    occurred_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        indexes = [
            models.Index(fields=["room", "occurred_at"]),
            models.Index(fields=["patient", "occurred_at"]),
        ]

    def __str__(self):
        return f"{self.get_event_type_display()} - {self.patient} ({self.occurred_at:%d/%m %H:%M})"


def log_room_movement(room, patient, event_type, detail="", user=None,
                      occurred_at=None, allotment=None, bed_number=None):
    """Helper para registrar un movimiento de habitacion de forma segura."""
    try:
        from django.utils import timezone
        if room is None or patient is None:
            return None
        return RoomMovement.objects.create(
            room=room,
            patient=patient,
            allotment=allotment,
            event_type=event_type,
            detail=detail or "",
            bed_number=bed_number if bed_number is not None else getattr(allotment, 'bed_number', None),
            created_by=user,
            occurred_at=occurred_at or timezone.now(),
        )
    except Exception:
        return None
