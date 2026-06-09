from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model

from staff.models import EmploymentStatus, MedicalStaff


class StaffRequiredBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        """Autenticar solo con username (no email)."""
        UserModel = get_user_model()
        if username is None:
            username = kwargs.get(UserModel.USERNAME_FIELD)
        if username is None or password is None:
            return None

        # Solo buscar por username
        try:
            user = UserModel.objects.get(username=username)
        except UserModel.DoesNotExist:
            # Run the default password hasher once to reduce timing attacks
            UserModel().set_password(password)
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def user_can_authenticate(self, user):
        if not super().user_can_authenticate(user):
            return False
        if user.is_superuser:
            return True
        try:
            staff = user.staff_profile
        except MedicalStaff.DoesNotExist:
            return False
        if not staff.is_active:
            return False
        if staff.employment_status != EmploymentStatus.ACTIVE:
            return False
        # Nota: NO se exige document_id para iniciar sesion (un campo de perfil
        # incompleto no debe bloquear el acceso ni hacer creer que la contrasena es invalida).
        return True
