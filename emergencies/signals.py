"""
Señales de emergencias (FASE 3 del ROADMAP movil).

Cuando se crea una EmergencyVisit, se avisa por push (con vibracion) al
personal asignado del paciente. Falla en silencio si algo no esta disponible,
para nunca bloquear la creacion de la emergencia.
"""
import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from emergencies.models import EmergencyVisit

logger = logging.getLogger(__name__)


@receiver(post_save, sender=EmergencyVisit)
def emergency_created_push(sender, instance, created, **kwargs):
    if not created:
        return
    try:
        from patients.mobile_push import notify_emergency
        notify_emergency(instance)
    except Exception as exc:  # nunca romper la creacion de la emergencia
        logger.warning("No se pudo enviar push de emergencia: %s", exc)
