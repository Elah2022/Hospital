"""Middleware for applying hospital settings to requests."""

from django.utils import translation, timezone
from django.contrib.auth import login
import pytz


class AutoLoginMiddleware:
    """TEMPORARY: Auto-login as admin for development."""

    # URLs que NO deben tener auto-login (portales que verifican roles específicos)
    EXCLUDED_PATHS = [
        '/enfermera/',   # Portal de enfermeras (requiere rol NURSE)
        '/doctor/',      # Portal de doctores (requiere rol DOCTOR)
        '/staff/login/', # Login de staff
    ]

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # No hacer auto-login en páginas de login de portales
        if any(request.path.startswith(path) for path in self.EXCLUDED_PATHS):
            return self.get_response(request)

        if not request.user.is_authenticated:
            try:
                from users.models import User
                admin_user = User.objects.filter(is_superuser=True).first()
                if admin_user:
                    login(request, admin_user, backend='users.auth_backends.StaffRequiredBackend')
            except Exception:
                pass
        return self.get_response(request)


class HospitalSettingsMiddleware:
    """Middleware to apply hospital settings like language and timezone."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Try to load hospital settings
        try:
            from ui.models import GeneralSettings
            settings = GeneralSettings.load()

            # Activate the configured language
            if settings.language:
                translation.activate(settings.language)
                request.LANGUAGE_CODE = settings.language

            # Activate the configured timezone
            if settings.time_zone:
                try:
                    tz = pytz.timezone(settings.time_zone)
                    timezone.activate(tz)
                except Exception:
                    pass

        except Exception:
            # If settings don't exist yet, use defaults
            pass

        response = self.get_response(request)

        # Deactivate timezone after request
        timezone.deactivate()

        return response
