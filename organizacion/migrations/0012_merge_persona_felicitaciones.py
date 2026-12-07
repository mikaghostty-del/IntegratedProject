"""Une los dos historiales: personas/RUT (main) y felicitaciones asignadas (R7).

Ambas líneas de migración salieron de ``0009_personas_directiva`` sin un nodo
común posterior: ``0010_felicitacion_reclamo_funcionario_metas`` (S1, S4, S9) y
``0011_persona_rut_unico_mysql`` (a través de
``0010_persona_asignaciondirectiva_registroauditoria``). Con dos hojas, Django
rechaza migrar y ``makemigrations`` no puede continuar.

Este nodo no cambia el esquema ni los datos: solo declara que ambas ramas deben
estar aplicadas. Las migraciones anteriores no se editan ni se renombran, así
que una base que ya migró cualquiera de las dos hojas aplica la otra y este nodo
sin perder personas, asignaciones, RUT, registros R7, respaldos o metas.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('organizacion', '0010_felicitacion_reclamo_funcionario_metas'),
        ('organizacion', '0011_persona_rut_unico_mysql'),
    ]

    operations = []
