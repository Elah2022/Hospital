"""
Script para registrar dispositivos IoT en Django.
Ejecutar desde la carpeta del proyecto: python esp32_code/registrar_dispositivos.py
"""

import os
import sys
import django

# Configurar Django
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'hospital_core.settings')
django.setup()

from records.models import IoTDevice, IoTDeviceType

def registrar_dispositivos():
    print("\n" + "=" * 60)
    print("  REGISTRO DE DISPOSITIVOS IoT")
    print("=" * 60 + "\n")

    dispositivos = [
        {
            "device_id": "ESP32_MAX30102_001",
            "device_type": IoTDeviceType.MAX30102,
            "name": "Sensor de Pulso/SpO2 - Habitacion 101",
            "assigned_room": "101",
        },
        {
            "device_id": "ESP32_AD8232_001",
            "device_type": IoTDeviceType.AD8232,
            "name": "Monitor ECG - Habitacion 101",
            "assigned_room": "101",
        },
    ]

    for data in dispositivos:
        device, created = IoTDevice.objects.get_or_create(
            device_id=data["device_id"],
            defaults={
                "device_type": data["device_type"],
                "name": data["name"],
                "assigned_room": data["assigned_room"],
                "is_active": True,
            }
        )

        if created:
            print(f"  [+] CREADO: {data['device_id']}")
            print(f"      Tipo: {data['device_type']}")
            print(f"      Nombre: {data['name']}")
        else:
            print(f"  [=] YA EXISTE: {data['device_id']}")
        print()

    print("=" * 60)
    print("  DISPOSITIVOS REGISTRADOS EN EL SISTEMA:")
    print("=" * 60 + "\n")

    for device in IoTDevice.objects.all():
        status = "ONLINE" if device.status == "ONLINE" else "OFFLINE"
        patient = device.assigned_patient.first_name if device.assigned_patient else "Sin asignar"
        print(f"  ID: {device.device_id}")
        print(f"  Tipo: {device.device_type}")
        print(f"  Estado: {status}")
        print(f"  Paciente: {patient}")
        print(f"  Habitacion: {device.assigned_room or 'N/A'}")
        print("-" * 40)

    print("\n  Para asignar un paciente a un dispositivo:")
    print("  1. Ve a http://localhost:8000/admin/")
    print("  2. Busca 'IoT Devices'")
    print("  3. Edita el dispositivo y selecciona el paciente\n")

if __name__ == "__main__":
    registrar_dispositivos()
