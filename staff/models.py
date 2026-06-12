from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from users.models import UserRole


class EmployeeGender(models.TextChoices):
    MALE = "MALE", "Masculino"
    FEMALE = "FEMALE", "Femenino"
    OTHER = "OTHER", "Otro"
    NOT_SPECIFIED = "NOT_SPECIFIED", "No especificado"


class ContractType(models.TextChoices):
    TEMPORARY = "TEMPORARY", "Temporal"
    PERMANENT = "PERMANENT", "Fijo"
    SHIFT = "SHIFT", "Turnos"
    SERVICE = "SERVICE", "Servicios"


class EmploymentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Activo"
    SUSPENDED = "SUSPENDED", "Suspendido"
    INACTIVE = "INACTIVE", "Retirado"


class WorkShiftType(models.TextChoices):
    MORNING = "MORNING", "Manana"
    EVENING = "EVENING", "Tarde"
    NIGHT = "NIGHT", "Noche"
    ROTATING = "ROTATING", "Rotativo"


class StaffType(models.TextChoices):
    DOCTOR = "DOCTOR", "Medico"
    NURSE = "NURSE", "Enfermeria"
    TECHNICIAN = "TECHNICIAN", "Tecnologo"
    CONCIERGE = "CONCIERGE", "Conserje"
    ADMIN = "ADMIN", "Administrativo"


class KnownLanguage(models.TextChoices):
    SPANISH = "SPANISH", "Espanol"
    ENGLISH = "ENGLISH", "Ingles"
    FRENCH = "FRENCH", "Frances"
    PORTUGUESE = "PORTUGUESE", "Portugues"


class CountryChoice(models.TextChoices):
    COLOMBIA = "CO", "Colombia"
    MEXICO = "MX", "Mexico"
    PERU = "PE", "Peru"
    CHILE = "CL", "Chile"
    ARGENTINA = "AR", "Argentina"
    ECUADOR = "EC", "Ecuador"


class StateChoice(models.TextChoices):
    ANTIOQUIA = "ANT", "Antioquia"
    CUNDINAMARCA = "CUN", "Cundinamarca"
    VALLE = "VAC", "Valle del Cauca"
    ATLANTICO = "ATL", "Atlantico"
    BOLIVAR = "BOL", "Bolivar"
    SANTANDER = "SAN", "Santander"


class CityChoice(models.TextChoices):
    BOGOTA = "BOG", "Bogota"
    MEDELLIN = "MED", "Medellin"
    CALI = "CAL", "Cali"
    BARRANQUILLA = "BAQ", "Barranquilla"
    CARTAGENA = "CTG", "Cartagena"


class Weekday(models.TextChoices):
    MONDAY = "MON", "Lunes"
    TUESDAY = "TUE", "Martes"
    WEDNESDAY = "WED", "Miercoles"
    THURSDAY = "THU", "Jueves"
    FRIDAY = "FRI", "Viernes"
    SATURDAY = "SAT", "Sabado"
    SUNDAY = "SUN", "Domingo"


class Specialty(models.Model):
    department = models.ForeignKey(
        "departments.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="specialties",
    )
    staff_type = models.CharField(max_length=20, choices=StaffType.choices, default=StaffType.DOCTOR)
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        indexes = [
            models.Index(fields=["name", "is_active"]),
            models.Index(fields=["staff_type", "is_active"]),
        ]
        unique_together = ("staff_type", "name")

    def __str__(self) -> str:
        return self.name


