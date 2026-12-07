"""Formulario de alta de Beneficios (S4): tarjeta de tres bloques y correo de la cuenta.

La pantalla de alta toma la referencia visual: una tarjeta con encabezado y su
enlace para ocultar el formulario, tres bloques numerados y una fila de acciones.
El correo ya no se escribe: se toma de la cuenta que registra, en el servidor, y
solo se muestra como dato de lectura. El alcance por rol (festividad, delegación
y asignación de cierre) y los errores de campo se conservan tal como estaban.
"""

import re
from pathlib import Path

from django.test import Client, SimpleTestCase
from django.urls import reverse

from beneficios.models import AsignacionCierre, Inscripcion
from indicadores.models import Item
from organizacion.models import Persona

from .base import BaseBeneficios

URL_ALTA = reverse('beneficios:inscripcion_crear')
URL_LISTADO = reverse('beneficios:inscripcion_listado')
RAIZ = Path(__file__).resolve().parents[2]
CSS_FORMULARIO = RAIZ / 'beneficios/static/beneficios/inscripcion-form.css'


def bloques(html):
    """Los tres bloques numerados de la tarjeta, en el orden en que se pintan."""
    return re.findall(
        r'<section class="beneficios-bloque"[^>]*>.*?</section>', html, re.S)


def campos_del_bloque(bloque):
    """Nombres de los controles que ese bloque ofrece, en orden de lectura."""
    return re.findall(r'\bname="([a-z_]+)"', bloque)


def numero_del_bloque(bloque):
    return re.search(
        r'class="beneficios-bloque-numero"[^>]*>(\d+)<', bloque).group(1)


class BaseFormulario(BaseBeneficios):
    """Además del escenario de beneficios: el ítem para la asignación de cierre."""

    def setUp(self):
        super().setUp()
        self.item = Item.objects.create(
            nombre='Cierre de inscripciones', cargo=self.cargo,
            delegacion=self.delegacion)

    def crear_asignacion(self, **cambios):
        datos = dict(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        datos.update(cambios)
        return AsignacionCierre.objects.create(**datos)

    def datos_alta_del_funcionario(self, asignacion, **cambios):
        datos = self.datos_alta(**cambios)
        datos.pop('festividad')
        datos.pop('delegacion')
        datos['cierre'] = asignacion.pk
        return datos


class EstructuraDelFormularioTests(BaseFormulario):
    """S4: tarjeta con encabezado, tres bloques numerados y fila de acciones."""

    def test_la_tarjeta_ofrece_encabezado_descripcion_y_ocultar_formulario(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_ALTA).content.decode()

        cabecera = re.search(
            r'<header class="beneficios-formulario-cabecera">.*?</header>',
            contenido, re.S).group(0)
        self.assertIn('Datos de la inscripción', cabecera)
        self.assertIn('Ocultar formulario', cabecera)
        self.assertIn(f'href="{URL_LISTADO}"', cabecera)
        self.assertIn('obligatorios', contenido)

    def test_los_tres_bloques_numerados_agrupan_los_campos_por_tema(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_ALTA).content.decode()
        pintados = bloques(contenido)

        self.assertEqual(len(pintados), 3)
        esperado = (
            ('1', ['festividad', 'agrupacion', 'telefono']),
            ('2', ['rut', 'nombre', 'genero', 'rango_edad']),
            ('3', ['folio_rsh', 'tramo_rsh']),
        )
        for bloque, (numero, campos) in zip(pintados, esperado):
            with self.subTest(bloque=numero):
                self.assertEqual(numero_del_bloque(bloque), numero)
                self.assertEqual(campos_del_bloque(bloque), campos)

    def test_el_primer_bloque_lleva_los_campos_condicionales_de_cada_rol(self):
        casos = (
            (self.funcionario, ['cierre', 'agrupacion', 'telefono']),
            (self.administrador,
             ['festividad', 'delegacion', 'agrupacion', 'telefono']),
        )
        self.crear_asignacion()
        for actor, esperados in casos:
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)

                contenido = self.client.get(URL_ALTA).content.decode()

                self.assertEqual(campos_del_bloque(bloques(contenido)[0]), esperados)

    def test_la_fila_de_acciones_ofrece_registrar_y_cancelar(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_ALTA).content.decode()

        acciones = re.search(
            r'<div class="beneficios-formulario-acciones">.*?</div>',
            contenido, re.S).group(0)
        self.assertRegex(
            acciones, r'<button[^>]*type="submit"[^>]*>Registrar inscripción</button>')
        self.assertIn(f'href="{URL_LISTADO}"', acciones)
        self.assertIn('Cancelar', acciones)

    def test_cada_campo_muestra_su_etiqueta_y_su_ayuda_asociadas(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_ALTA).content.decode()

        self.assertIn('<label for="id_telefono">', contenido)
        self.assertIn('id="id_telefono_helptext"', contenido)
        self.assertIn('aria-describedby="id_telefono_helptext"', contenido)
        self.assertIn('<label for="id_folio_rsh">', contenido)

    def test_la_pantalla_carga_su_hoja_de_estilos_propia(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_ALTA).content.decode()

        self.assertIn('beneficios/inscripcion-form.css', contenido)

    def test_el_correo_de_la_cuenta_se_muestra_como_dato_y_no_como_campo(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_ALTA).content.decode()

        datos = re.search(
            r'<p class="beneficios-formulario-correo">.*?</p>',
            contenido, re.S).group(0)
        self.assertIn(self.delegado.email, datos)
        self.assertNotIn('name="correo"', contenido)
        self.assertNotIn('type="email"', contenido)
        self.assertNotIn(f'value="{self.delegado.email}"', contenido)


