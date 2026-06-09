from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from staff.models import MedicalStaff, StaffType
from users.models import UserRole


class DepartmentCareModel(models.TextChoices):
    ACUTE_CARE = "ACUTE_CARE", "Atencion aguda"
    DIAGNOSTIC = "DIAGNOSTIC", "Diagnostico"
    SPECIALTY = "SPECIALTY", "Especialidad"
    ADMINISTRATIVE = "ADMINISTRATIVE", "Administrativo"


class DepartmentStayModel(models.TextChoices):
    SHORT_STAY = "SHORT_STAY", "Corta estancia"
    LONG_STAY = "LONG_STAY", "Larga estancia"
    NONE = "NONE", "No aplica permanencia"


class RoomType(models.TextChoices):
    WAITING_ROOM = "WAITING_ROOM", "Sala de espera"
    CONSULT_ROOM = "CONSULT_ROOM", "Consultorio medico"
    RECEPTION = "RECEPTION", "Recepcion"
    CORRIDOR = "CORRIDOR", "Corredor"
    COMMON_ROOM = "COMMON_ROOM", "Sala comun"
    CLEANING_CLOSET = "CLEANING_CLOSET", "Armario de limpieza"
    BATHROOM = "BATHROOM", "Bano"
    GUARD_ROOM = "GUARD_ROOM", "Sala de guardia"
    NURSE_STATION = "NURSE_STATION", "Estacion de enfermeras"
    TRAUMA_CENTER = "TRAUMA_CENTER", "Centro de trauma"
    TRIAGE = "TRIAGE", "Triage"
    OBSERVATION = "OBSERVATION", "Observacion"
    ICU = "ICU", "UCI"
    WARD = "WARD", "Hospitalizacion"
    SURGERY = "SURGERY", "Quirofano"
    IMAGING = "IMAGING", "Imagen"
    LAB = "LAB", "Laboratorio"
    PHARMACY = "PHARMACY", "Farmacia"
    ADMIN = "ADMIN", "Administrativo"
    OTHER = "OTHER", "Otro"


