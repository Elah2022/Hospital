import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'hospital_core.settings')
django.setup()

from staff.models import MedicalStaff

count = 0
for staff in MedicalStaff.objects.select_related('user').filter(user__isnull=False):
    if staff.user.is_active != staff.is_active:
        staff.user.is_active = staff.is_active
        staff.user.save(update_fields=['is_active'])
        count += 1
        print(f'Sincronizado: {staff.first_name} {staff.last_name} -> is_active={staff.is_active}')

print(f'\nTotal sincronizados: {count}')
