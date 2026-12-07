"""Datos ficticios y ayudas comunes para las pruebas de Beneficios."""

from datetime import date
from unittest.mock import patch

from django.test import TestCase, override_settings

from beneficios.models import Festividad, Inscripcion, RangoEdad, TramoRSH
from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion, OrganizacionComunitaria, Persona

CLAVE = 'Clave-segura-2026!'
HOY = date(2026, 11, 17)


def crear_usuario(correo, rol, delegacion=None, cargo=None):
    return Usuario.objects.create_user(
        correo, CLAVE, first_name='Prueba', last_name=rol, rol=rol,
        delegacion=delegacion, cargo=cargo,
    )


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BaseBeneficios(TestCase):
    """Dos delegaciones, sus cuentas y los catálogos activos del alta."""

    def setUp(self):
        # La ventana se evalúa con la fecha del servidor: se fija para no depender
        # del día en que corra la prueba.
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre='Delegación A (demo)')
        cls.otra_delegacion = Delegacion.objects.create(nombre='Delegación B (demo)')
        cls.delegacion_inactiva = Delegacion.objects.create(
            nombre='Delegación C (demo)', activa=False)
        cls.cargo = Cargo.objects.create(nombre='Cargo demo')
        cls.funcionario = crear_usuario(
            'funcionario@example.com', Rol.FUNCIONARIO, cls.delegacion, cls.cargo)
        cls.delegado = crear_usuario(
            'delegado.a@example.com', Rol.DELEGADO, cls.delegacion)
        cls.delegado_b = crear_usuario(
            'delegado.b@example.com', Rol.DELEGADO, cls.otra_delegacion)
        cls.coordinador = crear_usuario('coordinador@example.com', Rol.COORDINADOR)
        cls.administrador = crear_usuario('admin@example.com', Rol.ADMINISTRADOR)
        cls.rango = RangoEdad.objects.create(nombre='6-8', valor=6)
        cls.tramo = TramoRSH.objects.create(nombre='40%', valor=40)
        cls.agrupacion = OrganizacionComunitaria.objects.create(
            nombre='JJ.VV. Los Aromos', delegacion=cls.delegacion)
        cls.agrupacion_b = OrganizacionComunitaria.objects.create(
            nombre='JJ.VV. Las Dunas', delegacion=cls.otra_delegacion)
        cls.agrupacion_inactiva = OrganizacionComunitaria.objects.create(
            nombre='JJ.VV. Sector Norte', delegacion=cls.delegacion_inactiva)
        cls.festividad = Festividad.objects.create(
            nombre='Navidad', anio=2026, fecha_evento=date(2026, 12, 24),
            apertura_inscripcion=date(2026, 11, 1),
            cierre_inscripcion=date(2026, 12, 15))
        cls.otra_festividad = Festividad.objects.create(
            nombre='Aniversario', anio=2026, fecha_evento=date(2026, 12, 1),
            apertura_inscripcion=date(2026, 11, 1),
            cierre_inscripcion=date(2026, 12, 15))

    def crear_persona(self, rut='12345678-5', nombre='Menor Demo'):
        return Persona.objects.create(rut=rut, nombre=nombre)

    def datos_inscripcion(self, **cambios):
        datos = dict(
            festividad=self.festividad,
            delegacion=self.delegacion,
            rango_edad=self.rango,
            genero=Inscripcion.Genero.MASCULINO,
            folio_rsh='RSH-12345',
            tramo_rsh=self.tramo,
            agrupacion=self.agrupacion,
            telefono='912345678',
            correo='quien.registra@example.com',
            creado_por=self.delegado,
        )
        datos.update(cambios)
        if 'persona' not in datos:
            datos['persona'] = self.crear_persona()
        return datos

    def crear_inscripcion(self, **cambios):
        return Inscripcion.objects.create(**self.datos_inscripcion(**cambios))

    def datos_alta(self, **cambios):
        """POST válido para la pantalla de alta; cada prueba cambia lo que necesita."""
        datos = dict(
            festividad=self.festividad.pk,
            delegacion=self.delegacion.pk,
            rut='12345678-5',
            nombre='Menor Demo',
            rango_edad=self.rango.pk,
            genero='masculino',
            folio_rsh='RSH-12345',
            tramo_rsh=self.tramo.pk,
            agrupacion=self.agrupacion.pk,
            telefono='912345678',
            correo='quien.registra@example.com',
        )
        datos.update(cambios)
        return datos