class Department(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.SlugField(max_length=60, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    requires_chief = models.BooleanField(default=True)
    care_model = models.CharField(max_length=20, choices=DepartmentCareModel.choices, default=DepartmentCareModel.SPECIALTY)
    stay_model = models.CharField(max_length=20, choices=DepartmentStayModel.choices, default=DepartmentStayModel.NONE)
    max_capacity = models.PositiveIntegerField(default=0)
    head_doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="headed_departments",
        limit_choices_to={"staff_type": StaffType.DOCTOR},
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        indexes = [models.Index(fields=["code", "is_active"]), models.Index(fields=["care_model", "is_active"])]

    def clean(self):
        if self.requires_chief and not self.head_doctor:
            raise ValidationError({"head_doctor": "Este departamento requiere medico jefe."})
        if self.head_doctor and self.head_doctor.staff_type != StaffType.DOCTOR:
            raise ValidationError({"head_doctor": "El jefe del departamento debe ser medico."})
        if self.care_model == DepartmentCareModel.SPECIALTY and self.is_active:
            emergency_active = Department.objects.filter(code="emergencias", is_active=True).exclude(pk=self.pk).exists()
            if not emergency_active:
                raise ValidationError({"is_active": "Debe existir un servicio de urgencias activo antes de abrir una clinica especializada."})

    @property
    def current_occupancy(self) -> int:
        return self.patient_stays.filter(is_active=True).count()

    @property
    def occupancy_percent(self) -> float:
        if self.max_capacity <= 0:
            return 0
        return round((self.current_occupancy / self.max_capacity) * 100, 2)

    @property
    def is_over_capacity(self) -> bool:
        if self.max_capacity <= 0:
            return False
        return self.current_occupancy > self.max_capacity

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class DepartmentUnitType(models.TextChoices):
    CLINIC = "CLINIC", "Clinica de urgencias"
    HOSPITALIZATION = "HOSPITALIZATION", "Hospitalizacion/Observacion"
    # SURGERY eliminado - quirofanos son OperatingRoom, no unidades
    ICU = "ICU", "UCI"
    NICU = "NICU", "UCI Neonatal"
    RECOVERY = "RECOVERY", "URPA/Recuperacion"
    PREOP = "PREOP", "Sala Preoperatoria"
    RADIOLOGY = "RADIOLOGY", "Radiologia/Imagenes"
    LABORATORY = "LABORATORY", "Laboratorio"
    PHARMACY = "PHARMACY", "Farmacia"
    EMERGENCY = "EMERGENCY", "Urgencias"
    OUTPATIENT = "OUTPATIENT", "Consulta Externa"
    MATERNITY = "MATERNITY", "Maternidad"
    PEDIATRIC = "PEDIATRIC", "Pediatria"
    DIALYSIS = "DIALYSIS", "Dialisis"
    ONCOLOGY = "ONCOLOGY", "Oncologia"
    CARDIOLOGY = "CARDIOLOGY", "Cardiologia"
    OTHER = "OTHER", "Otro"


class UnitStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Activo"
    INACTIVE = "INACTIVE", "Inactivo"
    MAINTENANCE = "MAINTENANCE", "En Mantenimiento"
    TEMPORARILY_CLOSED = "TEMPORARILY_CLOSED", "Cerrado Temporalmente"
    UNDER_CONSTRUCTION = "UNDER_CONSTRUCTION", "En Construccion"


class GenderRestriction(models.TextChoices):
    NONE = "NONE", "Sin restriccion"
    MALE_ONLY = "MALE_ONLY", "Solo hombres"
    FEMALE_ONLY = "FEMALE_ONLY", "Solo mujeres"


class AgeRestriction(models.TextChoices):
    NONE = "NONE", "Sin restriccion"
    PEDIATRIC = "PEDIATRIC", "Pediatrico (0-17)"
    ADULT = "ADULT", "Adulto (18+)"
    GERIATRIC = "GERIATRIC", "Geriatrico (65+)"
    NEONATAL = "NEONATAL", "Neonatal (0-28 dias)"


class CareLevel(models.TextChoices):
    LEVEL_1 = "LEVEL_1", "Nivel 1 - Basico"
    LEVEL_2 = "LEVEL_2", "Nivel 2 - Intermedio"
    LEVEL_3 = "LEVEL_3", "Nivel 3 - Alta Complejidad"
    LEVEL_4 = "LEVEL_4", "Nivel 4 - Critico"


class ShiftBlock(models.TextChoices):
    DAY = "DAY", "Dia"
    NIGHT = "NIGHT", "Noche"
    ANY = "ANY", "Cualquiera"


class DepartmentUnit(models.Model):
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="units")
    name = models.CharField(max_length=120, verbose_name="Nombre")
    unit_type = models.CharField(
        max_length=30, choices=DepartmentUnitType.choices,
        default=DepartmentUnitType.OTHER, verbose_name="Tipo de Unidad"
    )
    floor = models.CharField(max_length=50, blank=True, verbose_name="Piso")
    section = models.CharField(max_length=100, blank=True, verbose_name="Seccion/Ala")
    description = models.TextField(blank=True, verbose_name="Descripcion")

    # Capacidad
    max_capacity = models.PositiveIntegerField(default=0, verbose_name="Capacidad Maxima")
    current_occupancy = models.PositiveIntegerField(default=0, verbose_name="Ocupacion Actual")

    # Responsable
    unit_head = models.ForeignKey(
        MedicalStaff, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="headed_units", verbose_name="Responsable de la Unidad"
    )

    # Horario de operacion
    operating_hours_start = models.TimeField(null=True, blank=True, verbose_name="Hora de Apertura")
    operating_hours_end = models.TimeField(null=True, blank=True, verbose_name="Hora de Cierre")
    operates_24_hours = models.BooleanField(default=False, verbose_name="Opera 24 horas")
    operates_weekends = models.BooleanField(default=True, verbose_name="Opera fines de semana")

    # Restricciones
    gender_restriction = models.CharField(
        max_length=20, choices=GenderRestriction.choices,
        default=GenderRestriction.NONE, verbose_name="Restriccion de Genero"
    )
    age_restriction = models.CharField(
        max_length=20, choices=AgeRestriction.choices,
        default=AgeRestriction.NONE, verbose_name="Restriccion de Edad"
    )
    care_level = models.CharField(
        max_length=20, choices=CareLevel.choices,
        default=CareLevel.LEVEL_1, verbose_name="Nivel de Atencion"
    )

    # Estado detallado
    status = models.CharField(
        max_length=30, choices=UnitStatus.choices,
        default=UnitStatus.ACTIVE, verbose_name="Estado"
    )

    # Contacto
    phone_extension = models.CharField(max_length=20, blank=True, verbose_name="Extension Telefonica")
    email = models.EmailField(blank=True, verbose_name="Email")

    # Notas adicionales
    special_requirements = models.TextField(blank=True, verbose_name="Requisitos Especiales")
    notes = models.TextField(blank=True, verbose_name="Notas")

    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("department__name", "name")
        unique_together = ("department", "name")
        indexes = [models.Index(fields=["department", "name"]), models.Index(fields=["is_active"])]

    def clean(self):
        if not self.department.is_active and self.is_active:
            raise ValidationError({"department": "No puedes activar una unidad en un departamento inactivo."})
        # Solo validar requirements si la unidad ya existe (tiene PK)
        if self.is_active and self.pk:
            requirements = self.staff_requirements.filter(is_required=True)
            if requirements.exists():
                from django.utils import timezone

                now = timezone.now()
                missing = []
                for requirement in requirements:
                    queryset = DepartmentStaffShift.objects.filter(
                        unit=self,
                        staff__staff_type=requirement.staff_type,
                        status__in=[StaffShiftStatus.SCHEDULED, StaffShiftStatus.IN_PROGRESS],
                        ends_at__gte=now,
                    )
                    if requirement.shift_block != ShiftBlock.ANY:
                        queryset = queryset.filter(shift_block=requirement.shift_block)
                    if queryset.count() < requirement.min_count:
                        missing.append(f"{requirement.staff_type}:{requirement.shift_block}")
                if missing:
                    raise ValidationError(
                        {
                            "is_active": (
                                "No se puede activar la unidad. Falta cobertura minima en: "
                                + ", ".join(missing)
                            )
                        }
                    )
            room_requirements = self.room_requirements.filter(is_required=True)
            if room_requirements.exists():
                missing_rooms = []
                for requirement in room_requirements:
                    exists = DepartmentRoom.objects.filter(
                        unit=self,
                        room_type=requirement.room_type,
                        is_active=True,
                    ).exists()
                    if not exists:
                        missing_rooms.append(requirement.room_type)
                if missing_rooms:
                    raise ValidationError(
                        {
                            "is_active": (
                                "No se puede activar la unidad. Faltan salas obligatorias: "
                                + ", ".join(missing_rooms)
                            )
                        }
                    )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def coverage_status(self, at=None):
        from django.utils import timezone

        at = at or timezone.now()
        shifts = DepartmentStaffShift.objects.filter(
            unit=self,
            starts_at__lte=at,
            ends_at__gte=at,
            status__in=[StaffShiftStatus.SCHEDULED, StaffShiftStatus.IN_PROGRESS],
        )
        results = []
        for requirement in self.staff_requirements.all():
            queryset = shifts.filter(staff__staff_type=requirement.staff_type)
            if requirement.shift_block != ShiftBlock.ANY:
                queryset = queryset.filter(shift_block=requirement.shift_block)
            count = queryset.count()
            results.append(
                {
                    "staff_type": requirement.staff_type,
                    "shift_block": requirement.shift_block,
                    "required": requirement.min_count,
                    "current": count,
                    "missing": max(requirement.min_count - count, 0),
                }
            )
        return results

    def __str__(self) -> str:
        return f"{self.department.code} - {self.name}"


class DepartmentUnitRoomRequirement(models.Model):
    unit = models.ForeignKey(DepartmentUnit, on_delete=models.CASCADE, related_name="room_requirements")
    room_type = models.CharField(max_length=30, choices=RoomType.choices)
    is_required = models.BooleanField(default=True)
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("unit__department__name", "unit__name", "room_type")
        unique_together = ("unit", "room_type")
        indexes = [models.Index(fields=["unit", "room_type"]), models.Index(fields=["is_required"])]

    def __str__(self) -> str:
        return f"{self.unit} - {self.room_type}"


class DepartmentUnitStaffRequirement(models.Model):
    unit = models.ForeignKey(DepartmentUnit, on_delete=models.CASCADE, related_name="staff_requirements")
    staff_type = models.CharField(max_length=20, choices=StaffType.choices)
    shift_block = models.CharField(max_length=10, choices=ShiftBlock.choices, default=ShiftBlock.ANY)
    min_count = models.PositiveIntegerField(default=1)
    is_required = models.BooleanField(default=True)
    role_title = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("unit__department__name", "unit__name", "staff_type")
        unique_together = ("unit", "staff_type", "shift_block")
        indexes = [
            models.Index(fields=["unit", "staff_type"]),
            models.Index(fields=["shift_block"]),
            models.Index(fields=["is_required"]),
        ]

    def clean(self):
        if self.min_count < 1 and self.is_required:
            raise ValidationError({"min_count": "El minimo requerido debe ser al menos 1."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.unit} - {self.staff_type} ({self.shift_block})"


class DepartmentRolePolicy(models.Model):
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="role_policies")
    role_code = models.CharField(max_length=40, choices=UserRole.choices)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("department__name", "role_code")
        unique_together = ("department", "role_code")
        indexes = [models.Index(fields=["department", "role_code"]), models.Index(fields=["is_active"])]

    def __str__(self) -> str:
        return f"{self.department.code} -> {self.role_code}"


class DepartmentPermissionCode(models.TextChoices):
    EMERGENCY_QUEUE_VIEW = "EMERGENCY_QUEUE_VIEW", "Emergencias: Ver cola"
    EMERGENCY_TRIAGE_CREATE = "EMERGENCY_TRIAGE_CREATE", "Emergencias: Registrar triage"
    EMERGENCY_CONSULT_CREATE = "EMERGENCY_CONSULT_CREATE", "Emergencias: Registrar consulta"
    EMERGENCY_VISIT_MANAGE = "EMERGENCY_VISIT_MANAGE", "Emergencias: Cambiar estado de visita"
    EMERGENCY_MED_ORDER_CREATE = "EMERGENCY_MED_ORDER_CREATE", "Emergencias: Crear orden medica"
    PHARMACY_VALIDATE_ORDER = "PHARMACY_VALIDATE_ORDER", "Farmacia: Validar/entregar orden"
    DEPARTMENT_ASSIGN_STAFF = "DEPARTMENT_ASSIGN_STAFF", "Departamentos: Asignar personal"
    DEPARTMENT_VIEW_OCCUPANCY = "DEPARTMENT_VIEW_OCCUPANCY", "Departamentos: Ver ocupacion"
    MEDICAL_RECORD_VIEW = "MEDICAL_RECORD_VIEW", "Historia clinica: Ver"
    MEDICAL_RECORD_EDIT = "MEDICAL_RECORD_EDIT", "Historia clinica: Crear/editar"


class DepartmentRolePermission(models.Model):
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="role_permissions")
    role_code = models.CharField(max_length=40, choices=UserRole.choices)
    permission_code = models.CharField(max_length=60, choices=DepartmentPermissionCode.choices)
    is_allowed = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_department_permissions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("department__name", "role_code", "permission_code")
        unique_together = ("department", "role_code", "permission_code")
        indexes = [
            models.Index(fields=["department", "role_code"]),
            models.Index(fields=["permission_code", "is_allowed"]),
        ]

    def clean(self):
        allowed_roles = DepartmentRolePolicy.objects.filter(
            department=self.department, is_active=True
        ).values_list("role_code", flat=True)
        if allowed_roles and self.role_code not in set(allowed_roles):
            raise ValidationError({"role_code": "El rol no esta permitido en este departamento."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.department.code} - {self.role_code} - {self.permission_code}"


class StaffShiftStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Programado"
    IN_PROGRESS = "IN_PROGRESS", "En curso"
    COMPLETED = "COMPLETED", "Completado"
    CANCELLED = "CANCELLED", "Cancelado"


class DepartmentStaffShift(models.Model):
    staff = models.ForeignKey(MedicalStaff, on_delete=models.CASCADE, related_name="shifts")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="shifts")
    unit = models.ForeignKey(
        "departments.DepartmentUnit",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="shifts",
    )
    room = models.ForeignKey(
        "departments.DepartmentRoom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="shifts",
    )
    role_title = models.CharField(max_length=120, blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    shift_block = models.CharField(max_length=10, choices=ShiftBlock.choices, default=ShiftBlock.ANY)
    status = models.CharField(max_length=20, choices=StaffShiftStatus.choices, default=StaffShiftStatus.SCHEDULED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-starts_at",)
        indexes = [
            models.Index(fields=["department", "starts_at"]),
            models.Index(fields=["staff", "starts_at"]),
            models.Index(fields=["status"]),
        ]

    def clean(self):
        if self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "La fecha fin debe ser mayor que la fecha inicio."})
        if self.room and self.room.department_id != self.department_id:
            raise ValidationError({"room": "El consultorio debe pertenecer al mismo departamento."})
        if self.unit and self.unit.department_id != self.department_id:
            raise ValidationError({"unit": "La unidad debe pertenecer al mismo departamento."})
        if self.room and self.room.unit_id and self.unit_id and self.room.unit_id != self.unit_id:
            raise ValidationError({"room": "El consultorio debe pertenecer a la misma unidad."})
        if self.staff and self.staff.job_position and self.staff.job_position.unit_id:
            if not self.unit_id:
                raise ValidationError({"unit": "Debes seleccionar la unidad del cargo del empleado."})
            if self.unit_id != self.staff.job_position.unit_id:
                raise ValidationError({"unit": "El empleado no pertenece a esta unidad."})
        overlap = DepartmentStaffShift.objects.filter(
            staff=self.staff,
            starts_at__lt=self.ends_at,
            ends_at__gt=self.starts_at,
        )
        if self.pk:
            overlap = overlap.exclude(pk=self.pk)
        if overlap.exists():
            raise ValidationError({"starts_at": "El personal ya tiene un turno en ese horario."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.staff} - {self.department} ({self.starts_at})"
class DepartmentRoom(models.Model):
    # Types that don't require department
    TYPES_WITHOUT_DEPARTMENT = {RoomType.PHARMACY, RoomType.LAB, RoomType.IMAGING}

    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name="rooms",
        null=True,
        blank=True,
    )
    unit = models.ForeignKey(
        "departments.DepartmentUnit",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rooms",
    )
    name = models.CharField(max_length=120, verbose_name="Nombre")
    room_number = models.PositiveIntegerField(null=True, blank=True, verbose_name="Número")
    floor = models.PositiveIntegerField(null=True, blank=True, verbose_name="Piso")
    room_type = models.CharField(max_length=20, choices=RoomType.choices, default=RoomType.OTHER)
    assigned_doctor = models.ForeignKey(
        MedicalStaff,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_rooms",
        verbose_name="Responsable Asignado",
    )
    bed_capacity = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=255, blank=True, verbose_name="Notas")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("department__name", "name")
        unique_together = ("department", "name")
        indexes = [models.Index(fields=["department", "room_type"]), models.Index(fields=["is_active"])]

    def clean(self):
        # Require department for types that need it
        if self.room_type not in self.TYPES_WITHOUT_DEPARTMENT and not self.department:
            raise ValidationError({"department": "Este tipo de área requiere un departamento."})
        if self.unit and self.department and self.unit.department_id != self.department_id:
            raise ValidationError({"unit": "La unidad debe pertenecer al mismo departamento."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        if self.department:
            return f"{self.department.code} - {self.name}"
        return self.name


class DepartmentStaffAssignment(models.Model):
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="staff_assignments")
    staff = models.ForeignKey(MedicalStaff, on_delete=models.CASCADE, related_name="department_assignments")
    role_title = models.CharField(max_length=100, blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    is_primary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-starts_at",)
        indexes = [models.Index(fields=["department", "is_active"]), models.Index(fields=["staff", "is_active"])]
        constraints = [
            models.UniqueConstraint(
                fields=["staff"],
                condition=models.Q(is_active=True),
                name="unique_active_department_assignment_per_staff",
            )
        ]

    def clean(self):
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "La fecha fin debe ser mayor que la fecha inicio."})
        if self.department and DepartmentRolePolicy.objects.filter(
            department=self.department, is_active=True
        ).exists():
            allowed_roles = set(
                DepartmentRolePolicy.objects.filter(department=self.department, is_active=True).values_list(
                    "role_code", flat=True
                )
            )
            if self.staff and self.staff.user and self.staff.user.role not in allowed_roles:
                raise ValidationError({"staff": "El rol del usuario no esta permitido en este departamento."})

    def save(self, *args, **kwargs):
        if self.ends_at and self.is_active:
            self.is_active = False
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.staff} -> {self.department}"


