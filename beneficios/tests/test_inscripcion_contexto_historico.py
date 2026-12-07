"""Contexto histórico de la inscripción: catálogos y delegación ya retirados (T3c).

RN-08 ya dejó la ventana de inscripción y la vigencia de la festividad solo en el
alta. T3c aplica el mismo criterio a los demás datos de contexto: la delegación
activa, el rango de edad, el tramo RSH y la agrupación se exigen al **crear** la
inscripción, pero al editar o cambiar de estado solo se valida lo que la edición
realmente cambia. Así, retirar un catálogo o desactivar la delegación después del
evento no bloquea asignar, validar ni entregar.

La comprobación de cuenta de ``organizacion.actor_vigente`` sigue exigiendo una
delegación activa para el Delegado y el Funcionario: es una política de la cuenta,
anterior a esta tarea y fuera de sus superficies, y la última prueba de este
módulo la fija como límite conocido.
"""

from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from beneficios.asignaciones import asignar_funcionario
from beneficios.entregas import entregar, validar
from beneficios.models import Inscripcion, RangoEdad, TramoRSH
from organizacion.models import Delegacion

from .base import BaseBeneficios


def url_detalle(inscripcion):
    return reverse('beneficios:inscripcion_detalle', args=[inscripcion.pk])


def url_validar(inscripcion):
    return reverse('beneficios:inscripcion_validar', args=[inscripcion.pk])


def url_entregar(inscripcion):
    return reverse('beneficios:inscripcion_entregar', args=[inscripcion.pk])


def url_asignar(inscripcion):
    return reverse('beneficios:inscripcion_asignar', args=[inscripcion.pk])


def desactivar(modelo, pk):
    """Desactiva una fila existente sin tocar la instancia compartida de la prueba."""
    fila = modelo.objects.get(pk=pk)
    if hasattr(fila, 'desactivar'):
        fila.desactivar()
    else:
        fila.activo = False
        fila.save()


class AltaSigueExigiendoElContextoVigenteTests(BaseBeneficios):
    """PRESERVE: al crear, la delegación y los catálogos se siguen exigiendo."""

    def test_crear_con_delegacion_inactiva_sigue_rechazado(self):
        with self.assertRaisesMessage(ValidationError, 'delegación inactiva'):
            self.crear_inscripcion(
                delegacion=self.delegacion_inactiva,
                agrupacion=self.agrupacion_inactiva)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_crear_con_rango_de_edad_inactivo_sigue_rechazado(self):
        inactivo = RangoEdad.objects.create(nombre='Otro', valor=11, activo=False)
        with self.assertRaisesMessage(ValidationError, 'rango de edad no está activo'):
            self.crear_inscripcion(rango_edad=inactivo)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_crear_con_tramo_rsh_inactivo_sigue_rechazado(self):
        inactivo = TramoRSH.objects.create(nombre='80%', valor=80, activo=False)
        with self.assertRaisesMessage(ValidationError, 'tramo RSH no está activo'):
            self.crear_inscripcion(tramo_rsh=inactivo)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_crear_con_agrupacion_de_otra_delegacion_sigue_rechazado(self):
        with self.assertRaisesMessage(
                ValidationError, 'agrupación pertenece a otra delegación'):
            self.crear_inscripcion(agrupacion=self.agrupacion_b)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_el_alta_por_pantalla_sigue_rechazando_un_catalogo_retirado(self):
        retirado = RangoEdad.objects.create(nombre='Retirado', valor=12, activo=False)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            reverse('beneficios:inscripcion_crear'),
            self.datos_alta(rango_edad=retirado.pk))

        self.assertEqual(respuesta.status_code, 200)
        # El catálogo retirado ni siquiera se ofrece en el formulario de alta.
        self.assertIn('rango_edad', respuesta.context['form'].errors)
        self.assertEqual(Inscripcion.objects.count(), 0)


class CambiosQueSiSeValidanTests(BaseBeneficios):
    """Lo que la edición cambia sí se valida: la relajación no es un permiso general."""

    def test_cambiar_la_delegacion_a_una_inactiva_se_rechaza(self):
        inscripcion = self.crear_inscripcion()
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        guardada.delegacion = self.delegacion_inactiva
        guardada.agrupacion = self.agrupacion_inactiva

        with self.assertRaisesMessage(ValidationError, 'delegación inactiva'):
            guardada.save()

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).delegacion, self.delegacion)

    def test_cambiar_el_rango_de_edad_a_uno_inactivo_se_rechaza(self):
        inscripcion = self.crear_inscripcion()
        inactivo = RangoEdad.objects.create(nombre='Retirado', valor=12, activo=False)
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        guardada.rango_edad = inactivo

        with self.assertRaisesMessage(ValidationError, 'rango de edad no está activo'):
            guardada.save()

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).rango_edad, self.rango)

    def test_cambiar_el_tramo_rsh_a_uno_inactivo_se_rechaza(self):
        inscripcion = self.crear_inscripcion()
        inactivo = TramoRSH.objects.create(nombre='Retirado', valor=90, activo=False)
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        guardada.tramo_rsh = inactivo

        with self.assertRaisesMessage(ValidationError, 'tramo RSH no está activo'):
            guardada.save()

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).tramo_rsh, self.tramo)

    def test_cambiar_la_agrupacion_a_otra_delegacion_se_rechaza(self):
        inscripcion = self.crear_inscripcion()
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        guardada.agrupacion = self.agrupacion_b

        with self.assertRaisesMessage(
                ValidationError, 'agrupación pertenece a otra delegación'):
            guardada.save()

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).agrupacion, self.agrupacion)


