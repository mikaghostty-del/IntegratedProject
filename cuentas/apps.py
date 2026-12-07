from django.apps import AppConfig


class CuentasConfig(AppConfig):
    name = 'cuentas'

    def ready(self):
        from django.db.models.signals import post_migrate
        from .grupos import provisionar
        post_migrate.connect(provisionar, sender=self, dispatch_uid="cuentas.provisionar_perfiles")