class DepartmentPatientStay(models.Model):
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="department_stays")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="patient_stays")
    room = models.ForeignKey(DepartmentRoom, on_delete=models.SET_NULL, null=True, blank=True, related_name="patient_stays")
    assigned_doctor = models.ForeignKey(
        MedicalStaff,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="department_patient_stays",
        limit_choices_to={"staff_type": StaffType.DOCTOR},
    )
    admitted_by = models.ForeignKey("users.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="admitted_stays")
    source_emergency_visit = models.ForeignKey(
        "emergencies.EmergencyVisit",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="department_stays",
    )
    reason = models.TextField(blank=True)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-started_at",)
        indexes = [
            models.Index(fields=["department", "is_active"]),
            models.Index(fields=["patient", "is_active"]),
            models.Index(fields=["started_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["patient"],
                condition=models.Q(is_active=True),
                name="unique_active_department_stay_per_patient",
            )
        ]

    def clean(self):
        if self.ended_at and self.ended_at <= self.started_at:
            raise ValidationError({"ended_at": "La fecha fin debe ser mayor que la fecha inicio."})
        if self.room and self.room.department_id != self.department_id:
            raise ValidationError({"room": "La sala debe pertenecer al mismo departamento."})
        if not self.department.is_active:
            raise ValidationError({"department": "No se puede ingresar pacientes a un departamento inactivo."})
        if self.department.max_capacity > 0 and self.is_active:
            active_stays = DepartmentPatientStay.objects.filter(department=self.department, is_active=True)
            if self.pk:
                active_stays = active_stays.exclude(pk=self.pk)
            if active_stays.count() >= self.department.max_capacity:
                raise ValidationError({"department": "El departamento alcanzó su capacidad maxima."})

    def save(self, *args, **kwargs):
        if self.ended_at and self.is_active:
            self.is_active = False
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.patient} en {self.department}"


class OnCallRoomStatus(models.TextChoices):
    """Estados de sala de guardia."""
    ACTIVE = "ACTIVE", "Activa"
    INACTIVE = "INACTIVE", "Inactiva"
    MAINTENANCE = "MAINTENANCE", "En Mantenimiento"


class OnCallRoom(models.Model):
    """Sala de Guardia asociada a un departamento."""
    name = models.CharField(max_length=100, verbose_name="Nombre")
    code = models.CharField(max_length=20, unique=True, verbose_name="Código")
    department = models.ForeignKey(
        Department, on_delete=models.CASCADE,
        related_name="on_call_rooms", verbose_name="Departamento"
    )
    location = models.CharField(max_length=200, blank=True, verbose_name="Ubicación")
    floor = models.CharField(max_length=20, blank=True, verbose_name="Piso")
    capacity = models.PositiveIntegerField(default=5, verbose_name="Capacidad (personas)")
    phone_extension = models.CharField(max_length=20, blank=True, verbose_name="Extensión Telefónica")
    status = models.CharField(
        max_length=20, choices=OnCallRoomStatus.choices,
        default=OnCallRoomStatus.ACTIVE, verbose_name="Estado"
    )
    description = models.TextField(blank=True, verbose_name="Descripción")
    is_mixed = models.BooleanField(default=True, verbose_name="Mixta (permite todos los tipos de personal)")
    # Tipos de personal permitidos (solo aplica si is_mixed=False)
    allows_doctors = models.BooleanField(default=True, verbose_name="Permite Médicos")
    allows_nurses = models.BooleanField(default=True, verbose_name="Permite Enfermeras")
    allows_technicians = models.BooleanField(default=False, verbose_name="Permite Técnicos")
    # Requisitos mínimos
    min_doctors = models.PositiveIntegerField(default=0, verbose_name="Mínimo de Médicos")
    min_nurses = models.PositiveIntegerField(default=0, verbose_name="Mínimo de Enfermeras")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Sala de Guardia"
        verbose_name_plural = "Salas de Guardia"
        ordering = ["department", "name"]

    def __str__(self):
        return f"{self.name} - {self.department.name}"

    @classmethod
    def generate_next_code(cls):
        last = cls.objects.order_by('-id').first()
        if last and last.code.startswith('SG-'):
            try:
                num = int(last.code.split('-')[1]) + 1
            except (IndexError, ValueError):
                num = 1
        else:
            num = 1
        return f"SG-{num:03d}"


class OnCallShiftType(models.TextChoices):
    """Tipos de turno de guardia."""
    MORNING = "MORNING", "Mañana (6:00-14:00)"
    AFTERNOON = "AFTERNOON", "Tarde (14:00-22:00)"
    NIGHT = "NIGHT", "Noche (22:00-6:00)"
    FULL_DAY = "FULL_DAY", "24 Horas"


class OnCallAssignment(models.Model):
    """Asignación de personal a una sala de guardia."""
    on_call_room = models.ForeignKey(
        OnCallRoom, on_delete=models.CASCADE,
        related_name="assignments", verbose_name="Sala de Guardia"
    )
    staff = models.ForeignKey(
        MedicalStaff, on_delete=models.CASCADE,
        related_name="on_call_assignments", verbose_name="Personal"
    )
    shift_type = models.CharField(
        max_length=20, choices=OnCallShiftType.choices,
        default=OnCallShiftType.MORNING, verbose_name="Tipo de Turno"
    )
    date = models.DateField(verbose_name="Fecha")
    start_time = models.TimeField(verbose_name="Hora Inicio")
    end_time = models.TimeField(verbose_name="Hora Fin")
    is_primary = models.BooleanField(default=False, verbose_name="Es Principal")
    notes = models.TextField(blank=True, verbose_name="Notas")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="created_on_call_assignments"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Asignación de Guardia"
        verbose_name_plural = "Asignaciones de Guardia"
        ordering = ["-date", "start_time"]

    def __str__(self):
        staff_name = self.staff.user.get_full_name() if self.staff.user else f"{self.staff.first_name} {self.staff.last_name}"
        return f"{staff_name} - {self.on_call_room.name} ({self.date})"


class UnitPostStatus(models.TextChoices):
    """Estados de un puesto en unidad URPA/Preoperatorio."""
    AVAILABLE = "AVAILABLE", "Disponible"
    OCCUPIED = "OCCUPIED", "Ocupado"
    RESERVED = "RESERVED", "Reservado"
    MAINTENANCE = "MAINTENANCE", "En Mantenimiento"
    CLEANING = "CLEANING", "En Limpieza"


class UnitPost(models.Model):
    """
    Puesto dentro de una unidad (URPA, Preoperatorio, etc.)
    Ejemplo: Puesto URPA-01, Puesto PRE-02
    """
    unit = models.ForeignKey(
        DepartmentUnit, on_delete=models.CASCADE,
        related_name="posts", verbose_name="Unidad"
    )
    code = models.CharField(max_length=20, verbose_name="Codigo")
    name = models.CharField(max_length=100, blank=True, verbose_name="Nombre")
    status = models.CharField(
        max_length=20, choices=UnitPostStatus.choices,
        default=UnitPostStatus.AVAILABLE, verbose_name="Estado"
    )

    # Enfermera asignada al puesto
    assigned_nurse = models.ForeignKey(
        MedicalStaff, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assigned_posts", verbose_name="Enfermera Asignada",
        limit_choices_to={"staff_type": StaffType.NURSE}
    )

    # Equipamiento del puesto
    has_monitor = models.BooleanField(default=True, verbose_name="Monitor de signos vitales")
    has_oxygen = models.BooleanField(default=True, verbose_name="Oxigeno")
    has_suction = models.BooleanField(default=True, verbose_name="Aspiracion")
    has_iv_pump = models.BooleanField(default=False, verbose_name="Bomba de infusion")
    has_ventilator = models.BooleanField(default=False, verbose_name="Ventilador")
    equipment_notes = models.TextField(blank=True, verbose_name="Notas de equipamiento")

    # Paciente actual (si está ocupado)
    current_patient = models.ForeignKey(
        "patients.Patient", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="current_unit_posts", verbose_name="Paciente Actual"
    )
    current_surgery = models.ForeignKey(
        "surgery.Surgery", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="unit_posts", verbose_name="Cirugia Actual"
    )

    location = models.CharField(max_length=100, blank=True, verbose_name="Ubicacion")
    notes = models.TextField(blank=True, verbose_name="Notas")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Puesto de Unidad"
        verbose_name_plural = "Puestos de Unidad"
        ordering = ["unit", "code"]
        unique_together = ("unit", "code")

    def _is_staff_on_shift(self, staff):
        """Check if staff is currently on shift based on JobPosition."""
        from django.utils import timezone
        if not staff or not staff.job_position:
            return False

        job = staff.job_position
        if not job.is_active or not job.shift_start_time or not job.shift_end_time:
            return False

        now = timezone.now()
        current_time = now.time()

        # Check work days
        day_mapping = {0: 'MON', 1: 'TUE', 2: 'WED', 3: 'THU', 4: 'FRI', 5: 'SAT', 6: 'SUN'}
        day_code = day_mapping[now.weekday()]
        work_days = (job.work_days or '').upper()
        if work_days and day_code not in work_days:
            return False

        # Check time within shift
        start = job.shift_start_time
        end = job.shift_end_time

        # Handle overnight shifts (e.g., 22:00 - 06:00)
        if start > end:
            return current_time >= start or current_time <= end
        else:
            return start <= current_time <= end

    def save(self, *args, **kwargs):
        if not self.name:
            self.name = f"Puesto {self.code}"
        return super().save(*args, **kwargs)

    @property
    def is_available(self):
        return self.status == UnitPostStatus.AVAILABLE and self.is_active

    def occupy(self, patient, surgery=None):
        """Ocupar el puesto con un paciente.

        Libera automaticamente cualquier otro puesto que tenga al mismo
        paciente, para que un paciente nunca aparezca en dos puestos a la vez.
        """
        if patient:
            UnitPost.objects.filter(
                current_patient=patient
            ).exclude(pk=self.pk).update(
                current_patient=None,
                current_surgery=None,
                status=UnitPostStatus.AVAILABLE,
            )
        self.current_patient = patient
        self.current_surgery = surgery
        self.status = UnitPostStatus.OCCUPIED
        self.save()

    def release(self):
        """Liberar el puesto."""
        self.current_patient = None
        self.current_surgery = None
        self.status = UnitPostStatus.AVAILABLE
        self.save()

    @staticmethod
    def release_patient(patient):
        """Liberar cualquier puesto ocupado por este paciente."""
        if not patient:
            return
        UnitPost.objects.filter(current_patient=patient).update(
            current_patient=None,
            current_surgery=None,
            status=UnitPostStatus.AVAILABLE,
        )

    def __str__(self):
        return f"{self.unit.name} - {self.code}"