class JobPosition(models.Model):
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="job_positions", null=True, blank=True)
    unit = models.ForeignKey(
        "departments.DepartmentUnit",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_positions",
    )
    floor = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Piso",
        help_text="Piso en el que trabaja (para enfermeria: debe coincidir con el piso de la habitacion del paciente)."
    )
    title = models.CharField(max_length=120)
    role_code = models.CharField(max_length=40, choices=UserRole.choices)
    staff_type = models.CharField(max_length=20, choices=StaffType.choices)
    specialty = models.CharField(max_length=120, blank=True)
    contract_type = models.CharField(max_length=20, choices=ContractType.choices, default=ContractType.PERMANENT)
    work_days = models.CharField(max_length=60, blank=True)
    shift_start_time = models.TimeField(null=True, blank=True)
    shift_end_time = models.TimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_open = models.BooleanField(default=True)
    is_supervisor = models.BooleanField(
        default=False,
        help_text="Indica si este cargo tiene funciones de supervision (ej: Enfermera Jefe, Jefe de Departamento)"
    )
    created_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_job_positions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("department__name", "title")
        indexes = [
            models.Index(fields=["department", "is_active"]),
            models.Index(fields=["role_code", "is_open"]),
            models.Index(fields=["specialty"]),
        ]
        unique_together = ("department", "title")

    def clean(self):
        from departments.models import DepartmentRolePolicy

        allowed = DepartmentRolePolicy.objects.filter(
            department=self.department, is_active=True
        ).values_list("role_code", flat=True)
        # Los roles de administracion no se restringen por departamento.
        if allowed and self.role_code not in set(allowed) and self.role_code not in ("ADMIN", "SUPERUSER"):
            raise ValidationError({"role_code": "El rol no esta permitido en este departamento."})
        if self.unit and self.unit.department_id != self.department_id:
            raise ValidationError({"unit": "La unidad debe pertenecer al mismo departamento."})
        if self.specialty:
            qs = Specialty.objects.filter(name=self.specialty, is_active=True)
            if self.staff_type:
                qs = qs.filter(staff_type=self.staff_type)
            if not qs.exists():
                raise ValidationError({"specialty": "La especialidad debe existir en el catalogo."})
        if self.shift_start_time and self.shift_end_time:
            # Solo validar que no sean exactamente iguales (turnos nocturnos cruzan medianoche)
            if self.shift_end_time == self.shift_start_time:
                raise ValidationError({"shift_end_time": "La hora de fin no puede ser igual a la hora de inicio."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        if self.department_id:
            return f"{self.title} - {self.department.name}"
        return self.title

    @property
    def occupied_by_name(self) -> str:
        staff = getattr(self, "staff_member", None)
        if not staff or not staff.user_id:
            if not staff:
                return ""
            name = f"{staff.first_name} {staff.last_name}".strip()
            return name or staff.document_id or ""
        return staff.user.get_full_name() or staff.user.username


class MedicalStaff(models.Model):
    user = models.OneToOneField(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_profile",
    )
    first_name = models.CharField(max_length=120, blank=True)
    last_name = models.CharField(max_length=120, blank=True)
    job_position = models.OneToOneField(
        JobPosition,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_member",
    )
    staff_type = models.CharField(max_length=20, choices=StaffType.choices, default=StaffType.DOCTOR)
    job_title = models.CharField(max_length=120, blank=True)
    specialty = models.CharField(max_length=120, blank=True)
    years_experience = models.PositiveIntegerField(default=0)
    degree = models.CharField(max_length=120, blank=True)
    certifications = models.TextField(blank=True)
    enabled_areas = models.TextField(blank=True)
    license_number = models.CharField(max_length=50, unique=True, null=True, blank=True)
    fees_usd = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    known_languages = models.CharField(max_length=120, blank=True)
    about = models.TextField(blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=0)
    clinic_location = models.CharField(max_length=200, blank=True)
    skills = models.CharField(max_length=200, blank=True)
    # Información adicional: educación, experiencia, redes, membresías, premios
    extra_info = models.JSONField(default=dict, blank=True)

    document_id = models.CharField(max_length=30, unique=True, null=True, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, choices=EmployeeGender.choices, default=EmployeeGender.NOT_SPECIFIED)
    phone = models.CharField(max_length=30, blank=True)
    institutional_email = models.EmailField(null=True, blank=True, unique=True)
    address = models.CharField(max_length=250, blank=True)
    country = models.CharField(max_length=50, blank=True)
    state = models.CharField(max_length=50, blank=True)
    city = models.CharField(max_length=50, blank=True)
    pin_code = models.CharField(max_length=20, blank=True)
    emergency_contact = models.CharField(max_length=200, blank=True)
    photo = models.ImageField(upload_to="staff/photos/", null=True, blank=True)

    hire_date = models.DateField(null=True, blank=True)
    contract_type = models.CharField(max_length=20, choices=ContractType.choices, default=ContractType.PERMANENT)
    employment_status = models.CharField(max_length=20, choices=EmploymentStatus.choices, default=EmploymentStatus.ACTIVE)
    work_shift_type = models.CharField(max_length=20, choices=WorkShiftType.choices, default=WorkShiftType.ROTATING)
    availability_notes = models.CharField(max_length=255, blank=True)
    salary_cop = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Permisos de validación para técnicos
    can_validate_lab = models.BooleanField(
        default=False,
        verbose_name="Puede validar Lab",
        help_text="Permite validar y firmar resultados de laboratorio (bacteriólogo, microbiólogo)"
    )
    can_validate_imaging = models.BooleanField(
        default=False,
        verbose_name="Puede validar Imágenes",
        help_text="Permite validar y firmar resultados de imágenes (radiólogo)"
    )
    has_surgical_privileges = models.BooleanField(
        default=False,
        verbose_name="Permiso Quirúrgico",
        help_text="Permite realizar cirugías en quirófanos (solo médicos)"
    )
    is_floor_doctor = models.BooleanField(
        default=False,
        verbose_name="Es Médico de Piso",
        help_text="Marcar si este doctor trabaja como hospitalista/médico de piso"
    )

    created_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_medical_staff_profiles",
    )
    is_active = models.BooleanField(default=True)
    is_admin_profile = models.BooleanField(
        default=False,
        verbose_name="Es perfil administrativo",
        help_text="Marcar si es un administrador. No se exigirán campos como departamento, especialidad, licencia, etc."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Empleado"
        verbose_name_plural = "Empleados"
        indexes = [
            models.Index(fields=["staff_type"]),
            models.Index(fields=["specialty"]),
            models.Index(fields=["is_active"]),
            models.Index(fields=["employment_status"]),
        ]

    def clean(self):
        # Nombre y apellido siempre son obligatorios (incluso para admin)
        if not self.first_name:
            raise ValidationError({"first_name": "El nombre es obligatorio."})
        if not self.last_name:
            raise ValidationError({"last_name": "El apellido es obligatorio."})

        # Si es perfil administrativo, saltar otras validaciones
        if not self.is_admin_profile:
            # Validar cargo - es obligatorio para empleados normales
            if not self.job_position:
                raise ValidationError({"job_position": "Debes asignar un cargo al empleado."})
            # Solo doctores requieren licencia
            if self.staff_type == StaffType.DOCTOR and not self.license_number:
                raise ValidationError({"license_number": "Los medicos requieren numero de licencia."})
            if self.user and self.staff_type == StaffType.DOCTOR and not self.user.has_any_role(
                UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR
            ):
                raise ValidationError({"user": "El usuario asignado debe tener rol DOCTOR o EMERGENCY_DOCTOR."})

        if self.job_position:
            if not self.job_position.is_active:
                raise ValidationError({"job_position": "El cargo seleccionado no esta disponible."})
            if not self.job_position.is_open:
                try:
                    occupied = self.job_position.staff_member
                except MedicalStaff.DoesNotExist:
                    occupied = None
                if not occupied or occupied.pk != self.pk:
                    raise ValidationError({"job_position": "El cargo seleccionado no esta disponible."})
            if self.staff_type != self.job_position.staff_type:
                raise ValidationError({"staff_type": "El tipo de personal no coincide con el cargo seleccionado."})

        # Validar especialidad solo si no tiene cargo asignado
        # (si tiene cargo, la especialidad relevante es la del cargo que ya fue validada)
        if self.specialty and self.staff_type and not self.is_admin_profile and not self.job_position:
            qs = Specialty.objects.filter(name=self.specialty, is_active=True, staff_type=self.staff_type)
            if not qs.exists():
                raise ValidationError({"specialty": "La especialidad debe existir en el catalogo."})

    def save(self, *args, **kwargs):
        previous_job_position_id = None
        if self.pk:
            previous_job_position_id = MedicalStaff.objects.filter(pk=self.pk).values_list(
                "job_position_id", flat=True
            ).first()
        if self.user:
            if not self.first_name:
                self.first_name = self.user.first_name or ""
            if not self.last_name:
                self.last_name = self.user.last_name or ""
            # Sincronizar is_active del User con el estado laboral del empleado
            # Solo employment_status=ACTIVE permite login
            user_should_be_active = self.employment_status == EmploymentStatus.ACTIVE
            # También sincronizar is_active del empleado
            self.is_active = user_should_be_active
            if self.user.is_active != user_should_be_active:
                self.user.is_active = user_should_be_active
                self.user.save(update_fields=["is_active"])
        if self.job_position:
            self.job_title = self.job_position.title
            if not self.specialty:
                self.specialty = self.job_position.specialty
        self.full_clean()
        saved = super().save(*args, **kwargs)
        if self.user and self.job_position and self.user.role != self.job_position.role_code:
            self.user.role = self.job_position.role_code
            self.user.save(update_fields=["role"])
        if self.job_position and self.job_position.department_id:
            from departments.models import DepartmentStaffAssignment

            now = timezone.now()
            department_id = self.job_position.department_id
            DepartmentStaffAssignment.objects.filter(staff=self, is_active=True).exclude(
                department_id=department_id
            ).update(is_active=False, ends_at=now)
            exists = DepartmentStaffAssignment.objects.filter(
                staff=self, department_id=department_id, is_active=True
            ).exists()
            if not exists:
                DepartmentStaffAssignment.objects.create(
                    staff=self,
                    department_id=department_id,
                    role_title=self.job_title or self.job_position.title,
                    starts_at=now,
                    is_primary=True,
                    is_active=True,
                )
        if self.job_position:
            JobPosition.objects.filter(pk=self.job_position_id).update(is_open=False)
        if previous_job_position_id and previous_job_position_id != self.job_position_id:
            JobPosition.objects.filter(pk=previous_job_position_id).update(is_open=True)
        return saved

    def delete(self, *args, **kwargs):
        job_position_id = self.job_position_id
        user = self.user  # Guardar referencia al usuario antes de eliminar
        deleted = super().delete(*args, **kwargs)
        if job_position_id:
            JobPosition.objects.filter(pk=job_position_id).update(is_open=True)
        if user:
            user.delete()  # Eliminar el usuario asociado
        return deleted

    @property
    def full_name(self) -> str:
        """Return full name from user or from first_name/last_name fields."""
        if self.user:
            return self.user.get_full_name() or self.user.username
        name = f"{self.first_name} {self.last_name}".strip()
        return name or f"Empleado {self.pk}"

    def __str__(self) -> str:
        if self.user:
            name = self.user.get_full_name() or self.user.username
        else:
            name = f"{self.first_name} {self.last_name}".strip()
        if not name:
            name = self.document_id or f"Empleado {self.pk}"
        return f"{name} - {self.get_staff_type_display()}"

    def known_languages_display(self):
        """Devuelve los idiomas (uno o varios, separados por coma) como texto legible."""
        mapping = dict(KnownLanguage.choices)
        return ", ".join(mapping.get(c, c) for c in self.known_languages.split(",") if c)


class Doctor(MedicalStaff):
    class Meta:
        proxy = True
        verbose_name = "Doctor"
        verbose_name_plural = "Doctores"


class Employee(MedicalStaff):
    class Meta:
        proxy = True
        verbose_name = "Empleado"
        verbose_name_plural = "Empleados"


class StaffCertification(models.Model):
    """Una certificación del personal: nombre + documento adjunto (opcional)."""
    staff = models.ForeignKey(
        MedicalStaff,
        on_delete=models.CASCADE,
        related_name="certification_files",
    )
    name = models.CharField(max_length=200)
    file = models.FileField(upload_to="staff/certifications/", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)

    def __str__(self):
        return self.name
