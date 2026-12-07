"""Unicidad del RUT compatible con MySQL (S1-S4, L2-L4).

La migración ``0010`` declaró una restricción condicional que MySQL no crea:
Django omite en silencio los índices parciales en esa base, así que el RUT
quedaba sin unicidad. Aquí se comprueba la corrección con un índice UNIQUE
ordinario sobre una columna que admite NULL: varias personas preservadas sin
RUT conviven, el RUT ausente se guarda como NULL y nunca como cadena vacía, y
un duplicado real de la base se rechaza incluso si no pasa por la validación
del modelo. También se comprueba que un choque real de la base no deje rota la
transacción de la vista.
"""

from contextlib import contextmanager
from unittest.mock import patch

from django.db import IntegrityError, connection, transaction
from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import (
    AsignacionDirectiva,
    CategoriaOrganizacion,
    Delegacion,
    OrganizacionComunitaria,
    Persona,
    RegistroAuditoria,
)

CLAVE = 'Clave!Prueba873'


@contextmanager
def validacion_sin_ver_el_duplicado():
    """Simula la carrera: la validación previa no ve la fila que la base ya guardó.

    Se conserva la normalización del RUT (``clean_fields``) y se anula solo la
    comprobación de unicidad del modelo, para que el rechazo llegue de la base.
    """
    with patch.object(Persona, 'clean', lambda *args, **kwargs: None), \
            patch.object(Persona, 'validate_unique', lambda *args, **kwargs: None), \
            patch.object(Persona, 'validate_constraints', lambda *args, **kwargs: None):
        yield


INSERTAR_PERSONA = (
    'INSERT INTO organizacion_persona (rut, nombre, telefono, email, preservada) '
    'VALUES (%s, %s, %s, %s, %s)')


class PersonasSinRutTests(TestCase):
    """Varias personas preservadas sin RUT se conservan separadas (S3, L2, L9)."""

    def test_varias_personas_sin_rut_se_guardan_como_nulo(self):
        for nombre in ('Ana Histórica', 'Luis Histórico', 'Rosa Histórica'):
            Persona(nombre=nombre, telefono='221234567', preservada=True).save()

        personas = list(Persona.objects.order_by('pk'))
        self.assertEqual([persona.rut for persona in personas], [None, None, None])
        self.assertEqual([persona.rut_formateado for persona in personas], ['', '', ''])
        self.assertEqual(Persona.objects.count(), 3, 'nunca se fusionan por nombre')

    def test_el_rut_vacio_se_guarda_como_nulo_y_no_como_cadena_vacia(self):
        preservada = Persona(nombre='Ana Histórica', rut='', telefono='221234567',
                             preservada=True)
        preservada.save()
        preservada.refresh_from_db()

        self.assertIsNone(preservada.rut)
        self.assertEqual(Persona.objects.filter(rut='').count(), 0)
        self.assertEqual(Persona.objects.filter(rut__isnull=True).count(), 1)
        self.assertIsNone(Persona.buscar_por_rut(''))
        self.assertIsNone(Persona.buscar_por_rut(None))
        self.assertEqual(preservada.rut_formateado, '')

    def test_el_rut_nulo_no_se_confunde_con_un_rut_registrado(self):
        preservada = Persona(nombre='Ana Histórica', telefono='221234567', preservada=True)
        preservada.save()
        registrada = Persona(nombre='Luis Soto', rut='11.111.111-1', telefono='221234567')
        registrada.save()

        self.assertEqual(Persona.buscar_por_rut('11.111.111-1'), registrada)
        preservada.rut = '12.345.678-5'
        preservada.save(update_fields=['rut'])
        self.assertEqual(Persona.buscar_por_rut('123456785'), preservada)


