"""
Management command to expire past appointments that weren't attended.
Run this periodically (e.g., via cron job or celery beat).
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.contrib.auth import get_user_model

from appointments.models import Appointment
from patients.models import PatientNotification, PatientNotificationType
from ui.models import Notification, NotificationType

User = get_user_model()


class Command(BaseCommand):
    help = 'Expire past appointments that are still pending or confirmed and notify all parties'

    def handle(self, *args, **options):
        from datetime import timedelta
        now = timezone.now()
        cutoff = now - timedelta(minutes=20)

        # Mark as NO_SHOW only appointments that started more than 20 minutes ago
        expired_appointments = Appointment.objects.filter(
            start_at__lt=cutoff,
            status__in=['PENDING', 'CONFIRMED', 'LATE']
        ).select_related('patient', 'doctor', 'doctor__user')

        count = expired_appointments.count()

        if count == 0:
            self.stdout.write('No appointments to expire')
            return

        # Process each appointment individually to send notifications
        for appointment in expired_appointments:
            # Update status to NO_SHOW
            appointment.status = 'NO_SHOW'
            appointment.save(update_fields=['status'])

            # Get doctor name
            doctor_name = ''
            if appointment.doctor and appointment.doctor.user:
                doctor_name = f"{appointment.doctor.user.first_name} {appointment.doctor.user.last_name}"

            # Get patient name
            patient_name = ''
            if appointment.patient:
                patient_name = f"{appointment.patient.first_name} {appointment.patient.last_name}"

            date_str = appointment.start_at.strftime('%d/%m/%Y') if appointment.start_at else ''
            time_str = appointment.start_at.strftime('%H:%M') if appointment.start_at else ''

            # 1. Notify patient via PatientNotification
            if appointment.patient:
                PatientNotification.objects.create(
                    patient=appointment.patient,
                    title="Cita No Asistida",
                    message=f"No asististe a tu cita con Dr. {doctor_name} del {date_str} a las {time_str}. "
                            f"Por favor, contacta al hospital si necesitas reprogramar.",
                    notification_type=PatientNotificationType.APPOINTMENT_NO_SHOW,
                    data={
                        'appointment_id': appointment.id,
                        'doctor_name': doctor_name,
                        'date': appointment.start_at.isoformat() if appointment.start_at else None,
                    }
                )

            # 2. Notify doctor via Notification
            if appointment.doctor and appointment.doctor.user:
                Notification.objects.create(
                    user=appointment.doctor.user,
                    title="Paciente No Asistió",
                    message=f"El paciente {patient_name} no asistió a la cita del {date_str} a las {time_str}.",
                    notification_type=NotificationType.APPOINTMENT,
                    icon="user-x",
                    link=f"/admin/appointments/appointment/{appointment.id}/change/"
                )

            # 3. Notify admin users
            admin_users = User.objects.filter(is_staff=True, is_active=True)
            for admin in admin_users:
                Notification.objects.create(
                    user=admin,
                    title="Cita No Asistida",
                    message=f"El paciente {patient_name} no asistió a su cita con Dr. {doctor_name} "
                            f"del {date_str} a las {time_str}.",
                    notification_type=NotificationType.APPOINTMENT,
                    icon="alert-circle",
                    link=f"/admin/appointments/appointment/{appointment.id}/change/"
                )

        self.stdout.write(
            self.style.SUCCESS(f'Marked {count} appointments as NO_SHOW and sent notifications')
        )
