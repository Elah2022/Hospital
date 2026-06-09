from django.db.models.signals import post_save
from django.dispatch import receiver

from rooms.models import RoomAllotment, RoomMovement, RoomMovementType, log_room_movement


@receiver(post_save, sender=RoomAllotment)
def log_admission_movement(sender, instance, created, **kwargs):
    """Registra automaticamente el ingreso a la habitacion cuando se crea una
    asignacion. Si viene de una cirugia, se registra como regreso a la habitacion."""
    if not created:
        return
    try:
        reason = (instance.reason or "").lower()
        if "post-cirugia" in reason or "post cirugia" in reason or "postcirugia" in reason:
            event = RoomMovementType.RETURN
            detail = "Regreso a hospitalizacion despues de cirugia"
        else:
            event = RoomMovementType.ADMISSION
            detail = instance.reason or ""
        log_room_movement(
            room=instance.room,
            patient=instance.patient,
            event_type=event,
            detail=detail,
            user=getattr(instance, "created_by", None),
            occurred_at=instance.allotment_date,
            allotment=instance,
            bed_number=getattr(instance, "bed_number", None),
        )
    except Exception:
        pass


@receiver(post_save, sender=RoomAllotment)
def notify_cleaning_on_discharge(sender, instance, **kwargs):
    """Al dar de alta (DISCHARGED), avisar a los conserjes que la habitacion
    necesita limpieza (crea tarea + push). Falla en silencio."""
    try:
        if instance.status != 'DISCHARGED':
            return
        room_number = instance.room.room_number if instance.room_id else ''
        if not room_number:
            return
        from patients.mobile_concierge_api import notify_concierges_cleaning
        patient_name = ''
        if instance.patient_id:
            patient_name = f"{instance.patient.first_name} {instance.patient.last_name}".strip()
        notify_concierges_cleaning(room_number, patient_name)
    except Exception:
        pass
