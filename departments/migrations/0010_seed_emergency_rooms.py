from django.db import migrations


def seed_emergency_rooms(apps, schema_editor):
    Department = apps.get_model("departments", "Department")
    DepartmentUnit = apps.get_model("departments", "DepartmentUnit")
    DepartmentRoom = apps.get_model("departments", "DepartmentRoom")

    emergency = Department.objects.filter(code="emergencias").first()
    if not emergency:
        return

    clinic = DepartmentUnit.objects.filter(department=emergency, unit_type="CLINIC").first()
    hospitalization = DepartmentUnit.objects.filter(department=emergency, unit_type="HOSPITALIZATION").first()
    if not clinic or not hospitalization:
        return

    clinic_rooms = [
        ("Clinica - Sala de espera", "WAITING_ROOM"),
        ("Clinica - Consultorio medico", "CONSULT_ROOM"),
        ("Clinica - Bano", "BATHROOM"),
        ("Clinica - Recepcion", "RECEPTION"),
        ("Clinica - Corredor", "CORRIDOR"),
        ("Clinica - Sala comun", "COMMON_ROOM"),
        ("Clinica - Armario de limpieza", "CLEANING_CLOSET"),
    ]
    for name, room_type in clinic_rooms:
        DepartmentRoom.objects.get_or_create(
            department=emergency,
            name=name,
            defaults={
                "unit": clinic,
                "room_type": room_type,
                "bed_capacity": 1,
                "is_active": True,
            },
        )

    hospitalization_rooms = [
        ("Hospitalizacion - Centro de trauma", "TRAUMA_CENTER"),
        ("Hospitalizacion - Sala de observacion", "OBSERVATION"),
        ("Hospitalizacion - Estacion de enfermeras", "NURSE_STATION"),
        ("Hospitalizacion - Sala de guardia", "GUARD_ROOM"),
    ]
    for name, room_type in hospitalization_rooms:
        DepartmentRoom.objects.get_or_create(
            department=emergency,
            name=name,
            defaults={
                "unit": hospitalization,
                "room_type": room_type,
                "bed_capacity": 1,
                "is_active": True,
            },
        )


def reverse_emergency_rooms(apps, schema_editor):
    DepartmentRoom = apps.get_model("departments", "DepartmentRoom")
    DepartmentRoom.objects.filter(
        name__in=[
            "Clinica - Sala de espera",
            "Clinica - Consultorio medico",
            "Clinica - Bano",
            "Clinica - Recepcion",
            "Clinica - Corredor",
            "Clinica - Sala comun",
            "Clinica - Armario de limpieza",
            "Hospitalizacion - Centro de trauma",
            "Hospitalizacion - Sala de observacion",
            "Hospitalizacion - Estacion de enfermeras",
            "Hospitalizacion - Sala de guardia",
        ]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("departments", "0009_seed_emergency_units"),
    ]

    operations = [
        migrations.RunPython(seed_emergency_rooms, reverse_emergency_rooms),
    ]
