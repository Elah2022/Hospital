from django.apps import AppConfig


class StaffConfig(AppConfig):
    name = "staff"
    verbose_name = "Empleados"

    def ready(self):
        from staff import signals  # noqa: F401
