from django.db.models.signals import post_delete
from django.dispatch import receiver

from staff.models import JobPosition, MedicalStaff


@receiver(post_delete, sender=MedicalStaff)
def reopen_job_position_on_delete(sender, instance, **kwargs):
    if instance.job_position_id:
        JobPosition.objects.filter(pk=instance.job_position_id).update(is_open=True)
