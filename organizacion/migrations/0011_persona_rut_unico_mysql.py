"""Unicidad del RUT compatible con MySQL: columna opcional, formato canónico e índice UNIQUE.

La migración ``0010`` declaró ``UniqueConstraint(condition=~Q(rut=''))``, pero
MySQL no admite índices parciales y Django omite esa restricción en silencio, de
modo que el RUT quedó sin unicidad en esa base (L3). Aquí se reemplaza por una
columna que admite ``NULL`` con un índice ``UNIQUE`` ordinario: MySQL aplica esa
restricción y permite varias filas sin RUT porque los ``NULL`` no colisionan
(L2). La migración ``0010`` no se edita.

Todos los consumidores (``buscar_por_rut``, el formulario, la vista y la
búsqueda del catálogo) comparan la forma canónica ``12345678-5``. Por eso la
migración también normaliza los RUT válidos ya registrados: dejarlos con puntos
o sin guion permitiría que una consulta canónica no los encuentre y que el
alta pública creara una segunda identidad con el mismo RUT (S1, S4, L2).

Orden de las operaciones, pensado para que un fallo no destruya datos:

1. Comprobación previa, solo de lectura, antes de cualquier cambio de esquema:
   rechaza colisiones canónicas y RUT no vacíos que no sean válidos.
2. Retiro de la restricción condicional (en MySQL es una operación sin efecto).
3. La columna pasa a admitir ``NULL`` y deja de ser única en este paso.
4. Los RUT válidos se guardan en forma canónica y los vacíos en ``NULL``; nunca
   se inventa ni se reemplaza un RUT por otro.
5. Se agrega el índice ``UNIQUE`` ordinario.

MySQL no admite deshacer DDL dentro de una transacción: si la migración falla
después del paso 3 puede quedar a medias, sin borrar ni fusionar personas. Antes
de aplicarla en una base compartida haga un respaldo, cierre la escritura de la
tabla y, si el fallo ocurre a mitad de camino, inspeccione el estado real y
restaure el respaldo validado en vez de reaplicar a ciegas. La reversión es
explícita: convierte los ``NULL`` en cadena vacía y no borra ninguna fila.
"""

import re

from django.db import migrations, models

# Copia congelada de la validación del modelo: la migración no importa código de
# la aplicación que pueda cambiar después y dejar de reconocer sus propios datos.
_RUT_ACEPTADO = re.compile(r'(?:\d{1,3}(?:\.\d{3})+|\d+)-?[\dK]')


def _rut_canonico(valor):
    """Forma canónica del RUT con la validación congelada en esta migración.

    Devuelve ``None`` cuando el valor está vacío y ``False`` cuando no es un RUT
    válido. Acepta los mismos formatos que el modelo (con puntos, sin puntos o
    sin guion) y verifica el dígito verificador, de modo que la migración nunca
    admite en el índice un valor que luego el modelo rechace.
    """
    texto = (valor or '').strip().upper()
    if not texto:
        return None
    if not _RUT_ACEPTADO.fullmatch(texto):
        return False
    compacto = texto.replace('.', '').replace('-', '')
    cuerpo, digito = compacto[:-1], compacto[-1]
    if not cuerpo or int(cuerpo) == 0:
        return False
    suma = sum(int(numero) * (2 + posicion % 6)
               for posicion, numero in enumerate(reversed(cuerpo)))
    resto = 11 - suma % 11
    esperado = '0' if resto == 11 else 'K' if resto == 10 else str(resto)
    if digito != esperado:
        return False
    return f'{int(cuerpo)}-{digito}'


