from django.apps import AppConfig


class EmergenciesConfig(AppConfig):
    name = 'emergencies'

    def ready(self):
        # Conecta la señal que envia push de emergencia al personal asignado
        from emergencies import signals  # noqa: F401