class UnicidadEnLaBaseTests(TestCase):
    """El índice UNIQUE real rechaza el duplicado sin pasar por el modelo (L3, L4)."""

    def setUp(self):
        self.persona = Persona(nombre='Ana Pérez', rut='12.345.678-5',
                               telefono='+56911111111')
        self.persona.save()

    def test_sql_directo_rechaza_el_rut_duplicado_sin_cambiar_los_datos(self):
        auditorias = RegistroAuditoria.objects.count()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(INSERTAR_PERSONA,
                                   ['12345678-5', 'Otra Ana', '', '', False])

        self.assertEqual(Persona.objects.count(), 1)
        self.assertEqual(RegistroAuditoria.objects.count(), auditorias)
        self.assertEqual(list(Persona.objects.values_list('nombre', flat=True)), ['Ana Pérez'])

    def test_insercion_masiva_sin_validacion_del_modelo_es_rechazada(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Persona.objects.bulk_create([
                    Persona(nombre='Otra Ana', rut='12345678-5', telefono='221234567')])

        self.assertEqual(Persona.objects.count(), 1)

    def test_el_indice_unico_admite_varios_rut_nulos(self):
        with connection.cursor() as cursor:
            for nombre in ('Luis Histórico', 'Rosa Histórica'):
                cursor.execute(INSERTAR_PERSONA, [None, nombre, '221234567', '', True])

        self.assertEqual(Persona.objects.filter(rut__isnull=True).count(), 2)
        self.assertEqual(Persona.objects.count(), 3)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ConflictoDeRutEnLaVistaTests(TestCase):
    """Un choque real de unicidad se informa sin romper la transacción (L4).

    La base marca la transacción como fallida cuando rechaza un duplicado, aunque
    el ``IntegrityError`` se capture. Si la captura queda en el mismo punto de
    guardado que la escritura, la ficha no puede volver a consultarse y la
    respuesta es un error 500 en vez del aviso en el formulario.
    """

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.propia = OrganizacionComunitaria.objects.create(
            nombre='Propia Norte', delegacion=self.norte, categoria=self.categoria)
        self.hermana = OrganizacionComunitaria.objects.create(
            nombre='Hermana Norte', delegacion=self.norte, categoria=self.categoria)
        self.admin = Usuario.objects.create_user(
            email='admin@ejemplo.cl', password=CLAVE, first_name='Admin',
            last_name='Prueba', rol=Rol.ADMINISTRADOR)
        self.existente = Persona(nombre='Ana Pérez', rut='12.345.678-5',
                                  telefono='+56911111111')
        self.existente.save()
        self.client.force_login(self.admin)

    def url_alta(self):
        return f'/organizacion/comunitarias/{self.propia.pk}/directiva/nueva/'

    def url_persona(self, persona):
        return (f'/organizacion/comunitarias/{self.propia.pk}/directiva/persona/'
                f'{persona.pk}/editar/')

    def datos_alta(self):
        return {'rut': '12.345.678-5', 'nombre': 'Ana Pérez', 'telefono': '+56911111111',
                'email': '', 'cargo': 'presidente', 'tipo': 'titular',
                'fecha_inicio': '2024-01-01', 'fecha_termino_prevista': '',
                'respaldo_fecha': '', 'respaldo_referencia': ''}

    def test_alta_con_choque_de_unicidad_muestra_el_aviso_y_conserva_los_datos(self):
        auditorias = RegistroAuditoria.objects.count()
        # Se simula la carrera entre la lectura del RUT y el alta: la validación
        # previa no ve la fila que la base sí rechaza.
        with patch('organizacion.formularios_comunitarias.persona_por_rut', return_value=None), \
                validacion_sin_ver_el_duplicado():
            respuesta = self.client.post(self.url_alta(), self.datos_alta())

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ya existe una persona con ese RUT.')
        self.assertEqual(Persona.objects.count(), 1)
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)
        self.assertEqual(RegistroAuditoria.objects.count(), auditorias)
        # La transacción sigue utilizable: la ficha vuelve a responder.
        self.assertEqual(self.client.get(
            f'/organizacion/comunitarias/{self.propia.pk}/').status_code, 200)

    def test_edicion_con_choque_de_unicidad_muestra_el_aviso_y_conserva_los_datos(self):
        otra = Persona(nombre='Luis Soto', rut='22.222.222-2', telefono='221234567')
        otra.save()
        AsignacionDirectiva(persona=self.existente, organizacion=self.propia,
                            cargo='presidente', tipo='titular').save()
        auditorias = RegistroAuditoria.objects.count()

        with validacion_sin_ver_el_duplicado():
            respuesta = self.client.post(self.url_persona(self.existente), {
                'rut': '22.222.222-2', 'nombre': 'Ana Pérez', 'telefono': '+56911111111',
                'email': ''})

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ya existe una persona con ese RUT.')
        self.existente.refresh_from_db()
        otra.refresh_from_db()
        self.assertEqual((self.existente.rut, otra.rut), ('12345678-5', '22222222-2'))
        self.assertEqual(Persona.objects.count(), 2)
        self.assertEqual(RegistroAuditoria.objects.count(), auditorias)