class CorreoDeLaCuentaTests(BaseFormulario):
    """S4: el correo se toma de la cuenta que registra, solo en el servidor."""

    def test_el_alta_ignora_el_correo_enviado_y_guarda_el_de_la_cuenta(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            correo='forjado@example.com'))

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Inscripcion.objects.get().correo, self.delegado.email)

    def test_el_alta_se_registra_aunque_el_post_no_traiga_correo(self):
        datos = self.datos_alta()
        datos.pop('correo')
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_ALTA, datos)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Inscripcion.objects.get().correo, self.delegado.email)

    def test_los_roles_de_alta_directa_registran_su_propia_cuenta(self):
        casos = (
            (self.administrador, self.delegacion, self.agrupacion, '11111111-1'),
            (self.coordinador, self.otra_delegacion, self.agrupacion_b,
             '22222222-2'),
            (self.delegado, self.delegacion, self.agrupacion, '33333333-3'),
        )
        for actor, delegacion, agrupacion, rut in casos:
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)
                respuesta = self.client.post(URL_ALTA, self.datos_alta(
                    delegacion=delegacion.pk, agrupacion=agrupacion.pk, rut=rut,
                    correo='forjado@example.com'))

                self.assertEqual(respuesta.status_code, 302)
                inscripcion = Inscripcion.objects.get(persona__rut=rut)
                self.assertEqual(inscripcion.correo, actor.email)

        self.assertEqual(Inscripcion.objects.count(), 3)

    def test_el_funcionario_asignado_registra_su_propia_cuenta(self):
        asignacion = self.crear_asignacion()
        self.client.force_login(self.funcionario)

        respuesta = self.client.post(
            URL_ALTA, self.datos_alta_del_funcionario(
                asignacion, correo='forjado@example.com'))

        self.assertEqual(respuesta.status_code, 302)
        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.correo, self.funcionario.email)
        self.assertEqual(inscripcion.asignacion_cierre, asignacion)
        self.assertEqual(inscripcion.creado_por, self.funcionario)

    def test_el_formulario_no_expone_el_correo_como_campo_editable(self):
        for actor in (self.delegado, self.administrador):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)

                respuesta = self.client.get(URL_ALTA)

                self.assertNotIn('correo', respuesta.context['form'].fields)


class ProteccionDelAltaTests(BaseFormulario):
    """PRESERVE: el alta conserva CSRF, alcance por rol y errores de campo."""

    def test_el_formulario_incluye_el_token_csrf(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_ALTA).content.decode()

        self.assertIn('name="csrfmiddlewaretoken"', contenido)

    def test_el_alta_sin_token_csrf_no_escribe_nada(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.delegado)

        respuesta = cliente.post(URL_ALTA, self.datos_alta())

        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())

    def test_el_alta_con_el_token_de_la_pantalla_se_registra(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.delegado)
        cliente.get(URL_ALTA)
        datos = self.datos_alta()
        datos['csrfmiddlewaretoken'] = cliente.cookies['csrftoken'].value

        respuesta = cliente.post(URL_ALTA, datos)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Inscripcion.objects.get().correo, self.delegado.email)

    def test_el_delegado_sigue_sin_poder_inscribir_en_otra_delegacion(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            delegacion=self.otra_delegacion.pk, agrupacion=self.agrupacion_b.pk))

        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())

    def test_un_rut_invalido_muestra_el_error_dentro_del_bloque_del_menor(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_ALTA, self.datos_alta(rut='12345678-9'))

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        bloque = bloques(contenido)[1]
        self.assertIn('Ingrese un RUT válido', bloque)
        self.assertIn('aria-invalid="true"', bloque)
        self.assertIn('id="id_rut_error"', bloque)
        self.assertIn('role="alert"', bloque)
        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())

    def test_el_telefono_invalido_conserva_su_error_en_el_primer_bloque(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_ALTA, self.datos_alta(telefono='812345678'))

        self.assertEqual(respuesta.status_code, 200)
        bloque = bloques(respuesta.content.decode())[0]
        self.assertIn('nueve dígitos', bloque)
        self.assertFalse(Inscripcion.objects.exists())


class EstilosDelFormularioTests(SimpleTestCase):
    """S4: la tarjeta usa las grillas 3/4/2 del escritorio y los tokens del tema."""

    def test_las_grillas_de_escritorio_son_3_4_2_y_colapsan_a_una_o_dos(self):
        self.assertTrue(CSS_FORMULARIO.exists())
        css = CSS_FORMULARIO.read_text(encoding='utf-8')

        for clase, columnas in (('--3', 3), ('--4', 4), ('--2', 2)):
            with self.subTest(grilla=clase):
                self.assertRegex(
                    css,
                    rf'\.beneficios-bloque-grilla{clase}[^{{]*\{{\s*'
                    rf'grid-template-columns:\s*repeat\({columnas},')
        self.assertIn('@media (min-width: 900px)', css)
        self.assertIn('grid-template-columns: repeat(2,', css)
        self.assertIn('grid-template-columns: 1fr', css)

    def test_los_estilos_no_declaran_colores_sueltos_y_usan_los_tokens(self):
        self.assertTrue(CSS_FORMULARIO.exists())
        css = CSS_FORMULARIO.read_text(encoding='utf-8')

        for patron in (r'#[0-9a-fA-F]{3,8}\b', r'\brgba?\(', r'\bhsla?\('):
            with self.subTest(patron=patron):
                self.assertNotRegex(css, patron)
        self.assertIn('var(--line)', css)
        self.assertIn('var(--surface)', css)
