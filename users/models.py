from django.contrib.auth.models import AbstractUser
from django.db import models


class UserRole(models.TextChoices):
    # 8 Roles principales (4 de StaffType + 4 adicionales)
    SUPERUSER = "SUPERUSER", "Superusuario"
    ADMIN = "ADMIN", "Administrador"
    DOCTOR = "DOCTOR", "Médico"
    NURSE = "NURSE", "Enfermería"
    HEAD_NURSE = "HEAD_NURSE", "Enfermera Jefe"
    TECHNICIAN = "TECHNICIAN", "Tecnólogo"
    CONCIERGE = "CONCIERGE", "Conserje"
    RECEPTION = "RECEPTION", "Recepcionista"
    PATIENT = "PATIENT", "Paciente"
    # Roles legacy (compatibilidad)
    PHARMACIST = "PHARMACIST", "Farmaceutico"
    ADMINISTRATIVE = "ADMINISTRATIVE", "Administrativo"
    EMERGENCY_DOCTOR = "EMERGENCY_DOCTOR", "Medico de emergencias"


class SystemRole(models.Model):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    # base_role defines which UserRole permissions this role inherits
    base_role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        null=True,
        blank=True,
        help_text="El rol base del que hereda permisos. Si es nulo, usa el código como rol."
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        indexes = [models.Index(fields=["code", "is_active"])]

    def __str__(self) -> str:
        return self.name

    def get_effective_role(self) -> str:
        """Returns the role code used for permission checks."""
        return self.base_role if self.base_role else self.code


class PermissionCategory(models.TextChoices):
    PRINCIPAL = "PRINCIPAL", "Principal"
    MEDICO = "MEDICO", "Médico"
    ADMINISTRAR = "ADMINISTRAR", "Administrar"
    SISTEMA = "SISTEMA", "Sistema"  # Solo superusuarios


class PermissionModule(models.TextChoices):
    # Principal
    PACIENTES = "PACIENTES", "Pacientes"
    DOCTORES = "DOCTORES", "Doctores"
    VISITAS = "VISITAS", "Visitas"
    SOLICITUDES = "SOLICITUDES", "Solicitudes"
    EQUIPO = "EQUIPO", "Equipo"
    LABORATORIO = "LABORATORIO", "Laboratorio"
    MENSAJES = "MENSAJES", "Mensajes"
    CONTACTOS = "CONTACTOS", "Contactos"
    NOTIFICACIONES = "NOTIFICACIONES", "Notificaciones"
    # Médico
    RESULTADOS_LAB = "RESULTADOS_LAB", "Resultados de laboratorio"
    HISTORIAL_MEDICO = "HISTORIAL_MEDICO", "Historial médico"
    RECETAS = "RECETAS", "Recetas médicas"
    DIAGNOSTICOS = "DIAGNOSTICOS", "Diagnósticos"
    # Administrar
    FARMACIA = "FARMACIA", "Farmacia"
    PERSONAL = "PERSONAL", "Personal"
    AJUSTES = "AJUSTES", "Ajustes"
    REPORTES = "REPORTES", "Reportes"
    INVENTARIO = "INVENTARIO", "Inventario"
    # Sistema (solo superusuarios)
    USUARIOS = "USUARIOS", "Usuarios del sistema"
    ROLES = "ROLES", "Roles y permisos"
    CONFIGURACION = "CONFIGURACION", "Configuración del sistema"
    LOGS = "LOGS", "Logs del sistema"


# Mapping of modules to categories
MODULE_CATEGORIES = {
    "PACIENTES": "PRINCIPAL",
    "DOCTORES": "PRINCIPAL",
    "VISITAS": "PRINCIPAL",
    "SOLICITUDES": "PRINCIPAL",
    "EQUIPO": "PRINCIPAL",
    "LABORATORIO": "PRINCIPAL",
    "MENSAJES": "PRINCIPAL",
    "CONTACTOS": "PRINCIPAL",
    "NOTIFICACIONES": "PRINCIPAL",
    "RESULTADOS_LAB": "MEDICO",
    "HISTORIAL_MEDICO": "MEDICO",
    "RECETAS": "MEDICO",
    "DIAGNOSTICOS": "MEDICO",
    "FARMACIA": "ADMINISTRAR",
    "PERSONAL": "ADMINISTRAR",
    "AJUSTES": "ADMINISTRAR",
    "REPORTES": "ADMINISTRAR",
    "INVENTARIO": "ADMINISTRAR",
    "USUARIOS": "SISTEMA",
    "ROLES": "SISTEMA",
    "CONFIGURACION": "SISTEMA",
    "LOGS": "SISTEMA",
}