def comprobar_duplicados(apps, schema_editor):
    """Detiene la migración si hay RUT canónicamente repetidos o inválidos.

    Se ejecuta antes de cualquier cambio de esquema y no modifica datos. El aviso
    nombra solo identificadores internos: nunca RUT, nombres, teléfonos ni
    correos. Corregir o consolidar esos registros es una decisión humana; esta
    migración no elimina ni fusiona personas (L2).
    """
    Persona = apps.get_model('organizacion', 'Persona')
    claves = {}
    invalidos = []
    for pk, rut in Persona.objects.order_by('pk').values_list('pk', 'rut'):
        clave = _rut_canonico(rut)
        if clave is None:
            continue
        if clave is False:
            invalidos.append(pk)
            continue
        claves.setdefault(clave, []).append(pk)
    repetidos = sorted(pk for pks in claves.values() if len(pks) > 1 for pk in pks)
    if repetidos or invalidos:
        raise RuntimeError(
            'La migración 0011 no puede aplicar la unicidad del RUT: '
            f'{len(repetidos)} personas comparten un RUT canónico equivalente '
            f'(ids {repetidos}) y {len(invalidos)} tienen un RUT que no es válido '
            f'(ids {invalidos}). Corrija o consolide esos registros manualmente '
            'antes de reintentar; esta migración no elimina, no fusiona y no '
            'reescribe datos cuando rechaza.')


def canonizar_ruts(apps, schema_editor):
    """Guarda los RUT válidos en su forma canónica y los vacíos como ``NULL``.

    Cada fila conserva su identificador, su organización y su historial: solo se
    reescribe el formato del campo ``rut``. No crea personas, no fusiona nombres
    ni agrega auditoría. Un valor inválido detiene la operación, aunque la
    comprobación previa ya lo haya rechazado antes de cualquier DDL (L2).
    """
    Persona = apps.get_model('organizacion', 'Persona')
    vacios = []
    destinos = {}
    invalidos = []
    for pk, rut in Persona.objects.order_by('pk').values_list('pk', 'rut'):
        clave = _rut_canonico(rut)
        if clave is None:
            vacios.append(pk)
        elif clave is False:
            invalidos.append(pk)
        elif clave != rut:
            destinos.setdefault(clave, []).append(pk)
    if invalidos:
        raise RuntimeError(
            f'La migración 0011 encontró RUT no válidos (ids {invalidos}) y no '
            'modificó ningún dato. Corrija esos registros manualmente antes de '
            'reintentar.')
    if vacios:
        Persona.objects.filter(pk__in=vacios).update(rut=None)
    for destino, pks in destinos.items():
        Persona.objects.filter(pk__in=pks).update(rut=destino)


def restaurar_rut_vacio(apps, schema_editor):
    """Reversión segura: ``NULL`` vuelve a cadena vacía sin borrar personas ni vínculos.

    Solo debe revertirse en la misma ventana sin escrituras: la restricción
    condicional que se restaura ignora las cadenas vacías, así que no se pierde
    ningún RUT registrado ni se modifican los vínculos con las organizaciones.
    El formato original de un RUT antiguo no se restaura porque no se conserva;
    el valor canónico sigue siendo válido y no se borra ninguna fila.
    """
    Persona = apps.get_model('organizacion', 'Persona')
    Persona.objects.filter(rut__isnull=True).update(rut='')


class Migration(migrations.Migration):

    dependencies = [
        ('organizacion', '0010_persona_asignaciondirectiva_registroauditoria'),
    ]

    operations = [
        # 1. Comprobación previa, antes de cualquier DDL y sin escribir datos.
        migrations.RunPython(comprobar_duplicados, migrations.RunPython.noop),
        # 2. La restricción condicional no existe en MySQL y se retira del esquema.
        migrations.RemoveConstraint(model_name='persona', name='persona_rut_unico'),
        # 3. La columna admite NULL y deja de ser única en este paso.
        migrations.AlterField(
            model_name='persona',
            name='rut',
            field=models.CharField(blank=True, max_length=12, null=True, verbose_name='RUT'),
        ),
        # 4. RUT válidos en forma canónica y RUT vacíos en NULL, sin cambiar identidades.
        migrations.RunPython(canonizar_ruts, restaurar_rut_vacio),
        # 5. Índice UNIQUE ordinario: MySQL admite varios NULL bajo la misma clave.
        migrations.AlterField(
            model_name='persona',
            name='rut',
            field=models.CharField(blank=True, max_length=12, null=True, unique=True,
                                   verbose_name='RUT'),
        ),
    ]
