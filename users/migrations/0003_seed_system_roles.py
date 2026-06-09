from django.db import migrations


def seed_roles(apps, schema_editor):
    SystemRole = apps.get_model("users", "SystemRole")
    User = apps.get_model("users", "User")

    roles = [
        ("ADMIN", "Administrador"),
        ("DOCTOR", "Medico"),
        ("RECEPTION", "Recepcionista"),
        ("NURSE", "Enfermeria"),
        ("PHARMACIST", "Farmaceutica"),
        ("ADMINISTRATIVE", "Administrativo"),
        ("EMERGENCY_DOCTOR", "Medico general de emergencias"),
        ("TECHNICIAN", "Tecnico"),
    ]

    role_by_code = {}
    for code, name in roles:
        role_obj, _ = SystemRole.objects.get_or_create(
            code=code,
            defaults={"name": name, "description": f"Rol del sistema: {name}", "is_active": True},
        )
        role_by_code[code] = role_obj

    for user in User.objects.all().iterator():
        if user.role and user.role in role_by_code:
            user.roles.add(role_by_code[user.role])


def reverse_seed_roles(apps, schema_editor):
    SystemRole = apps.get_model("users", "SystemRole")
    SystemRole.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0002_alter_user_role_systemrole_user_roles"),
    ]

    operations = [
        migrations.RunPython(seed_roles, reverse_seed_roles),
    ]