# Module descriptions
MODULE_DESCRIPTIONS = {
    "PACIENTES": "Gestionar información de pacientes registrados",
    "DOCTORES": "Administrar datos y horarios de doctores",
    "VISITAS": "Control de visitas y citas médicas",
    "SOLICITUDES": "Gestionar solicitudes de servicios",
    "EQUIPO": "Administrar equipos médicos",
    "LABORATORIO": "Gestionar órdenes de laboratorio",
    "MENSAJES": "Sistema de mensajería interna",
    "CONTACTOS": "Directorio de contactos",
    "NOTIFICACIONES": "Configurar y ver notificaciones",
    "RESULTADOS_LAB": "Ver y gestionar resultados de análisis",
    "HISTORIAL_MEDICO": "Acceso al historial clínico",
    "RECETAS": "Crear y gestionar recetas médicas",
    "DIAGNOSTICOS": "Registrar diagnósticos médicos",
    "FARMACIA": "Gestionar inventario y despacho de medicamentos",
    "PERSONAL": "Administrar empleados y turnos",
    "AJUSTES": "Configuración general del sistema",
    "REPORTES": "Generar y ver reportes",
    "INVENTARIO": "Control de inventario general",
    "USUARIOS": "Gestionar usuarios del sistema",
    "ROLES": "Configurar roles y permisos",
    "CONFIGURACION": "Parámetros del sistema",
    "LOGS": "Ver registros de actividad",
}

# Modules that require superuser to grant (admins cannot grant these)
SUPERUSER_ONLY_MODULES = {
    "USUARIOS", "ROLES", "CONFIGURACION", "LOGS",  # Sistema category
    "PERSONAL",  # Only superuser can grant access to staff management
    "AJUSTES",   # Only superuser can grant system settings
}

# Default permissions per role (C=create, E=edit, D=delete, V=view)
# Format: {role_code: {module: "CEDV" flags}}
DEFAULT_ROLE_PERMISSIONS = {
    "SUPERUSER": {
        # All permissions
        module: "CEDV" for module in PermissionModule.values
    },
    "ADMIN": {
        "PACIENTES": "CEDV", "DOCTORES": "CEDV", "VISITAS": "CEDV",
        "SOLICITUDES": "CEDV", "EQUIPO": "CEDV", "LABORATORIO": "CEDV",
        "MENSAJES": "CEDV", "CONTACTOS": "CEDV", "NOTIFICACIONES": "CEDV",
        "RESULTADOS_LAB": "V", "HISTORIAL_MEDICO": "V",
        "FARMACIA": "CEDV", "REPORTES": "CEDV", "INVENTARIO": "CEDV",
    },
    "DOCTOR": {
        "PACIENTES": "EV", "VISITAS": "CEV", "SOLICITUDES": "CV",
        "LABORATORIO": "CV", "MENSAJES": "CEV", "CONTACTOS": "V",
        "NOTIFICACIONES": "V", "RESULTADOS_LAB": "V",
        "HISTORIAL_MEDICO": "CEV", "RECETAS": "CEV", "DIAGNOSTICOS": "CEV",
    },
    "NURSE": {
        "PACIENTES": "EV", "VISITAS": "EV", "SOLICITUDES": "CV",
        "LABORATORIO": "V", "MENSAJES": "CEV", "CONTACTOS": "V",
        "NOTIFICACIONES": "V", "RESULTADOS_LAB": "V",
        "HISTORIAL_MEDICO": "EV", "RECETAS": "V",
    },
    "HEAD_NURSE": {
        "PACIENTES": "CEDV", "VISITAS": "CEDV", "SOLICITUDES": "CEDV",
        "LABORATORIO": "V", "MENSAJES": "CEDV", "CONTACTOS": "CEV",
        "NOTIFICACIONES": "CEDV", "RESULTADOS_LAB": "V",
        "HISTORIAL_MEDICO": "CEDV", "RECETAS": "V",
        "PERSONAL": "EV", "REPORTES": "V",
    },
    "TECHNICIAN": {
        "PACIENTES": "V", "SOLICITUDES": "V", "LABORATORIO": "CEV",
        "MENSAJES": "CEV", "NOTIFICACIONES": "V",
        "RESULTADOS_LAB": "CEDV", "EQUIPO": "EV",
    },
    "RECEPTION": {
        "PACIENTES": "CEV", "VISITAS": "CEDV", "SOLICITUDES": "CEV",
        "MENSAJES": "CEV", "CONTACTOS": "CEDV", "NOTIFICACIONES": "V",
    },
    "CONCIERGE": {
        "PACIENTES": "V", "VISITAS": "V", "MENSAJES": "V",
        "CONTACTOS": "V", "NOTIFICACIONES": "V",
    },
    "PATIENT": {
        "VISITAS": "V", "MENSAJES": "V", "NOTIFICACIONES": "V",
        "HISTORIAL_MEDICO": "V", "RECETAS": "V", "RESULTADOS_LAB": "V",
    },
}


