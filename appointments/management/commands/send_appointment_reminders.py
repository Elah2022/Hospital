"""
Management command to send appointment reminders 1 day before.
Run this daily (e.g., via cron job or celery beat).
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from appointments.models import Appointment
from patients.models import PatientNotification, PatientNotificationType


class Command(BaseCommand):
    help = 'Send reminder notifications for appointments scheduled for tomorrow'

    def handle(self, *args, **options):
        now = timezone.now()
        tomorrow_start = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow_end = tomorrow_start + timedelta(days=1)

        # Find appointments scheduled for tomorrow that are confirmed or pending
        tomorrow_appointments = Appointment.objects.filter(
            start_at__gte=tomorrow_start,
            start_at__lt=tomorrow_end,
            status__in=['PENDING', 'CONFIRMED']
        ).select_related('patient', 'doctor', 'doctor__user')

        count = 0

        for appointment in tomorrow_appointments:
            if not appointment.patient:
                continue

            # Check if reminder was already sent (avoid duplicates)
            existing_reminder = PatientNotification.objects.filter(
                patient=appointment.patient,
                notification_type=PatientNotificationType.APPOINTMENT_REMINDER,
                data__appointment_id=appointment.id
            ).exists()

            if existing_reminder:
                continue

            # Get doctor name
            doctor_name = ''
            if appointment.doctor and appointment.doctor.user:
                doctor_name = f"{appointment.doctor.user.first_name} {appointment.doctor.user.last_name}"

            time_str = appointment.start_at.strftime('%H:%M') if appointment.start_at else ''

            # Create reminder notification
            PatientNotification.objects.create(
                patient=appointment.patient,
                title="Recordatorio de Cita",
                message=f"Recuerda que mañana tienes cita con Dr. {doctor_name} a las {time_str}. "
                        f"¡No olvides asistir!",
                notification_type=PatientNotificationType.APPOINTMENT_REMINDER,
                data={
                    'appointment_id': appointment.id,
                    'doctor_name': doctor_name,
                    'date': appointment.start_at.isoformat() if appointment.start_at else None,
                }
            )
            count += 1

        if count > 0:
            self.stdout.write(
                self.style.SUCCESS(f'Sent {count} appointment reminders')
            )
        else:
            self.stdout.write('No appointment reminders to send')
