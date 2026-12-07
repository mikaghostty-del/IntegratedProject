from django.apps import AppConfig


class ApiMovilConfig(AppConfig):
    """API JSON para la app móvil del Funcionario (Android)."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'api_movil'
    verbose_name = 'API móvil'
