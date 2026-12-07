"""Detalle completo autorizado de una actividad (T2b).

La ficha de Mis actividades y la revisión de la Mesa muestran todos los
campos del registro —incluido el vínculo comunal con su conciliación entre
la instantánea guardada y el catálogo— sin ocultar nada del estado que
cada rol ya puede consultar. El modo lista, el alcance de delegación y los
roles globales no cambian.
"""
from html.parser import HTMLParser
from unittest.mock import patch

from organizacion.models import AsignacionDirectiva, OrganizacionComunitaria, Persona

from .base import HOY, imagen_png
from .test_vistas import BaseVistas, url


class BaseDetalleCompleto(BaseVistas):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.junta = OrganizacionComunitaria.objects.create(
            nombre="Junta de Vecinos Unión (ficticia)", delegacion=cls.delegacion)
        cls.persona = Persona.objects.create(
            rut="12.345.678-5", nombre="Contacto Vigente (ficticio)",
            telefono="+56912345678")
        AsignacionDirectiva.objects.create(
            persona=cls.persona, organizacion=cls.junta, fecha_inicio=HOY)

    def actividad_completa(self):
        """Una actividad con todos sus campos de vínculo y detalle poblados."""
        return self.crear_actividad(
            descripcion="Atención ampliada con vínculo comunal (dato ficticio de detalle)",
            accion="Derivación a DIDECO con acuerdos registrados",
            contacto="Vecino Demo", telefono="+56912345678",
            territorio="Sector La Cisterna (ficticio)",
            organizacion=self.junta, organizacion_nombre=self.junta.nombre,
            contacto_persona=self.persona)

    def setUp(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))


class FilasTubo(HTMLParser):
    """Lee las filas ``details.mis-fila`` del listado y separa el contenido.

    ``resumen`` guarda el texto del ``<summary>`` (los datos visibles de la
    fila de inicio) y ``texto`` todo el cuerpo de la fila, para poder
    afirmar qué se ve sin clic y qué solo aparece al expandir.
    """

    def __init__(self, contenido):
        super().__init__()
        self.filas = []
        self._dentro = False
        self._nivel = 0
        self._en_resumen = 0
        self.feed(contenido)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self._dentro:
            self._nivel += 1
            if tag == "summary":
                self._en_resumen += 1
        elif tag == "details" and "mis-fila" in (attrs.get("class") or "").split():
            self._dentro = True
            self._nivel = 0
            self.filas.append({"abierta": "open" in attrs, "resumen": [], "texto": []})

    def handle_data(self, data):
        if self._dentro:
            self.filas[-1]["texto"].append(data)
            if self._en_resumen:
                self.filas[-1]["resumen"].append(data)

    def handle_endtag(self, tag):
        if not self._dentro:
            return
        if tag == "summary" and self._en_resumen:
            self._en_resumen -= 1
            return
        if tag == "details" and self._nivel == 0:
            self._dentro = False
        else:
            self._nivel -= 1


class DetalleMisActividades(BaseDetalleCompleto):
    """El dueño Funcionario ve todos los campos desde su listado."""

    def setUp(self):
        super().setUp()
        self.entrar(self.funcionario)

    def test_el_detalle_del_listado_muestra_todos_los_campos(self):
        actividad = self.actividad_completa()
        respuesta = self.client.get(url("mis_actividades"))
        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        # La descripción completa no queda oculta tras el recorte del listado.
        self.assertIn(actividad.descripcion, contenido)
        self.assertIn("Derivación a DIDECO con acuerdos registrados", contenido)
        self.assertIn("Vecino Demo", contenido)
        self.assertIn("+56912345678", contenido)
        self.assertIn("Sector La Cisterna (ficticio)", contenido)
        self.assertIn("Junta de Vecinos Unión (ficticia)", contenido)
        self.assertIn("Contacto Vigente (ficticio)", contenido)


