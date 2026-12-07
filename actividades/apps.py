from django.apps import AppConfig


class ActividadesConfig(AppConfig):
    name = 'actividades'

    def ready(self):
        from . import senales  # noqa: F401  (alimenta el historial de cambios)
