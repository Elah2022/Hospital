from django.db import migrations


def update_roles(apps, schema_editor):
    SystemRole = apps.get_model("users", "SystemRole")

    # Eliminar roles antiguos
    SystemRole.objects.all().delete()

    # Crear los 8 roles especificos
    roles = [
        ("SUPERUSER", "Superusuario"),
        ("ADMIN", "Administrador"),
        ("DOCTOR", "Doctor"),
        ("NURSE", "Enfermero"),
        ("TECHNICIAN", "Tecnólogo"),
        ("RECEPTION", "Recepcionista"),
        ("JANITOR", "Conserje"),
        ("PATIENT", "Paciente"),
    ]

    for code, name in roles:
        SystemRole.objects.create(
            code=code,
            name=name,
            description="",
            is_active=True,
        )


def reverse_update_roles(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0006_alter_systemrole_code_alter_user_role"),
    ]

    operations = [
        migrations.RunPython(update_roles, reverse_update_roles),
    ]
