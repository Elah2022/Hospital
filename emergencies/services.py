from appointments.models import Appointment
from emergencies.models import EmergencyVisit, MedicalOrder, MedicalOrderMedication, MedicalOrderStatus
from records.models import MedicalRecord, PatientAllergy


def build_patient_clinical_history(patient):
    appointments = list(
        Appointment.objects.filter(patient=patient)
        .values("id", "start_at", "status", "reason")
        .order_by("-start_at")[:30]
    )
    records = list(
        MedicalRecord.objects.filter(patient=patient)
        .values("id", "created_at", "diagnosis", "treatment", "clinical_notes")
        .order_by("-created_at")[:50]
    )
    visits = list(
        EmergencyVisit.objects.filter(patient=patient)
        .values("id", "arrival_at", "status", "reason_for_visit", "department__name")
        .order_by("-arrival_at")[:30]
    )
    allergies = list(
        PatientAllergy.objects.filter(patient=patient, is_active=True)
        .values("allergen", "reaction", "severity", "created_at")
        .order_by("-created_at")
    )
    medications = list(
        MedicalOrderMedication.objects.filter(medical_order__patient=patient)
        .values(
            "medical_order__code",
            "medical_order__created_at",
            "medication_name",
            "dose",
            "frequency",
            "duration",
            "quantity",
        )
        .order_by("-medical_order__created_at")[:100]
    )

    chronological_events = []
    for visit in visits:
        chronological_events.append(
            {
                "event_type": "EMERGENCY_VISIT",
                "event_at": visit["arrival_at"],
                "data": visit,
            }
        )
    for record in records:
        chronological_events.append(
            {
                "event_type": "MEDICAL_RECORD",
                "event_at": record["created_at"],
                "data": record,
            }
        )
    for item in medications:
        chronological_events.append(
            {
                "event_type": "MEDICATION_ORDER",
                "event_at": item["medical_order__created_at"],
                "data": item,
            }
        )
    chronological_events.sort(key=lambda item: item["event_at"], reverse=True)

    return {
        "appointments": appointments,
        "records": records,
        "allergies": allergies,
        "medications": medications,
        "timeline": chronological_events,
    }


def sync_expired_order_status(order: MedicalOrder) -> MedicalOrder:
    if order.status == MedicalOrderStatus.PENDING and order.is_expired():
        order.status = MedicalOrderStatus.EXPIRED
        order.save(update_fields=["status", "updated_at"])
    return order
