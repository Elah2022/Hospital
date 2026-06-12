import csv

from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import path, reverse

from staff.models import Doctor, Employee, EmploymentStatus, JobPosition, KnownLanguage, MedicalStaff, Specialty, StaffCertification, StaffType, Weekday

User = get_user_model()


SPECIALTIES = [
    "Medicina aguda",
    "Cuidados criticos Medicina",
    "Cirugia general",
    "Cardiologia",
    "Neurologia",
    "Orthopaedy",
    "Medicina interna",
    "Traumatologia",
    "Diagnostico avanzado",
    "Departamento de Cirugia",
    "Anestesiologia",
    "Radiologia",
    "USG",
    "Recepcionista",
    "Cirugia medica",
    "Especialista en enfermeria clinica",
    "Farmacia",
    "Bioquimica avanzada",
]


def _unique_items(values):
    seen = set()
    ordered = []
    for item in values:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered


ALL_SPECIALTIES = _unique_items(SPECIALTIES)

SKILLS_BY_STAFF_TYPE = {
    "DOCTOR": ["Medicina general", "Diagnostico"],
    "NURSE": ["Atencion al paciente"],
    "TECHNICIAN": ["Bioquimica"],
    "CONCIERGE": [],
}

ALL_SKILLS = _unique_items([s for items in SKILLS_BY_STAFF_TYPE.values() for s in items])


# Specialty admin is now managed via custom UI at /admin/gestion/specializations/
# The Django admin model is no longer registered here


