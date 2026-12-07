"""Alta de la festividad que define el beneficio (S1 del alta de festividades).

Administrador, Coordinador y Delegado crean la festividad desde Beneficios; el
Funcionario no la ve ni por URL directa. El modelo valida sus reglas propias
(ventana coherente, evento no anterior a la apertura, cupo positivo y nombre
único por año) y la pantalla solo presenta el formulario.
"""

from datetime import date

from django.urls import reverse

from .base import BaseBeneficios
from ..models import Festividad

URL_ALTA = '/beneficios/festividades/nueva/'


def url_alta():
    return reverse('beneficios:festividad_crear')


class AltaFestividadTests(BaseBeneficios):
    def datos(self, **cambios):
        datos = dict(
            nombre='Día del Niño', anio=2026, fecha_evento=date(2026, 8, 16),
            apertura_inscripcion=date(2026, 7, 1),
            cierre_inscripcion=date(2026, 8, 10), cupo=50, activa='on')
        datos.update(cambios)
        return datos

    def test_los_tres_roles_alcanzan_el_formulario(self):
        for usuario in (self.delegado, self.coordinador, self.administrador):
            with self.subTest(usuario=usuario.rol):
                self.client.force_login(usuario)
                self.assertEqual(self.client.get(url_alta()).status_code, 200)

    def test_el_funcionario_no_alcanza_por_url_directa(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(url_alta()).status_code, 403)

    def test_el_post_valido_crea_la_festividad(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_alta(), self.datos())
        self.assertEqual(respuesta.status_code, 302)
        creada = Festividad.objects.get(nombre='Día del Niño', anio=2026)
        self.assertTrue(creada.activa)
        self.assertEqual(creada.cupo, 50)

    def test_la_ventana_incoherente_no_crea(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_alta(), self.datos(
            cierre_inscripcion=date(2026, 6, 30)))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'error')
        self.assertFalse(
            Festividad.objects.filter(nombre='Día del Niño').exists())

    def test_el_funcionario_no_crea_por_post_directo(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(url_alta(), self.datos()).status_code, 403)
        self.assertFalse(Festividad.objects.filter(nombre='Día del Niño').exists())

    def test_el_cupo_cero_no_crea(self):
        self.client.force_login(self.administrador)
        respuesta = self.client.post(url_alta(), self.datos(cupo=0))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Festividad.objects.filter(nombre='Día del Niño').exists())

    def test_el_coordinador_y_el_administrador_crear(self):
        for usuario in (self.coordinador, self.administrador):
            with self.subTest(usuario=usuario.rol):
                self.client.force_login(usuario)
                respuesta = self.client.post(url_alta(), self.datos())
                self.assertEqual(respuesta.status_code, 302)
                self.assertTrue(
                    Festividad.objects.filter(nombre='Día del Niño').exists())
                Festividad.objects.filter(nombre='Día del Niño').delete()

    def test_el_listado_muestra_el_enlace_para_los_roles_que_crean(self):
        for usuario, esperado in ((self.delegado, True), (self.funcionario, False),
                                  (self.coordinador, True), (self.administrador, True)):
            with self.subTest(usuario=usuario.rol):
                self.client.force_login(usuario)
                contenido = self.client.get(
                    reverse('beneficios:inscripcion_listado')).content.decode()
                self.assertEqual('/beneficios/festividades/nueva/' in contenido,
                                 esperado)

    def test_el_nombre_repetido_en_el_ano_no_crea(self):
        self.client.force_login(self.coordinador)
        respuesta = self.client.post(url_alta(), self.datos(nombre='Navidad'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'ya existe')
