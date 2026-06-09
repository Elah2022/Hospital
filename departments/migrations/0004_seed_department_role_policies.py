from django.db import migrations


def seed_role_policies(apps, schema_editor):
    Department = apps.get_model("departments", "Department")
    DepartmentRolePolicy = apps.get_model("departments", "DepartmentRolePolicy")

    defaults = {
        "emergencias": ["EMERGENCY_DOCTOR", "DOCTOR", "NURSE", "RECEPTION", "TECHNICIAN"],
        "hospitalizacion": ["DOCTOR", "NURSE", "TECHNICIAN"],
        "radiologia": ["TECHNICIAN", "DOCTOR"],
        "laboratorio": ["TECHNICIAN"],
        "uci": ["DOCTOR", "NURSE"],
        "cirugia-general": ["DOCTOR", "NURSE", "TECHNICIAN"],
        "medicina-interna": ["DOCTOR", "NURSE"],
        "ortopedia": ["DOCTOR", "NURSE"],
        "cardiologia": ["DOCTOR", "NURSE"],
        "neurologia": ["DOCTOR", "NURSE"],
        "traumatologia": ["DOCTOR", "NURSE"],
        "patologia": ["TECHNICIAN", "DOCTOR"],
        "departamento-administrativo": ["ADMINISTRATIVE", "PHARMACIST", "RECEPTION"],
    }

    for department_code, role_codes in defaults.items():
        department = Department.objects.filter(code=department_code).first()
        if not department:
            continue
        for role_code in role_codes:
            DepartmentRolePolicy.objects.get_or_create(
                department=department,
                role_code=role_code,
                defaults={"is_active": True},
            )


def reverse_seed_role_policies(apps, schema_editor):
    DepartmentRolePolicy = apps.get_model("departments", "DepartmentRolePolicy")
    DepartmentRolePolicy.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("departments", "0005_departmentrolepolicy_departmentstaffshift_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_role_policies, reverse_seed_role_policies),
    ]
