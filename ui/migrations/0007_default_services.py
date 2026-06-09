# Generated manually - Default hospital services

from django.db import migrations


def create_default_services(apps, schema_editor):
    """Create default hospital services with realistic prices."""
    ServiceCharge = apps.get_model('ui', 'ServiceCharge')

    # Only create if no services exist
    if ServiceCharge.objects.exists():
        return

    services = [
        # CONSULTAS
        {"category": "CONSULTA", "code": "CON-001", "name": "Consulta General", "base_amount": 50.00},
        {"category": "CONSULTA", "code": "CON-002", "name": "Consulta Especialista", "base_amount": 80.00},
        {"category": "CONSULTA", "code": "CON-003", "name": "Consulta Pediatría", "base_amount": 60.00},
        {"category": "CONSULTA", "code": "CON-004", "name": "Consulta Ginecología", "base_amount": 75.00},
        {"category": "CONSULTA", "code": "CON-005", "name": "Consulta Cardiología", "base_amount": 90.00},
        {"category": "CONSULTA", "code": "CON-006", "name": "Consulta Dermatología", "base_amount": 70.00},
        {"category": "CONSULTA", "code": "CON-007", "name": "Consulta Oftalmología", "base_amount": 70.00},
        {"category": "CONSULTA", "code": "CON-008", "name": "Consulta Traumatología", "base_amount": 85.00},

        # LABORATORIO
        {"category": "LABORATORIO", "code": "LAB-001", "name": "Hemograma Completo", "base_amount": 25.00},
        {"category": "LABORATORIO", "code": "LAB-002", "name": "Química Sanguínea (12 elementos)", "base_amount": 45.00},
        {"category": "LABORATORIO", "code": "LAB-003", "name": "Perfil Lipídico", "base_amount": 35.00},
        {"category": "LABORATORIO", "code": "LAB-004", "name": "Glucosa en Sangre", "base_amount": 12.00},
        {"category": "LABORATORIO", "code": "LAB-005", "name": "Examen General de Orina", "base_amount": 15.00},
        {"category": "LABORATORIO", "code": "LAB-006", "name": "Prueba de Embarazo (sangre)", "base_amount": 20.00},
        {"category": "LABORATORIO", "code": "LAB-007", "name": "TSH (Tiroides)", "base_amount": 30.00},
        {"category": "LABORATORIO", "code": "LAB-008", "name": "Perfil Hepático", "base_amount": 40.00},
        {"category": "LABORATORIO", "code": "LAB-009", "name": "Tiempo de Coagulación", "base_amount": 18.00},
        {"category": "LABORATORIO", "code": "LAB-010", "name": "Antígeno Prostático (PSA)", "base_amount": 35.00},

        # IMAGENOLOGÍA
        {"category": "IMAGENOLOGIA", "code": "IMG-001", "name": "Radiografía de Tórax", "base_amount": 40.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-002", "name": "Radiografía de Extremidades", "base_amount": 35.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-003", "name": "Ecografía Abdominal", "base_amount": 60.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-004", "name": "Ecografía Pélvica", "base_amount": 55.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-005", "name": "Ecografía Obstétrica", "base_amount": 65.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-006", "name": "Tomografía (TAC) Simple", "base_amount": 180.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-007", "name": "Tomografía (TAC) Contrastada", "base_amount": 250.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-008", "name": "Resonancia Magnética", "base_amount": 350.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-009", "name": "Mamografía", "base_amount": 70.00},
        {"category": "IMAGENOLOGIA", "code": "IMG-010", "name": "Electrocardiograma", "base_amount": 30.00},

        # PROCEDIMIENTOS
        {"category": "PROCEDIMIENTO", "code": "PRO-001", "name": "Curación de Herida Simple", "base_amount": 25.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-002", "name": "Curación de Herida Compleja", "base_amount": 45.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-003", "name": "Sutura (hasta 5 puntos)", "base_amount": 50.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-004", "name": "Sutura (más de 5 puntos)", "base_amount": 80.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-005", "name": "Retiro de Puntos", "base_amount": 15.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-006", "name": "Inyección Intramuscular", "base_amount": 10.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-007", "name": "Inyección Intravenosa", "base_amount": 15.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-008", "name": "Nebulización", "base_amount": 20.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-009", "name": "Yeso / Férula", "base_amount": 60.00},
        {"category": "PROCEDIMIENTO", "code": "PRO-010", "name": "Extracción de Cuerpo Extraño", "base_amount": 40.00},

        # HOSPITALIZACIÓN
        {"category": "HOSPITALIZACION", "code": "HOS-001", "name": "Habitación Compartida (día)", "base_amount": 120.00},
        {"category": "HOSPITALIZACION", "code": "HOS-002", "name": "Habitación Individual (día)", "base_amount": 180.00},
        {"category": "HOSPITALIZACION", "code": "HOS-003", "name": "Suite (día)", "base_amount": 300.00},
        {"category": "HOSPITALIZACION", "code": "HOS-004", "name": "UCI (día)", "base_amount": 500.00},
        {"category": "HOSPITALIZACION", "code": "HOS-005", "name": "Observación (hasta 6 horas)", "base_amount": 80.00},
        {"category": "HOSPITALIZACION", "code": "HOS-006", "name": "Uso de Quirófano (hora)", "base_amount": 200.00},

        # EMERGENCIA
        {"category": "EMERGENCIA", "code": "EME-001", "name": "Atención de Emergencia", "base_amount": 100.00},
        {"category": "EMERGENCIA", "code": "EME-002", "name": "Triage", "base_amount": 20.00},
        {"category": "EMERGENCIA", "code": "EME-003", "name": "Reanimación Cardiopulmonar", "base_amount": 250.00},
        {"category": "EMERGENCIA", "code": "EME-004", "name": "Suministro de Oxígeno (hora)", "base_amount": 30.00},
        {"category": "EMERGENCIA", "code": "EME-005", "name": "Ambulancia (traslado)", "base_amount": 150.00},

        # FARMACIA (ejemplos)
        {"category": "FARMACIA", "code": "FAR-001", "name": "Suero Fisiológico 1L", "base_amount": 8.00},
        {"category": "FARMACIA", "code": "FAR-002", "name": "Analgésico IV (dosis)", "base_amount": 5.00},
        {"category": "FARMACIA", "code": "FAR-003", "name": "Antibiótico IV (dosis)", "base_amount": 15.00},
        {"category": "FARMACIA", "code": "FAR-004", "name": "Kit de Curación", "base_amount": 12.00},
        {"category": "FARMACIA", "code": "FAR-005", "name": "Guantes (par)", "base_amount": 1.50},
    ]

    for service_data in services:
        ServiceCharge.objects.create(**service_data)


def reverse_migration(apps, schema_editor):
    """Remove default services on reverse."""
    ServiceCharge = apps.get_model('ui', 'ServiceCharge')
    # Only delete services with our codes
    ServiceCharge.objects.filter(code__startswith='CON-').delete()
    ServiceCharge.objects.filter(code__startswith='LAB-').delete()
    ServiceCharge.objects.filter(code__startswith='IMG-').delete()
    ServiceCharge.objects.filter(code__startswith='PRO-').delete()
    ServiceCharge.objects.filter(code__startswith='HOS-').delete()
    ServiceCharge.objects.filter(code__startswith='EME-').delete()
    ServiceCharge.objects.filter(code__startswith='FAR-').delete()


class Migration(migrations.Migration):

    dependencies = [
        ('ui', '0006_price_levels_update'),
    ]

    operations = [
        migrations.RunPython(create_default_services, reverse_migration),
    ]