class RolePermission(models.Model):
    """Stores permissions for each role per module."""
    role = models.ForeignKey(
        SystemRole,
        on_delete=models.CASCADE,
        related_name="permissions"
    )
    module = models.CharField(max_length=30, choices=PermissionModule.choices)
    can_create = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)
    can_view = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("role", "module")
        ordering = ("role", "module")
        indexes = [
            models.Index(fields=["role", "module"]),
        ]

    def __str__(self):
        return f"{self.role.code} - {self.module}"

    @property
    def allow_all(self):
        return self.can_create and self.can_edit and self.can_delete and self.can_view


class User(AbstractUser):
    # Role field - can store UserRole codes or custom SystemRole codes
    role = models.CharField(max_length=40, default=UserRole.RECEPTION)
    display_name = models.CharField(max_length=150, blank=True)
    created_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_users",
    )
    # Password reset fields
    password_reset_token = models.CharField(max_length=100, null=True, blank=True)
    password_reset_expires = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["role"])]

    def save(self, *args, **kwargs):
        # Un superusuario de Django no debe quedarse con el rol por defecto
        # (Recepcionista); se le asigna el rol de Superusuario.
        if self.is_superuser and self.role == UserRole.RECEPTION:
            self.role = UserRole.SUPERUSER
        super().save(*args, **kwargs)

    def has_role(self, role_code: str) -> bool:
        return self.get_effective_role() == role_code

    def has_any_role(self, *role_codes: str) -> bool:
        return self.get_effective_role() in role_codes

    def get_effective_role(self) -> str:
        """Returns the base role for permission checks.
        If user has a custom role, looks up the base_role from SystemRole.
        """
        # Check if it's a standard UserRole
        standard_roles = {choice[0] for choice in UserRole.choices}
        if self.role in standard_roles:
            return self.role
        # Look up base_role from SystemRole
        try:
            system_role = SystemRole.objects.get(code=self.role)
            return system_role.get_effective_role()
        except SystemRole.DoesNotExist:
            return self.role

    def delete(self, *args, **kwargs):
        """Prevent deletion if this is the last admin/superuser."""
        from django.core.exceptions import ValidationError
        if self.is_superuser or self.is_staff:
            # Count remaining admins excluding this one
            remaining_admins = User.objects.filter(
                models.Q(is_superuser=True) | models.Q(is_staff=True)
            ).exclude(pk=self.pk).count()
            if remaining_admins == 0:
                raise ValidationError("No se puede eliminar el ultimo administrador del sistema.")
        return super().delete(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"
