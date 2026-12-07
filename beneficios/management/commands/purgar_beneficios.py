"""Limpieza de los datos identificatorios de las inscripciones vencidas (RN-16).

A los doce meses del cierre de inscripción de la festividad —plazo configurable
en ``BENEFICIOS_RETENCION_MESES``— se eliminan el folio RSH, el teléfono y el
correo de **todos** los registros vencidos, sin excepción por reclamo, y cada
inscripción queda vinculada a una persona anonimizada preservada y sin RUT. La
persona original del maestro de personas no se modifica; ver
:mod:`beneficios.retencion`.

``--dry-run`` informa cuántos registros se limpiarían sin escribir nada. El
comando es idempotente: una segunda ejecución no vuelve a limpiar ni a contar lo
ya limpiado.
"""

from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError

from beneficios import retencion


class Command(BaseCommand):
    help = (
        'Limpia folio RSH, teléfono y correo de las inscripciones vencidas por '
        'retención y las vincula a una persona anonimizada preservada y sin RUT. '
        'El plazo se configura en BENEFICIOS_RETENCION_MESES (12 meses por defecto). '
        'Use --dry-run para informar cuántos registros se limpiarían sin modificar nada.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true', dest='dry_run',
            help='Informar cuántos registros se limpiarían, sin modificar ninguno.')

    def handle(self, *args, **options):
        ensayo = options['dry_run']
        try:
            total = retencion.purgar(ensayo=ensayo)
        except ImproperlyConfigured as error:
            # Un plazo inválido borraría datos de más; se detiene antes de escribir.
            raise CommandError(f'{error} No se limpió ningún registro.') from None
        if ensayo:
            self.stdout.write(
                f'Registros que se limpiarían: {total}. No se modificó ningún registro.')
        else:
            self.stdout.write(self.style.SUCCESS(
                f'Registros vencidos limpiados: {total}.'))
