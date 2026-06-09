from django.db import migrations


def seed_default_departments(apps, schema_editor):
    Department = apps.get_model("departments", "Department")

    defaults = [
        {
            "code": "emergencias",
            "name": "Emergencias",
            "requires_chief": True,
            "care_model": "ACUTE_CARE",
            "stay_model": "SHORT_STAY",
            "max_capacity": 40,
        },
        {
            "code": "hospitalizacion",
            "name": "Hospitalizacion",
            "requires_chief": True,
            "care_model": "ACUTE_CARE",
            "stay_model": "LONG_STAY",
            "max_capacity": 120,
        },
        {
            "code": "radiologia",
            "name": "Radiologia",
            "requires_chief": False,
            "care_model": "DIAGNOSTIC",
            "stay_model": "NONE",
            "max_capacity": 0,
        },
        {
            "code": "laboratorio",
            "name": "Laboratorio",
            "requires_chief": False,
            "care_model": "DIAGNOSTIC",
            "stay_model": "NONE",
            "max_capacity": 0,
        },
        {
            "code": "uci",
            "name": "UCI",
            "requires_chief": True,
            "care_model": "ACUTE_CARE",
            "stay_model": "LONG_STAY",
            "max_capacity": 24,
        },
        {
            "code": "cirugia-general",
            "name": "Cirugia general",
            "requires_chief": True,
            "care_model": "SPECIALTY",
            "stay_model": "LONG_STAY",
            "max_capacity": 50,
        },
        {
            "code": "medicina-interna",
            "name": "Medicina interna",
            "requires_chief": True,
            "care_model": "SPECIALTY",
            "stay_model": "LONG_STAY",
            "max_capacity": 70,
        },
        {
            "code": "ortopedia",
            "name": "Ortopedia",
            "requires_chief": True,
            "care_model": "SPECIALTY",
            "stay_model": "LONG_STAY",
            "max_capacity": 45,
        },
        {
            "code": "cardiologia",
            "name": "Cardiologia",
            "requires_chief": True,
            "care_model": "SPECIALTY",
            "stay_model": "LONG_STAY",
            "max_capacity": 40,
        },
        {
            "code": "neurologia",
            "name": "Neurologia",
            "requires_chief": True,
            "care_model": "SPECIALTY",
            "stay_model": "LONG_STAY",
            "max_capacity": 35,
        },
        {
            "code": "traumatologia",
            "name": "Traumatologia",
            "requires_chief": True,
            "care_model": "SPECIALTY",
            "stay_model": "LONG_STAY",
            "max_capacity": 35,
        },
        {
            "code": "patologia",
            "name": "Patologia",
            "requires_chief": True,
            "care_model": "DIAGNOSTIC",
            "stay_model": "NONE",
            "max_capacity": 0,
        },
        {
            "code": "departamento-administrativo",
            "name": "Departamento administrativo",
            "requires_chief": False,
            "care_model": "ADMINISTRATIVE",
            "stay_model": "NONE",
            "max_capacity": 0,
        },
    ]

    for item in defaults:
        Department.objects.get_or_create(
            code=item["code"],
            defaults=item,
        )


def reverse_seed_default_departments(apps, schema_editor):
    Department = apps.get_model("departments", "Department")
    Department.objects.filter(
        code__in=[
            "emergencias",
            "hospitalizacion",
            "radiologia",
            "laboratorio",
            "uci",
            "cirugia-general",
            "medicina-interna",
            "ortopedia",
            "cardiologia",
            "neurologia",
            "traumatologia",
            "patologia",
            "departamento-administrativo",
        ]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("departments", "0002_initial"),
    ]

    operations = [
        migrations.RunPython(seed_default_departments, reverse_seed_default_departments),
    ]
