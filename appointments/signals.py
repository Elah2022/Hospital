"""
Signals for appointment-related notifications.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver

from appointments.models import Appointment, AppointmentRequest, AppointmentRequestStatus, AppointmentStatus


@receiver(post_save, sender=AppointmentRequest)
def notify_patient_on_appointment_request_change(sender, instance, created, **kwargs):
    """
    Send notification to patient when appointment request status changes.
    """
    from patients.models import PatientNotification, PatientNotificationType

    if not instance.patient:
        return

    # Solo notificar cuando cambia el estado (no al crear)
    if created:
        return

    if instance.status == AppointmentRequestStatus.APPROVED:
        doctor_name = ''
        if instance.preferred_doctor and instance.preferred_doctor.user:
            doctor_name = f"Dr. {instance.preferred_doctor.user.first_name} {instance.preferred_doctor.user.last_name}"

        date_str = instance.preferred_date.strftime('%d/%m/%Y') if instance.preferred_date else ''
        time_str = instance.preferred_time.strftime('%H:%M') if instance.preferred_time else ''

        message = f"Tu solicitud de cita ha sido aprobada"
        if doctor_name:
            message += f" con {doctor_name}"
        if date_str:
            message += f" para el {date_str}"
        if time_str:
            message += f" a las {time_str}"
        message += "."

        PatientNotification.objects.create(
            patient=instance.patient,
            title="Cita Aprobada",
            message=message,
            notification_type=PatientNotificationType.APPOINTMENT_CONFIRMED,
            data={
                'appointment_request_id': instance.id,
                'doctor_name': doctor_name,
                'date': instance.preferred_date.isoformat() if instance.preferred_date else None,
                'time': instance.preferred_time.isoformat() if instance.preferred_time else None,
                'is_approved': True,
            }
        )
    elif instance.status == AppointmentRequestStatus.REJECTED:
        PatientNotification.objects.create(
            patient=instance.patient,
            title="Solicitud de Cita Rechazada",
            message=f"Tu solicitud de cita ha sido rechazada. Motivo: {instance.rejection_reason or 'No especificado'}",
            notification_type=PatientNotificationType.APPOINTMENT_CANCELLED,
            data={
                'appointment_request_id': instance.id,
                'reason': instance.rejection_reason or '',
                'is_rejected': True,
            }
        )


@receiver(post_save, sender=Appointment)
def notify_patient_on_appointment_change(sender, instance, created, **kwargs):
    """
    Send notification to patient when appointment is created or status changes.
    """
    from patients.models import PatientNotification, PatientNotificationType

    if not instance.patient:
        return

    if created:
        # New appointment created
        doctor_name = ''
        if instance.doctor and instance.doctor.user:
            doctor_name = f"{instance.doctor.user.first_name} {instance.doctor.user.last_name}"

        PatientNotification.objects.create(
            patient=instance.patient,
            title="Nueva Cita Programada",
            message=f"Tu cita con Dr. {doctor_name} ha sido programada para el {instance.start_at.strftime('%d/%m/%Y')} a las {instance.start_at.strftime('%H:%M')}.",
            notification_type=PatientNotificationType.APPOINTMENT_CONFIRMED,
            data={
                'appointment_id': instance.id,
                'doctor_name': doctor_name,
                'date': instance.start_at.isoformat() if instance.start_at else None,
            }
        )
    else:
        # Check if status changed to CANCELLED
        if instance.status == AppointmentStatus.CANCELLED:
            PatientNotification.objects.create(
                patient=instance.patient,
                title="Cita Cancelada",
                message=f"Tu cita del {instance.start_at.strftime('%d/%m/%Y')} ha sido cancelada. {instance.cancellation_reason or ''}",
                notification_type=PatientNotificationType.APPOINTMENT_CANCELLED,
                data={
                    'appointment_id': instance.id,
                    'reason': instance.cancellation_reason or '',
                }
            )
        elif instance.status == AppointmentStatus.CONFIRMED:
            # Only notify on confirmation if not already notified
            # Check if there's already a confirmation notification for this appointment
            existing = PatientNotification.objects.filter(
                patient=instance.patient,
                notification_type=PatientNotificationType.APPOINTMENT_CONFIRMED,
                data__appointment_id=instance.id
            ).exists()

            if not existing:
                doctor_name = ''
                if instance.doctor and instance.doctor.user:
                    doctor_name = f"{instance.doctor.user.first_name} {instance.doctor.user.last_name}"

                PatientNotification.objects.create(
                    patient=instance.patient,
                    title="Cita Confirmada",
                    message=f"Tu cita con Dr. {doctor_name} para el {instance.start_at.strftime('%d/%m/%Y')} a las {instance.start_at.strftime('%H:%M')} ha sido confirmada.",
                    notification_type=PatientNotificationType.APPOINTMENT_CONFIRMED,
                    data={
                        'appointment_id': instance.id,
                        'doctor_name': doctor_name,
                        'date': instance.start_at.isoformat() if instance.start_at else None,
                    }
                )