class UnitSelectWidget(forms.Select):
    """Custom select widget that adds data-department attribute to unit options."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        if value:
            # Get the unit's department ID
            from departments.models import DepartmentUnit
            try:
                unit = DepartmentUnit.objects.get(pk=value)
                option['attrs']['data-department'] = str(unit.department_id) if unit.department_id else ''
            except (DepartmentUnit.DoesNotExist, ValueError):
                pass
        return option


class JobPositionForm(forms.ModelForm):
    specialty_choice = forms.ModelChoiceField(
        queryset=Specialty.objects.filter(is_active=True),
        required=False,
        label="Especializacion",
        empty_label="Select",
    )
    work_days = forms.MultipleChoiceField(
        required=False,
        choices=Weekday.choices,
        label="Dias disponibles",
        widget=forms.CheckboxSelectMultiple,
    )
    shift_start_time = forms.TimeField(
        required=False,
        input_formats=["%H:%M", "%I:%M %p"],
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
        label="Hora de inicio",
    )
    shift_end_time = forms.TimeField(
        required=False,
        input_formats=["%H:%M", "%I:%M %p"],
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
        label="Hora de fin",
    )

    class Meta:
        model = JobPosition
        exclude = ("specialty",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        staff_type_value = None
        if self.data:
            staff_type_value = self.data.get("staff_type") or None
        if not staff_type_value and self.instance:
            staff_type_value = self.instance.staff_type
        if "role_code" in self.fields:
            self.fields["role_code"].required = False
            self.fields["role_code"].widget = forms.HiddenInput()
        if "title" in self.fields:
            self.fields["title"].required = False
            self.fields["title"].widget = forms.HiddenInput()
        if "staff_type" in self.fields:
            self.fields["staff_type"].choices = StaffType.choices
            valid_staff = {choice[0] for choice in StaffType.choices}
            if self.instance and self.instance.staff_type not in valid_staff:
                self.fields["staff_type"].initial = ""
        if "contract_type" in self.fields:
            self.fields["contract_type"].label = "Tipo de contrato"
        if "shift_start_time" in self.fields:
            self.fields["shift_start_time"].help_text = ""
        if "shift_end_time" in self.fields:
            self.fields["shift_end_time"].help_text = ""
        # Set work_days initial value as a list for CheckboxSelectMultiple
        # Must use self.initial (form's initial dict) instead of field.initial
        # because ModelForm sets self.initial["work_days"] as string from the model
        if self.instance and self.instance.work_days:
            self.initial["work_days"] = [day.strip() for day in self.instance.work_days.split(",") if day.strip()]
        if "work_days" in self.fields:
            self.fields["work_days"].widget.attrs.update({"class": "days-list"})
        for field_name in ("staff_type", "contract_type", "department", "unit", "specialty_choice"):
            if field_name in self.fields:
                classes = self.fields[field_name].widget.attrs.get("class", "")
                self.fields[field_name].widget.attrs["class"] = (classes + " js-dropdown").strip()
        specialty_qs = Specialty.objects.filter(is_active=True)
        if staff_type_value:
            specialty_qs = specialty_qs.filter(staff_type=staff_type_value)
        self.fields["specialty_choice"].queryset = specialty_qs
        if self.instance and self.instance.specialty:
            match = specialty_qs.filter(name=self.instance.specialty)
            self.fields["specialty_choice"].initial = match.first()
        for field_name in ("department", "unit"):
            if field_name in self.fields:
                widget = self.fields[field_name].widget
                for attr in ("can_add_related", "can_change_related", "can_delete_related", "can_view_related"):
                    if hasattr(widget, attr):
                        setattr(widget, attr, False)
        # Use custom widget for unit field to include data-department attribute
        if "unit" in self.fields:
            from departments.models import DepartmentUnit
            self.fields["unit"].widget = UnitSelectWidget(
                attrs={"class": "js-dropdown"},
                choices=[("", "---------")] + [
                    (u.pk, u.name) for u in DepartmentUnit.objects.filter(is_active=True).select_related("department")
                ]
            )

    def clean(self):
        cleaned = super().clean()
        days = cleaned.get("work_days")
        # Always ensure work_days is a comma-separated string for the CharField
        if isinstance(days, (list, tuple)):
            cleaned["work_days"] = ",".join(days)
        elif days is None:
            cleaned["work_days"] = ""
        staff_type = cleaned.get("staff_type")
        role_code = cleaned.get("role_code")
        specialty_obj = cleaned.get("specialty_choice")
        specialty_name = (specialty_obj.name if specialty_obj else "").lower()

        if not role_code and staff_type:
            # Mapeo base por tipo de staff
            mapping = {
                "DOCTOR": "DOCTOR",
                "NURSE": "NURSE",
                "TECHNICIAN": "TECHNICIAN",
                "CONCIERGE": "TECHNICIAN",
                "ADMIN": "ADMIN",
            }
            mapped = mapping.get(staff_type)

            # Ajustar rol según especialidad
            # Si es enfermera con especialidad de recepción, asignar rol RECEPTION
            if staff_type == "NURSE" and ("recepcion" in specialty_name or "recepcionista" in specialty_name):
                mapped = "RECEPTION"

            if mapped:
                cleaned["role_code"] = mapped
            else:
                self.add_error("staff_type", "Debes seleccionar un tipo de staff valido.")
        if not cleaned.get("role_code"):
            self.add_error("role_code", "El rol es obligatorio.")
        title = cleaned.get("title")
        department = cleaned.get("department")
        unit = cleaned.get("unit")
        specialty_obj = cleaned.get("specialty_choice")
        specialty_name = specialty_obj.name if specialty_obj else ""

        # Detectar si la especialización cambió y el título debe regenerarse
        should_regenerate_title = False
        if self.instance.pk and department and staff_type:
            old_specialty = self.instance.specialty or ""
            new_specialty = specialty_name
            # Si la especialización cambió y el título contiene la vieja especialización
            if old_specialty != new_specialty:
                if old_specialty and old_specialty in (title or ""):
                    should_regenerate_title = True
                # Si no había especialización antes pero el título parece auto-generado
                elif not old_specialty and title:
                    staff_label = dict(StaffType.choices).get(staff_type, staff_type)
                    # Verificar si el título sigue el patrón auto-generado
                    if title.startswith(f"{staff_label} - "):
                        should_regenerate_title = True

        if (not title or should_regenerate_title) and department and staff_type:
            staff_label = dict(StaffType.choices).get(staff_type, staff_type)
            parts = [staff_label, department.name]
            if unit:
                parts.append(unit.name)
            if specialty_name:
                parts.append(specialty_name)
            base = " - ".join(parts)
            candidate = base
            counter = 1
            while JobPosition.objects.filter(department=department, title=candidate).exclude(
                pk=self.instance.pk
            ).exists():
                counter += 1
                candidate = f"{base} ({counter})"
            cleaned["title"] = candidate
        # Cargos sin departamento (ej. Administrativo): titulo a partir del tipo de staff
        if not cleaned.get("title") and staff_type:
            staff_label = dict(StaffType.choices).get(staff_type, staff_type)
            parts = [staff_label]
            if specialty_name:
                parts.append(specialty_name)
            cleaned["title"] = " - ".join(parts)
        return cleaned

    def _post_clean(self):
        # Set specialty on instance before model validation runs
        specialty_obj = self.cleaned_data.get("specialty_choice")
        if hasattr(self, "instance"):
            self.instance.specialty = specialty_obj.name if specialty_obj else ""
        super()._post_clean()
        # Set work_days AFTER super()._post_clean() to prevent construct_instance from overwriting
        if hasattr(self, "instance"):
            work_days_value = self.cleaned_data.get("work_days", "")
            # Ensure it's a string (in case clean() conversion was bypassed)
            if isinstance(work_days_value, (list, tuple)):
                work_days_value = ",".join(work_days_value)
            self.instance.work_days = work_days_value or ""

    def save(self, commit=True):
        instance = super().save(commit=False)
        # specialty and work_days are already set in _post_clean
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class MedicalStaffForm(forms.ModelForm):
    display_name = forms.CharField(required=False, label="Display Name")
    username = forms.CharField(required=False, label="User Name")
    password1 = forms.CharField(required=False, widget=forms.PasswordInput, label="Password")
    password2 = forms.CharField(required=False, widget=forms.PasswordInput, label="Confirm Password")
    user_is_staff = forms.BooleanField(required=False, label="Admin")
    user_is_superuser = forms.BooleanField(required=False, label="Estado de superusuario")
    specialty_choice = forms.ModelChoiceField(
        queryset=Specialty.objects.filter(is_active=True),
        required=False,
        label="Specialist",
    )
    skills_choice = forms.ChoiceField(required=False, label="Habilidades")
    known_languages = forms.MultipleChoiceField(
        choices=KnownLanguage.choices,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Idiomas",
    )

    class Meta:
        model = MedicalStaff
        fields = "__all__"

    def clean_known_languages(self):
        return ",".join(self.cleaned_data.get("known_languages") or [])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        user = getattr(self.instance, "user", None)
        if user:
            self.fields["display_name"].initial = user.get_full_name() or user.username
            self.fields["username"].initial = user.username
            self.fields["user_is_staff"].initial = user.is_staff
            self.fields["user_is_superuser"].initial = user.is_superuser
            if "is_active" in self.fields:
                self.fields["is_active"].initial = user.is_active

        staff_type = self.initial.get("staff_type") or getattr(self.instance, "staff_type", None)
        if staff_type:
            self.fields["specialty_choice"].queryset = Specialty.objects.filter(
                is_active=True, staff_type=staff_type
            )
        else:
            self.fields["specialty_choice"].queryset = Specialty.objects.filter(is_active=True)
        if self.instance and self.instance.specialty:
            spec_qs = Specialty.objects.filter(name=self.instance.specialty, is_active=True)
            if staff_type:
                spec_qs = spec_qs.filter(staff_type=staff_type)
            self.fields["specialty_choice"].initial = spec_qs.first()

        if "job_position" in self.fields:
            self.fields["job_position"].label = "Cargo"

        if "staff_type" in self.fields:
            self.fields["staff_type"].required = False
            self.fields["staff_type"].widget = forms.HiddenInput()

        if "fees_usd" in self.fields:
            self.fields["fees_usd"].label = "Fees ($)"

        if "license_number" in self.fields:
            self.fields["license_number"].label = "Registration Number"

        if "known_languages" in self.fields:
            self.fields["known_languages"].label = "Idiomas"
        if self.instance and self.instance.pk and self.instance.known_languages:
            self.initial["known_languages"] = [c for c in self.instance.known_languages.split(",") if c]

        if "about" in self.fields:
            self.fields["about"].label = "About"
            self.fields["about"].widget.attrs.update({"rows": "2"})
        if "skills" in self.fields:
            self.fields["skills"].required = False
            self.fields["skills"].widget = forms.HiddenInput()

        choices = ALL_SKILLS
        if staff_type and staff_type in SKILLS_BY_STAFF_TYPE and SKILLS_BY_STAFF_TYPE[staff_type]:
            choices = SKILLS_BY_STAFF_TYPE[staff_type]
        self.fields["skills_choice"].choices = [("", "Select")] + [(c, c) for c in choices]
        if self.instance and self.instance.skills:
            self.fields["skills_choice"].initial = self.instance.skills
        if "degree" in self.fields:
            self.fields["degree"].label = "Degree"
        if "clinic_location" in self.fields:
            self.fields["clinic_location"].label = "Clinic Location"
        if "rating" in self.fields:
            self.fields["rating"].label = "Rating"

        if "is_active" in self.fields:
            self.fields["is_active"].label = "Activo"
            self.fields["is_active"].help_text = "Permite iniciar sesion."
            # Para nuevos empleados, marcar como activo por defecto
            if not self.instance.pk:
                self.fields["is_active"].initial = True

        self.fields["user_is_staff"].help_text = "Permite entrar al panel /admin."
        self.fields["user_is_superuser"].help_text = "Acceso total a todo el sistema."

        # Hacer campos no requeridos a nivel de formulario
        # La validación real se hace en el modelo según is_admin_profile
        # NOTA: document_id es OBLIGATORIO para que el empleado pueda iniciar sesión
        form_optional = ["job_position", "license_number", "phone",
                        "institutional_email", "birth_date", "address", "fees_usd",
                        "gender", "contract_type", "employment_status", "work_shift_type",
                        "known_languages", "country", "state", "city", "pin_code"]
        for field_name in form_optional:
            if field_name in self.fields:
                self.fields[field_name].required = False

        # document_id es obligatorio - agregar mensaje de ayuda
        if "document_id" in self.fields:
            self.fields["document_id"].required = True
            self.fields["document_id"].help_text = "Obligatorio. El empleado no podrá iniciar sesión sin cédula."

        # Asegurar que employment_status tenga valor inicial ACTIVO para nuevos empleados
        if "employment_status" in self.fields and not self.instance.pk:
            self.fields["employment_status"].initial = EmploymentStatus.ACTIVE

        self.fields.pop("user", None)

    def clean(self):
        cleaned = super().clean()

        # Si es perfil administrativo, limpiar errores de campos opcionales
        is_admin = cleaned.get("is_admin_profile", False)
        if is_admin:
            # Para admins, document_id también es opcional
            optional_fields = ["document_id", "job_position", "specialty_choice", "license_number",
                             "phone", "institutional_email", "birth_date", "address", "fees_usd",
                             "gender", "contract_type", "employment_status", "work_shift_type",
                             "known_languages", "country", "state", "city", "pin_code"]
            for field in optional_fields:
                if field in self.errors:
                    del self.errors[field]

        # Si no se seleccionó employment_status, usar ACTIVO por defecto
        if not cleaned.get("employment_status"):
            cleaned["employment_status"] = EmploymentStatus.ACTIVE

        job_position = cleaned.get("job_position")
        # Si es perfil admin, usar tipo ADMIN
        if is_admin:
            cleaned["staff_type"] = StaffType.ADMIN
        elif job_position:
            # Siempre usar el staff_type del cargo seleccionado
            cleaned["staff_type"] = job_position.staff_type
        elif not cleaned.get("staff_type"):
            cleaned["staff_type"] = getattr(self.instance, "staff_type", StaffType.DOCTOR)
        if cleaned.get("skills_choice"):
            cleaned["skills"] = cleaned.get("skills_choice")
        username = cleaned.get("username")
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        display_name = cleaned.get("display_name")
        wants_admin = cleaned.get("user_is_staff")
        wants_super = cleaned.get("user_is_superuser")
        has_user = bool(self.instance and self.instance.user_id)

        if password1 or password2:
            if password1 != password2:
                self.add_error("password2", "Las contrasenas no coinciden.")

        if username:
            qs = User.objects.filter(username=username)
            if self.instance and self.instance.user_id:
                qs = qs.exclude(pk=self.instance.user_id)
            if qs.exists():
                self.add_error("username", "El nombre de usuario ya existe.")
        else:
            if (password1 or password2 or display_name or wants_admin or wants_super) and not has_user:
                self.add_error("username", "El nombre de usuario es obligatorio para crear la cuenta.")

        if username and not has_user and not password1:
            self.add_error("password1", "La contrasena es obligatoria para crear la cuenta.")

        return cleaned

    def save(self, commit=True):
        from django.db import transaction

        instance = super().save(commit=False)

        specialty_choice = self.cleaned_data.get("specialty_choice")
        if specialty_choice:
            instance.specialty = specialty_choice.name
        skills_value = self.cleaned_data.get("skills_choice")
        if skills_value is not None:
            instance.skills = skills_value

        username = self.cleaned_data.get("username")
        display_name = self.cleaned_data.get("display_name")
        password1 = self.cleaned_data.get("password1")
        user_is_staff = self.cleaned_data.get("user_is_staff", False)
        user_is_superuser = self.cleaned_data.get("user_is_superuser", False)

        # is_active se deriva de employment_status (ACTIVE = activo)
        employment_status = self.cleaned_data.get("employment_status", instance.employment_status)
        staff_active = employment_status == EmploymentStatus.ACTIVE

        user = instance.user if instance.user_id else None
        should_create_user = bool(username or password1 or display_name)

        instance.is_active = staff_active
        instance.employment_status = employment_status

        # Usar transacción atómica para que si falla algo, todo se revierta
        # (evita que queden usuarios "huérfanos" si falla la validación del empleado)
        if commit:
            with transaction.atomic():
                if should_create_user:
                    if not user:
                        user = User()
                    if username:
                        user.username = username
                    if display_name:
                        parts = display_name.strip().split(" ", 1)
                        user.first_name = parts[0]
                        user.last_name = parts[1] if len(parts) > 1 else ""
                    else:
                        if instance.first_name:
                            user.first_name = instance.first_name
                        if instance.last_name:
                            user.last_name = instance.last_name
                    if instance.institutional_email and not user.email:
                        user.email = instance.institutional_email
                    if instance.job_position_id:
                        user.role = instance.job_position.role_code
                    user.is_active = bool(staff_active)
                    user.is_staff = bool(user_is_staff)
                    user.is_superuser = bool(user_is_superuser)
                    if password1:
                        user.set_password(password1)
                    user.save()
                    instance.user = user
                elif user:
                    # Sincronizar is_active con usuario existente aunque no se editen credenciales
                    if user.is_active != bool(staff_active):
                        user.is_active = bool(staff_active)
                        user.save(update_fields=["is_active"])

                instance.save()
                self.save_m2m()
        else:
            # Si no commit, preparar usuario sin guardar
            if should_create_user:
                if not user:
                    user = User()
                if username:
                    user.username = username
                if display_name:
                    parts = display_name.strip().split(" ", 1)
                    user.first_name = parts[0]
                    user.last_name = parts[1] if len(parts) > 1 else ""
                user.is_active = bool(staff_active)
                user.is_staff = bool(user_is_staff)
                user.is_superuser = bool(user_is_superuser)
                instance._pending_user = user
                instance._pending_password = password1

        return instance


@admin.register(JobPosition)
class JobPositionAdmin(admin.ModelAdmin):
    form = JobPositionForm
    list_display = ("id", "title", "department", "unit", "role_code", "staff_type", "occupied_by", "is_open", "is_active")
    list_filter = ("department", "unit", "role_code", "staff_type", "is_open", "is_active")
    search_fields = ("title", "department__name", "unit__name")
    change_list_template = "admin/staff/jobposition/change_list.html"
    change_form_template = "admin/staff/jobposition/change_form.html"

    def delete_model(self, request, obj):
        """Impedir eliminar un cargo que tiene un empleado asignado."""
        from django.contrib import messages
        staff = getattr(obj, "staff_member", None)
        if staff:
            staff_name = f"{staff.first_name} {staff.last_name}".strip() or staff.document_id or f"ID {staff.id}"
            messages.error(
                request,
                f"No se puede eliminar el cargo '{obj.title}' porque está asignado al empleado: {staff_name}. "
                "Primero debes reasignar o eliminar al empleado."
            )
            return
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        """Impedir eliminar cargos que tienen empleados asignados (bulk delete)."""
        from django.contrib import messages
        blocked = []
        to_delete = []
        for obj in queryset:
            staff = getattr(obj, "staff_member", None)
            if staff:
                staff_name = f"{staff.first_name} {staff.last_name}".strip() or staff.document_id or f"ID {staff.id}"
                blocked.append(f"'{obj.title}' (asignado a {staff_name})")
            else:
                to_delete.append(obj)
        if blocked:
            messages.error(
                request,
                f"No se pudieron eliminar los siguientes cargos porque tienen empleados asignados: {', '.join(blocked)}. "
                "Primero debes reasignar o eliminar a los empleados."
            )
        for obj in to_delete:
            obj.delete()

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "<path:object_id>/detail/",
                self.admin_site.admin_view(self.detail_view),
                name="staff_jobposition_detail",
            ),
        ]
        return custom_urls + urls

    def detail_view(self, request, object_id):
        obj = get_object_or_404(JobPosition, pk=object_id)
        # Parse work_days string to list of day names
        day_names = {
            "MON": "Lunes",
            "TUE": "Martes",
            "WED": "Miércoles",
            "THU": "Jueves",
            "FRI": "Viernes",
            "SAT": "Sábado",
            "SUN": "Domingo",
        }
        work_days_list = []
        if obj.work_days:
            for day_code in obj.work_days.split(","):
                day_code = day_code.strip().upper()
                if day_code in day_names:
                    work_days_list.append({"code": day_code, "name": day_names[day_code]})
        context = {
            **self.admin_site.each_context(request),
            "title": f"Detalle de Cargo JP{obj.id:04d}",
            "object": obj,
            "work_days_list": work_days_list,
            "opts": self.model._meta,
            "app_label": self.model._meta.app_label,
            "original": obj,
            "changelist_url": reverse("admin:staff_jobposition_changelist"),
            "change_url": reverse("admin:staff_jobposition_change", args=[object_id]),
        }
        return TemplateResponse(request, "admin/staff/jobposition/detail.html", context)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("department", "staff_member__user")

    def occupied_by(self, obj):
        return obj.occupied_by_name or "Disponible"

    occupied_by.short_description = "Ocupado por"


class MedicalStaffAdmin(admin.ModelAdmin):
    form = MedicalStaffForm
    list_display = (
        "id",
        "user",
        "first_name",
        "last_name",
        "department_display",
        "unit_display",
        "job_title",
        "staff_type",
        "specialty",
        "license_number",
        "employment_status",
    )
    search_fields = (
        "user__username",
        "user__first_name",
        "user__last_name",
        "first_name",
        "last_name",
        "document_id",
        "license_number",
        "job_title",
        "specialty",
    )
    list_filter = ("staff_type", "employment_status", "contract_type", "work_shift_type")
    fieldsets = (
        ("Identidad del empleado", {"fields": ("user", "first_name", "last_name", "document_id", "birth_date", "gender", "photo")}),
        ("Contacto", {"fields": ("phone", "institutional_email", "address", "country", "state", "city", "pin_code", "emergency_contact")}),
        ("Cargo y contrato", {"fields": ("department_display", "job_position", "staff_type", "hire_date", "contract_type", "employment_status", "salary_cop")}),
        ("Datos clinicos", {"fields": ("license_number", "years_experience", "certifications", "enabled_areas", "known_languages", "about", "fees_usd")}),
        ("Disponibilidad", {"fields": ("work_shift_type", "availability_notes")}),
        ("Estado", {"fields": ("is_active", "is_admin_profile", "is_floor_doctor", "can_validate_lab", "can_validate_imaging", "has_surgical_privileges")}),
    )
    readonly_fields = ("job_title", "department_display", "unit_display")

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("job_position", "job_position__department", "user")
            .annotate(appointments_total=Count("appointments"))
        )

    def get_ordering(self, request):
        sort = request.GET.get("sort")
        allowed = {
            "created_at",
            "-created_at",
            "first_name",
            "-first_name",
            "last_name",
            "-last_name",
            "employment_status",
            "-employment_status",
            "years_experience",
            "-years_experience",
        }
        if sort in allowed:
            return (sort,)
        return super().get_ordering(request) or ("-created_at",)

    def department_display(self, obj):
        if obj and obj.job_position_id and obj.job_position.department_id:
            return obj.job_position.department
        return "Sin departamento"

    department_display.short_description = "Departamento"

    def unit_display(self, obj):
        if obj and obj.job_position_id:
            return obj.job_position.unit or "Sin unidad"
        return "Sin unidad"

    unit_display.short_description = "Unidad"

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        updated = []
        for name, opts in fieldsets:
            fields = list(opts.get("fields", ()))
            if "user" in fields:
                fields.remove("user")
            updated.append((name, {**opts, "fields": tuple(fields)}))
        return updated

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if "job_position" in form.base_fields:
            if obj and obj.job_position_id:
                form.base_fields["job_position"].queryset = JobPosition.objects.filter(
                    Q(is_open=True) | Q(pk=obj.job_position_id),
                    is_active=True,
                )
            else:
                form.base_fields["job_position"].queryset = JobPosition.objects.filter(is_open=True, is_active=True)
            widget = form.base_fields["job_position"].widget
            for attr in ("can_add_related", "can_change_related", "can_delete_related", "can_view_related"):
                if hasattr(widget, attr):
                    setattr(widget, attr, False)
        return form

    def _parse_extra_info(self, post):
        """Construye el dict de Información Adicional a partir del POST."""
        def rows(fields):
            lists = [(key, post.getlist(name + "[]")) for name, key in fields]
            n = max((len(vals) for _, vals in lists), default=0)
            out = []
            for i in range(n):
                item = {}
                filled = False
                for key, vals in lists:
                    val = vals[i].strip() if i < len(vals) else ""
                    item[key] = val
                    if val:
                        filled = True
                if filled:
                    out.append(item)
            return out

        return {
            "education": rows([("edu_institute", "institute"), ("edu_qualification", "qualification"), ("edu_year", "year")]),
            "experience": rows([("exp_hospital", "hospital"), ("exp_years", "years"), ("exp_year", "year")]),
            "memberships": rows([("member_title", "title"), ("member_year", "year"), ("member_desc", "desc")]),
            "awards": rows([("award_title", "title"), ("award_year", "year"), ("award_desc", "desc")]),
            "social": {
                "facebook": (post.get("social_facebook") or "").strip(),
                "twitter": (post.get("social_twitter") or "").strip(),
                "linkedin": (post.get("social_linkedin") or "").strip(),
                "instagram": (post.get("social_instagram") or "").strip(),
            },
        }

    def save_model(self, request, obj, form, change):
        skills_text = (request.POST.get("skills_text") or "").strip()
        if skills_text:
            obj.skills = skills_text
        obj.extra_info = self._parse_extra_info(request.POST)
        super().save_model(request, obj, form, change)
        self._save_certifications(request, obj)

    def _save_certifications(self, request, obj):
        """Crea/actualiza/borra certificaciones (nombre + archivo) desde el POST."""
        ids = request.POST.getlist("cert_id[]")
        names = request.POST.getlist("cert_name[]")
        keys = request.POST.getlist("cert_filekey[]")
        for i in range(len(names)):
            name = (names[i] or "").strip()
            cid = ids[i] if i < len(ids) else ""
            fkey = keys[i] if i < len(keys) else ""
            upload = request.FILES.get("cert_file_" + fkey) if fkey else None
            if cid:
                cert = StaffCertification.objects.filter(pk=cid, staff=obj).first()
                if not cert:
                    continue
                if not name:
                    cert.delete()
                else:
                    cert.name = name
                    if upload:
                        cert.file = upload
                    cert.save()
            elif name:
                StaffCertification.objects.create(staff=obj, name=name, file=upload)

    def _certifications_rows(self, request, obj):
        """Filas de certificaciones para recargar el formulario (POST o edición)."""
        rows = []
        if request.method == "POST":
            ids = request.POST.getlist("cert_id[]")
            names = request.POST.getlist("cert_name[]")
            keys = request.POST.getlist("cert_filekey[]")
            for i in range(len(names)):
                if not (names[i] or "").strip():
                    continue
                cid = ids[i] if i < len(ids) else ""
                file_url = ""
                if cid:
                    cert = StaffCertification.objects.filter(pk=cid).first()
                    if cert and cert.file:
                        file_url = cert.file.url
                rows.append({"id": cid, "name": names[i], "filekey": keys[i] if i < len(keys) else ("row%d" % i), "file_url": file_url})
        elif obj:
            for cert in obj.certification_files.all():
                rows.append({"id": cert.pk, "name": cert.name, "filekey": "c%d" % cert.pk, "file_url": cert.file.url if cert.file else ""})
        return rows

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        context.setdefault("entity_label", "Empleado")
        context.setdefault("entity_label_plural", "Empleados")
        context.setdefault("active_nav", "employees")
        context.setdefault("changelist_url", reverse("admin:staff_employee_changelist"))
        # Datos de cargos para JavaScript
        job_positions_data = {}
        for jp in JobPosition.objects.filter(is_active=True).select_related("department"):
            job_positions_data[jp.id] = {
                "department": jp.department.name if jp.department else "Sin departamento",
                "staff_type": jp.staff_type,
            }
        import json
        context["job_positions_json"] = json.dumps(job_positions_data)
        # Datos de "Información Adicional" para recargar el formulario (al editar o si hay error)
        if request.method == "POST":
            context["extra_info_data"] = self._parse_extra_info(request.POST)
            context["skills_value"] = (request.POST.get("skills_text") or "").strip()
        else:
            context["extra_info_data"] = getattr(obj, "extra_info", None) or {}
            context["skills_value"] = getattr(obj, "skills", "") or ""
        context["certifications_rows"] = self._certifications_rows(request, obj)
        return super().render_change_form(request, context, add, change, form_url, obj)

    def delete_model(self, request, obj):
        """Eliminar el usuario asociado cuando se elimina un empleado."""
        from django.core.exceptions import ValidationError
        from django.contrib import messages
        try:
            obj.delete()  # El método delete() del modelo maneja user y job_position
        except ValidationError as e:
            messages.error(request, str(e.message if hasattr(e, 'message') else e))

    def delete_queryset(self, request, queryset):
        """Eliminar los usuarios asociados cuando se eliminan empleados en bulk."""
        from django.core.exceptions import ValidationError
        from django.contrib import messages
        for obj in queryset:
            try:
                obj.delete()  # Llamar delete() individualmente para activar la lógica del modelo
            except ValidationError as e:
                messages.error(request, f"No se pudo eliminar {obj}: {str(e.message if hasattr(e, 'message') else e)}")


@admin.register(Doctor)
class DoctorAdmin(MedicalStaffAdmin):
    change_list_template = "admin/staff/medicalstaff/change_list.html"
    change_form_template = "admin/staff/medicalstaff/change_form.html"
    actions = ["activate_doctors", "deactivate_doctors", "suspend_doctors"]

    @admin.action(description="Activar doctores seleccionados")
    def activate_doctors(self, request, queryset):
        from staff.models import EmploymentStatus
        updated = 0
        for doctor in queryset:
            doctor.employment_status = EmploymentStatus.ACTIVE
            doctor.save()
            updated += 1
        self.message_user(request, f"{updated} doctor(es) activado(s). Ahora pueden iniciar sesion.")

    @admin.action(description="Retirar doctores seleccionados")
    def deactivate_doctors(self, request, queryset):
        from staff.models import EmploymentStatus
        updated = 0
        for doctor in queryset:
            doctor.employment_status = EmploymentStatus.INACTIVE
            doctor.save()
            updated += 1
        self.message_user(request, f"{updated} doctor(es) retirado(s). Ya no pueden iniciar sesion.")

    @admin.action(description="Suspender doctores seleccionados")
    def suspend_doctors(self, request, queryset):
        from staff.models import EmploymentStatus
        updated = 0
        for doctor in queryset:
            doctor.employment_status = EmploymentStatus.SUSPENDED
            doctor.save()
            updated += 1
        self.message_user(request, f"{updated} doctor(es) suspendido(s). Ya no pueden iniciar sesion.")

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "<path:object_id>/detail/",
                self.admin_site.admin_view(self.detail_view),
                name="staff_doctor_detail",
            ),
        ]
        return custom_urls + urls

    def detail_view(self, request, object_id):
        obj = get_object_or_404(Doctor, pk=object_id)
        context = {
            **self.admin_site.each_context(request),
            "title": f"Detalle de {obj.first_name} {obj.last_name}",
            "object": obj,
            "opts": self.model._meta,
            "app_label": self.model._meta.app_label,
            "original": obj,
            "changelist_url": reverse("admin:staff_doctor_changelist"),
            "change_url": reverse("admin:staff_doctor_change", args=[object_id]),
            "entity_label": "Doctor",
            "active_nav": "doctors",
        }
        return TemplateResponse(request, "admin/staff/medicalstaff/detail.html", context)

    def get_queryset(self, request):
        return super().get_queryset(request).filter(staff_type=StaffType.DOCTOR)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if "job_position" in form.base_fields:
            form.base_fields["job_position"].queryset = form.base_fields["job_position"].queryset.filter(
                staff_type=StaffType.DOCTOR
            )
        if "staff_type" in form.base_fields:
            form.base_fields["staff_type"].initial = StaffType.DOCTOR
        return form

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        context["entity_label"] = "Doctor"
        context["entity_label_plural"] = "Doctores"
        context["active_nav"] = "doctors"
        context["changelist_url"] = reverse("admin:staff_doctor_changelist")
        return super().render_change_form(request, context, add, change, form_url, obj)


@admin.register(Employee)
class EmployeeAdmin(MedicalStaffAdmin):
    change_list_template = "admin/staff/employee/change_list.html"
    change_form_template = "admin/staff/medicalstaff/change_form.html"
    actions = ["activate_employees", "deactivate_employees", "suspend_employees"]

    @admin.action(description="Activar empleados seleccionados")
    def activate_employees(self, request, queryset):
        from staff.models import EmploymentStatus
        updated = 0
        for employee in queryset:
            employee.employment_status = EmploymentStatus.ACTIVE
            employee.save()
            updated += 1
        self.message_user(request, f"{updated} empleado(s) activado(s). Ahora pueden iniciar sesion.")

    @admin.action(description="Retirar empleados seleccionados")
    def deactivate_employees(self, request, queryset):
        from staff.models import EmploymentStatus
        updated = 0
        for employee in queryset:
            employee.employment_status = EmploymentStatus.INACTIVE
            employee.save()
            updated += 1
        self.message_user(request, f"{updated} empleado(s) retirado(s). Ya no pueden iniciar sesion.")

    @admin.action(description="Suspender empleados seleccionados")
    def suspend_employees(self, request, queryset):
        from staff.models import EmploymentStatus
        updated = 0
        for employee in queryset:
            employee.employment_status = EmploymentStatus.SUSPENDED
            employee.save()
            updated += 1
        self.message_user(request, f"{updated} empleado(s) suspendido(s). Ya no pueden iniciar sesion.")

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "<path:object_id>/detail/",
                self.admin_site.admin_view(self.detail_view),
                name="staff_employee_detail",
            ),
        ]
        return custom_urls + urls

    def detail_view(self, request, object_id):
        obj = get_object_or_404(Employee, pk=object_id)
        context = {
            **self.admin_site.each_context(request),
            "title": f"Detalle de {obj.first_name} {obj.last_name}",
            "object": obj,
            "opts": self.model._meta,
            "app_label": self.model._meta.app_label,
            "original": obj,
            "changelist_url": reverse("admin:staff_employee_changelist"),
            "change_url": reverse("admin:staff_employee_change", args=[object_id]),
            "entity_label": "Empleado",
            "active_nav": "employees",
        }
        return TemplateResponse(request, "admin/staff/employee/detail.html", context)

    def get_queryset(self, request):
        return super().get_queryset(request).exclude(staff_type=StaffType.DOCTOR)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if "job_position" in form.base_fields:
            form.base_fields["job_position"].queryset = form.base_fields["job_position"].queryset.exclude(
                staff_type=StaffType.DOCTOR
            )
        return form

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        context["entity_label"] = "Empleado"
        context["entity_label_plural"] = "Empleados"
        context["active_nav"] = "employees"
        context["changelist_url"] = reverse("admin:staff_employee_changelist")
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_list_per_page(self, request):
        per_page = request.GET.get("per_page")
        if per_page:
            try:
                value = int(per_page)
            except (TypeError, ValueError):
                value = None
            if value in (10, 20, 50):
                return value
        return super().get_list_per_page(request)

    def save_model(self, request, obj, form, change):
        if not obj.created_by:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        if obj.user and not obj.user.created_by:
            obj.user.created_by = request.user
            obj.user.save(update_fields=["created_by"])

    def changelist_view(self, request, extra_context=None):
        if request.GET.get("export") == "csv":
            cl = self.get_changelist_instance(request)
            queryset = cl.get_queryset(request)
            return self._export_csv(queryset)
        return super().changelist_view(request, extra_context=extra_context)

    def _export_csv(self, queryset):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="empleados.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "ID",
                "Documento",
                "Nombre",
                "Departamento",
                "Cargo",
                "Tipo",
                "Especialidad",
                "Experiencia",
                "Total citas",
                "Estado laboral",
                "Activo",
            ]
        )
        for staff in queryset:
            if staff.user and staff.user.get_full_name():
                full_name = staff.user.get_full_name()
            elif staff.first_name or staff.last_name:
                full_name = f"{staff.first_name} {staff.last_name}".strip()
            elif staff.user:
                full_name = staff.user.username
            else:
                full_name = staff.document_id or ""
            department = staff.job_position.department if staff.job_position_id else ""
            writer.writerow(
                [
                    staff.id,
                    staff.document_id or "",
                    full_name,
                    department,
                    staff.job_title or "",
                    staff.get_staff_type_display(),
                    staff.specialty or "",
                    staff.years_experience,
                    getattr(staff, "appointments_total", 0) or 0,
                    staff.get_employment_status_display(),
                    "Si" if staff.is_active else "No",
                ]
            )
        return response