class FilasEstiloTubo(BaseDetalleCompleto):
    """S25/T13: Mis actividades usa filas compactas estilo Tubo.

    La fila visible muestra solo los datos clave (código, fecha, ítem y
    estado) más una descripción corta; el detalle completo y las acciones
    nacen colapsados y se abren al hacer clic sobre la fila.
    """

    def setUp(self):
        super().setUp()
        self.entrar(self.funcionario)

    def filas(self, respuesta):
        return FilasTubo(respuesta.content.decode()).filas

    def test_cada_fila_muestra_codigo_fecha_item_y_estado(self):
        actividad = self.actividad_completa()
        self.crear_evidencia(actividad)
        respuesta = self.client.get(url("mis_actividades"))
        self.assertEqual(respuesta.status_code, 200)
        filas = self.filas(respuesta)
        self.assertEqual(len(filas), 1, "Cada actividad es una fila propia.")
        resumen = " ".join(filas[0]["resumen"])
        self.assertIn(actividad.codigo, resumen)
        self.assertIn(actividad.fecha.strftime("%d-%m-%Y"), resumen)
        self.assertIn(actividad.item.nombre, resumen)
        self.assertIn("Pendiente", resumen)

    def test_el_detalle_y_las_acciones_nacen_colapsados(self):
        actividad = self.actividad_completa()
        self.crear_evidencia(actividad)
        respuesta = self.client.get(url("mis_actividades"))
        filas = self.filas(respuesta)
        self.assertEqual(len(filas), 1)
        self.assertFalse(filas[0]["abierta"], "La fila nace cerrada: el detalle se abre al clic.")
        cuerpo = " ".join(filas[0]["texto"])
        # El detalle completo y las acciones siguen disponibles tras el clic.
        self.assertIn(actividad.descripcion, cuerpo)
        self.assertIn("Ver foto", cuerpo)
        self.assertIn("Historial", cuerpo)

    def test_el_listado_deja_de_ser_una_tabla_ancha(self):
        self.crear_actividad()
        respuesta = self.client.get(url("mis_actividades"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn("<table", respuesta.content.decode())


class DetalleMesaRevision(BaseDetalleCompleto):
    """La revisión del Delegado muestra los mismos campos completos."""

    def setUp(self):
        super().setUp()
        self.entrar(self.delegado)

    def test_la_mesa_muestra_el_vinculo_y_todo_el_registro(self):
        actividad = self.actividad_completa()
        respuesta = self.client.get(f"{url('cola_validacion')}?actividad={actividad.pk}")
        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(actividad.descripcion, contenido)
        self.assertIn("Derivación a DIDECO con acuerdos registrados", contenido)
        self.assertIn("Sector La Cisterna (ficticio)", contenido)
        self.assertIn("Junta de Vecinos Unión (ficticia)", contenido)
        self.assertIn("Contacto Vigente (ficticio)", contenido)
        self.assertIn("+56912345678", contenido)

    def test_la_copia_congelada_se_concilia_con_el_catalogo(self):
        """ORGANIZACIÓN Y CONCILIACIÓN (T2b): la instantánea guardada se muestra
        junto al nombre actual del catálogo solo si difieren."""
        actividad = self.actividad_completa()
        self.junta.nombre = "Junta Renombrada (ficticia)"
        self.junta.save()
        respuesta = self.client.get(f"{url('cola_validacion')}?actividad={actividad.pk}")
        contenido = respuesta.content.decode()
        # Instantánea histórica visible y nombre vigente del catálogo también.
        self.assertIn("Junta de Vecinos Unión (ficticia)", contenido)
        self.assertIn("Junta Renombrada (ficticia)", contenido)
        # Sin vínculo no se inventa organización ni territorio.
        libre = self.crear_actividad(descripcion="Actividad sin vínculo ficticio")
        respuesta = self.client.get(f"{url('cola_validacion')}?actividad={libre.pk}")
        contenido = respuesta.content.decode()
        self.assertIn("Sin organización comunal", contenido)
        self.assertIn("Sin territorio", contenido)

    def test_otra_delegacion_no_existe_para_la_mesa(self):
        """El alcance por delegación no cambia con el detalle completo."""
        from cuentas.validadores import Rol
        from .base import crear_usuario
        otro = crear_usuario(
            "funcionario.c@example.com", Rol.FUNCIONARIO,
            self.otra_delegacion, self.cargo)
        actividad = self.crear_actividad(funcionario=otro, item=self.item_otra_delegacion)
        respuesta = self.client.get(f"{url('cola_validacion')}?actividad={actividad.pk}")
        self.assertEqual(respuesta.status_code, 404)
