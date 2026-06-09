from django.db import migrations


def seed_emergency_units(apps, schema_editor):
    Department = apps.get_model("departments", "Department")
    DepartmentUnit = apps.get_model("departments", "DepartmentUnit")
    DepartmentUnitRoomRequirement = apps.get_model("departments", "DepartmentUnitRoomRequirement")
    DepartmentUnitStaffRequirement = apps.get_model("departments", "DepartmentUnitStaffRequirement")

    emergency = Department.objects.filter(code="emergencias").first()
    if not emergency:
        return

    clinic, _ = DepartmentUnit.objects.get_or_create(
        department=emergency,
        unit_type="CLINIC",
        defaults={
            "name": "Clinica de urgencias",
            "description": "Atencion ambulatoria inicial en urgencias.",
            "is_active": True,
        },
    )
    hospitalization, _ = DepartmentUnit.objects.get_or_create(
        department=emergency,
        unit_type="HOSPITALIZATION",
        defaults={
            "name": "Hospitalizacion / Observacion",
            "description": "Observacion y hospitalizacion dentro de urgencias.",
            "is_active": True,
        },
    )

    clinic_required_rooms = ["WAITING_ROOM", "CONSULT_ROOM", "BATHROOM", "RECEPTION"]
    clinic_optional_rooms = ["CORRIDOR", "COMMON_ROOM", "CLEANING_CLOSET"]
    for room_type in clinic_required_rooms:
        DepartmentUnitRoomRequirement.objects.update_or_create(
            unit=clinic,
            room_type=room_type,
            defaults={"is_required": True},
        )
    for room_type in clinic_optional_rooms:
        DepartmentUnitRoomRequirement.objects.update_or_create(
            unit=clinic,
            room_type=room_type,
            defaults={"is_required": False},
        )

    hospitalization_required_rooms = ["TRAUMA_CENTER", "OBSERVATION", "NURSE_STATION", "GUARD_ROOM"]
    for room_type in hospitalization_required_rooms:
        DepartmentUnitRoomRequirement.objects.update_or_create(
            unit=hospitalization,
            room_type=room_type,
            defaults={"is_required": True},
        )

    DepartmentUnitStaffRequirement.objects.update_or_create(
        unit=clinic,
        staff_type="DOCTOR",
        shift_block="ANY",
        defaults={"min_count": 1, "is_required": True, "role_title": "Medico clinica"},
    )
    DepartmentUnitStaffRequirement.objects.update_or_create(
        unit=clinic,
        staff_type="NURSE",
        shift_block="ANY",
        defaults={"min_count": 1, "is_required": True, "role_title": "Enfermeria recepcion/triage"},
    )
    DepartmentUnitStaffRequirement.objects.update_or_create(
        unit=clinic,
        staff_type="ORDERLY",
        shift_block="ANY",
        defaults={"min_count": 1, "is_required": False, "role_title": "Camillero"},
    )
    DepartmentUnitStaffRequirement.objects.update_or_create(
        unit=clinic,
        staff_type="CONCIERGE",
        shift_block="ANY",
        defaults={"min_count": 1, "is_required": False, "role_title": "Conserje"},
    )

    for shift_block in ("DAY", "NIGHT"):
        DepartmentUnitStaffRequirement.objects.update_or_create(
            unit=hospitalization,
            staff_type="DOCTOR",
            shift_block=shift_block,
            defaults={"min_count": 1, "is_required": True, "role_title": "Medico hospitalizacion"},
        )
        DepartmentUnitStaffRequirement.objects.update_or_create(
            unit=hospitalization,
            staff_type="NURSE",
            shift_block=shift_block,
            defaults={"min_count": 1, "is_required": True, "role_title": "Enfermeria hospitalizacion"},
        )
        DepartmentUnitStaffRequirement.objects.update_or_create(
            unit=hospitalization,
            staff_type="ORDERLY",
            shift_block=shift_block,
            defaults={"min_count": 1, "is_required": True, "role_title": "Camillero"},
        )


def reverse_emergency_units(apps, schema_editor):
    Department = apps.get_model("departments", "Department")
    DepartmentUnit = apps.get_model("departments", "DepartmentUnit")

    emergency = Department.objects.filter(code="emergencias").first()
    if not emergency:
        return
    DepartmentUnit.objects.filter(
        department=emergency,
        unit_type__in=["CLINIC", "HOSPITALIZATION"],
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("departments", "0008_departmentstaffshift_shift_block_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_emergency_units, reverse_emergency_units),
    ]