class CatalogosRetiradosDespuesDelAltaTests(BaseBeneficios):
    def test_validar_y_entregar_con_el_tramo_rsh_retirado(self):
        inscripcion = self.crear_inscripcion()
        desactivar(TramoRSH, self.tramo.pk)
        self.client.force_login(self.delegado)

        self.assertEqual(self.client.post(url_validar(inscripcion)).status_code, 302)
        self.assertEqual(self.client.post(url_entregar(inscripcion)).status_code, 302)

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ENTREGADA)
        self.assertEqual(guardada.entregado_por, self.delegado)
        self.assertEqual(guardada.tramo_rsh, self.tramo)

    def test_validar_y_entregar_con_el_rango_de_edad_retirado(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        desactivar(RangoEdad, self.rango.pk)
        self.client.force_login(self.funcionario)

        self.assertEqual(self.client.post(url_validar(inscripcion)).status_code, 302)
        self.assertEqual(self.client.post(url_entregar(inscripcion)).status_code, 302)

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ENTREGADA)
        self.assertEqual(guardada.entregado_por, self.funcionario)

    def test_editar_el_telefono_no_revalida_los_catalogos(self):
        inscripcion = self.crear_inscripcion()
        desactivar(TramoRSH, self.tramo.pk)
        desactivar(RangoEdad, self.rango.pk)

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        guardada.telefono = '900000000'
        guardada.save()

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).telefono, '900000000')

    def test_asignar_funciona_con_los_catalogos_retirados(self):
        inscripcion = self.crear_inscripcion()
        desactivar(TramoRSH, self.tramo.pk)
        desactivar(RangoEdad, self.rango.pk)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario.pk})

        self.assertEqual(respuesta.status_code, 302)
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.funcionario_asignado, self.funcionario)
        self.assertEqual(guardada.asignado_por, self.delegado)

    def test_el_detalle_sigue_mostrando_la_inscripcion_con_un_catalogo_retirado(self):
        inscripcion = self.crear_inscripcion()
        desactivar(TramoRSH, self.tramo.pk)
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(inscripcion))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, inscripcion.codigo)


class DelegacionDesactivadaDespuesDelAltaTests(BaseBeneficios):
    """El modelo y los servicios históricos no revalidan la delegación activa.

    La pantalla sí rechaza a la cuenta, porque ``organizacion.actor_vigente``
    exige una delegación activa: es una política de cuenta anterior a T3c y
    fuera de sus superficies (ver la última prueba de la clase).
    """

    def test_asignar_validar_y_entregar_por_servicio_con_la_delegacion_inactiva(self):
        inscripcion = self.crear_inscripcion()
        desactivar(Delegacion, self.delegacion.pk)

        guardada = asignar_funcionario(
            inscripcion, funcionario=self.funcionario, actor=self.delegado)
        self.assertEqual(guardada.funcionario_asignado, self.funcionario)

        validar(inscripcion, actor=self.funcionario)
        entregar(inscripcion, actor=self.funcionario)

        final = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(final.estado, Inscripcion.Estado.ENTREGADA)
        self.assertEqual(final.entregado_por, self.funcionario)
        self.assertEqual(final.delegacion, self.delegacion)
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_editar_una_inscripcion_con_la_delegacion_inactiva(self):
        inscripcion = self.crear_inscripcion()
        desactivar(Delegacion, self.delegacion.pk)

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        guardada.telefono = '900000000'
        guardada.save()

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).telefono, '900000000')

    def test_el_guard_de_cuenta_sigue_rechazando_a_la_delegacion_desactivada(self):
        # Límite conocido: no es una regla de la inscripción sino de la cuenta.
        # Se fija aquí para que un cambio en `organizacion.actor_vigente` lo haga
        # visible en vez de pasar inadvertido.
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        desactivar(Delegacion, self.delegacion.pk)
        self.client.force_login(self.delegado)

        self.assertEqual(self.client.get(url_detalle(inscripcion)).status_code, 403)
        self.assertEqual(self.client.post(url_validar(inscripcion)).status_code, 403)
        self.assertEqual(self.client.post(url_entregar(inscripcion)).status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)
