"""Muestras ficticias optativas, sin cambios de esquema ni creación de cuentas."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, OperationalError, transaction

from organizacion.models import Cargo, Delegacion


NOMBRE_DELEGACION_DEMO = "Delegación de demostración"
NOMBRE_CARGO_DEMO = "Cargo de demostración"


class Command(BaseCommand):
    help = "Preparar dos catálogos ficticios para una demostración local, solo con DEBUG activo."

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirmar-demo", action="store_true",
            help="Confirmar que la base seleccionada es de desarrollo y admite datos ficticios.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("La preparación de demostración requiere DEBUG activo.")
        if not options["confirmar_demo"]:
            raise CommandError("Confirme la preparación ficticia mediante --confirmar-demo.")

        muestras = ((Delegacion, NOMBRE_DELEGACION_DEMO), (Cargo, NOMBRE_CARGO_DEMO))
        creados = 0
        try:
            with transaction.atomic():
                # Revisar ambas muestras antes de escribir; los nombres no son únicos.
                cantidades = [modelo.objects.filter(nombre=nombre).count() for modelo, nombre in muestras]
                for (_, nombre), cantidad in zip(muestras, cantidades):
                    if cantidad > 1:
                        raise CommandError(
                            f'Hay nombres duplicados para "{nombre}". Revise los catálogos de desarrollo '
                            "con su responsable antes de repetir; no se seleccionará una fila arbitraria."
                        )
                for (modelo, nombre), cantidad in zip(muestras, cantidades):
                    if cantidad == 0:
                        modelo.objects.create(nombre=nombre)
                        creados += 1
        except OperationalError:
            raise CommandError(
                "No se pudo acceder a los catálogos. Verifique la base de desarrollo aislada y sus "
                "migraciones; si faltan, aplíquelas antes de repetir. No se conservaron cambios."
            ) from None
        except (IntegrityError, ValidationError):
            raise CommandError(
                "No se pudieron validar o guardar los catálogos ficticios. Revise la base de desarrollo "
                "con su responsable antes de repetir. No se conservaron cambios."
            ) from None

        self.stdout.write(self.style.SUCCESS(
            f"Catálogos ficticios preparados. Creados: {creados}. Reutilizados: {len(muestras) - creados}. "
            "No se crearon cuentas. No ejecutar este comando concurrentemente."
        ))
