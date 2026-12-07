import io
import shutil
import tempfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from actividades.models import Actividad, CupoDiario, Solicitud
from actividades.tests.base import BaseActividades, crear_asignacion, crear_usuario, imagen_png
from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.felicitaciones_reclamos import crear
from organizacion.models import (Cargo, Delegacion, FelicitacionReclamo,
                                 validar_archivo_respaldo)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class FelicitacionesReclamosTests(TestCase):
    lista = '/organizacion/felicitaciones-reclamos/'
    nueva = lista + 'nueva/'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.media, ignore_errors=True)
        cls.enterClassContext(override_settings(MEDIA_ROOT=cls.media))

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.cargo = Cargo.objects.create(nombre='Gestor')
        self.delegado = self.usuario('delegado', Rol.DELEGADO, self.norte)
        self.otro = self.usuario('otro', Rol.DELEGADO, self.sur)
        self.funcionario = self.usuario('funcionario', Rol.FUNCIONARIO, self.norte)
        self.admin = self.usuario('admin', Rol.ADMINISTRADOR)
        self.coordinador = self.usuario('coord', Rol.COORDINADOR)
        # El reclamo no lleva respaldo: es la alta válida sin archivo.
        self.datos = {'tipo': 'reclamo', 'fecha': '2026-10-01', 'asunto': ' Asunto ',
                      'descripcion': ' Descripción ', 'procedencia': ' Vecindario ',
                      'funcionario': str(self.funcionario.pk)}

    def usuario(self, nombre, rol, delegacion=None):
        return Usuario.objects.create_user(email=nombre+'@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=rol, delegacion=delegacion,
            cargo=self.cargo if rol == Rol.FUNCIONARIO else None)

    def foto(self):
        return (list(FelicitacionReclamo.objects.order_by('pk').values()),
                list(Actividad.objects.order_by('pk').values()),
                list(Solicitud.objects.order_by('pk').values()),
                list(CupoDiario.objects.order_by('pk').values()))

    def alta(self, actor=None, **cambios):
        self.client.force_login(actor or self.delegado)
        return self.client.post(self.nueva, {**self.datos, **cambios})

    def test_delegado_registra_ambos_tipos_y_consulta_detalle(self):
        for tipo in ('felicitacion', 'reclamo'):
            with self.subTest(tipo=tipo):
                datos = {**self.datos, 'tipo': tipo, 'asunto': 'Asunto '+tipo}
                if tipo == 'felicitacion':
                    datos['respaldo'] = SimpleUploadedFile('constancia.png', imagen_png_bytes(),
                                                           content_type='image/png')
                self.client.force_login(self.delegado)
                respuesta = self.client.post(self.nueva, datos)
                self.assertEqual(respuesta.status_code, 302)
                detalle = self.client.get(respuesta['Location'])
                self.assertContains(detalle, 'Asunto '+tipo)
                self.assertContains(detalle, 'Vecindario')
                registro = FelicitacionReclamo.objects.get(tipo=tipo)
                self.assertEqual((registro.delegacion_id, registro.creado_por_id), (self.norte.pk, self.delegado.pk))
                self.assertEqual(registro.funcionario_id, self.funcionario.pk)
                self.assertEqual((registro.fecha, registro.descripcion, registro.procedencia),
                                 (date(2026, 10, 1), 'Descripción', 'Vecindario'))
                self.assertIsNotNone(registro.creado_en)

    def test_matriz_alcance_y_metodos(self):
        propio = self.alta(asunto='Norte privado')['Location']
        funcionario_sur = self.usuario('funcionario.sur', Rol.FUNCIONARIO, self.sur)
        ajeno = self.alta(self.otro, asunto='Sur privado', funcionario=str(funcionario_sur.pk))['Location']
        antes = self.foto()
        for actor in (self.admin, self.coordinador, self.delegado, self.funcionario, self.otro):
            self.client.force_login(actor)
            respuesta = self.client.get(self.lista)
            self.assertEqual(respuesta.status_code, 200)
            global_o_norte = actor != self.otro
            global_o_sur = actor in (self.admin, self.coordinador, self.otro)
            self.assertEqual('Norte privado' in respuesta.content.decode(), global_o_norte)
            self.assertEqual('Sur privado' in respuesta.content.decode(), global_o_sur)
            self.assertEqual(self.client.get(propio).status_code, 200 if global_o_norte else 404)
            self.assertEqual(self.client.get(ajeno).status_code, 200 if global_o_sur else 404)
            self.assertEqual(self.client.post(self.lista).status_code, 405)
            self.assertEqual(self.client.post(propio).status_code, 405 if global_o_norte else 405)
            if actor in (self.admin, self.coordinador, self.funcionario):
                self.assertEqual(self.client.get(self.nueva).status_code, 403)
                self.assertEqual(self.client.post(self.nueva, self.datos).status_code, 403)
            self.assertEqual(self.foto(), antes)
        self.client.logout()
        for ruta in (self.lista, self.nueva, propio):
            self.assertEqual(self.client.get(ruta).status_code, 302)
            self.assertIn('/login/?next=', self.client.get(ruta)['Location'])
        self.assertEqual(self.foto(), antes)

    def test_campos_invalidos_forjados_y_archivos(self):
        self.client.force_login(self.delegado)
        antes = self.foto()
        casos = [({'tipo': 'inventado'}, 'Escoja una opción válida.'),
                 ({'fecha': ''}, 'Este campo es obligatorio.'),
                 ({'fecha': 'no-fecha'}, 'Introduzca una fecha válida.'),
                 ({'asunto': '   '}, 'Este campo es obligatorio.'),
                 ({'descripcion': '   '}, 'Este campo es obligatorio.'),
                 ({'procedencia': '   '}, 'Este campo es obligatorio.'),
                 ({'asunto': 'x'*151}, 'Asegúrese de que este valor tenga menos de 150 caracteres'),
                 ({'delegacion': str(self.sur.pk)}, 'Se enviaron campos no permitidos.'),
                 ({'creado_por': str(self.admin.pk)}, 'Se enviaron campos no permitidos.'),
                 ({'creado_en': '2020-01-01'}, 'Se enviaron campos no permitidos.'),
                 ({'archivo': SimpleUploadedFile('x.txt', b'privado')}, 'Se enviaron campos no permitidos.')]
        for cambio, error in casos:
            with self.subTest(cambio=cambio):
                respuesta = self.client.post(self.nueva, {**self.datos, **cambio})
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, error)
                self.assertEqual(self.foto(), antes)

    def test_csrf_y_escape(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.delegado)
        antes = self.foto()
        self.assertEqual(cliente.post(self.nueva, self.datos).status_code, 403)
        self.assertEqual(self.foto(), antes)
        pagina = cliente.get(self.nueva)
        token = pagina.cookies['csrftoken'].value
        respuesta = cliente.post(self.nueva, {**self.datos, 'asunto': '<script>alert(1)</script>',
                                               'csrfmiddlewaretoken': token})
        self.assertEqual(respuesta.status_code, 302)
        detalle = cliente.get(respuesta['Location'])
        self.assertContains(detalle, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(detalle, '<script>alert(1)</script>')

    def test_autoridad_persistida_y_permiso_canonico(self):
        self.client.force_login(self.delegado)
        antes = self.foto()
        grupo = Group.objects.get(name='Perfil: Delegado')
        permiso = grupo.permissions.get(codename='perfil_felicitaciones_creacion')
        grupo.permissions.remove(permiso)
        self.delegado.user_permissions.add(permiso)
        self.assertEqual(self.client.post(self.nueva, self.datos).status_code, 403)
        self.assertEqual(self.foto(), antes)
        grupo.permissions.add(permiso)
        self.norte.desactivar()
        self.assertEqual(self.client.get(self.lista).status_code, 403)
        self.assertEqual(self.client.post(self.nueva, self.datos).status_code, 403)
        self.norte.activar()
        Usuario.objects.filter(pk=self.delegado.pk).update(delegacion=self.sur)
        funcionario_sur = self.usuario('funcionario.sur', Rol.FUNCIONARIO, self.sur)
        # La asignación anterior (funcionario de Norte) ya no pertenece a la delegación vigente.
        self.assertEqual(self.client.post(self.nueva, self.datos).status_code, 200)
        self.assertEqual(FelicitacionReclamo.objects.count(), 0)
        self.assertEqual(self.client.post(self.nueva, {**self.datos, 'funcionario': str(funcionario_sur.pk)}).status_code, 302)
        registro = FelicitacionReclamo.objects.get()
        self.assertEqual((registro.delegacion_id, registro.funcionario_id), (self.sur.pk, funcionario_sur.pk))
        antes = self.foto()
        Usuario.objects.filter(pk=self.delegado.pk).update(rol=Rol.FUNCIONARIO, cargo=self.cargo)
        self.assertEqual(self.client.post(self.nueva, self.datos).status_code, 403)
        self.assertEqual(self.foto(), antes)

    def test_revalidacion_dentro_de_transaccion_y_modelo(self):
        self.client.force_login(self.delegado)
        antes = self.foto()
        from organizacion.felicitaciones_reclamos import actor_vigente
        def cambiar(actor, **kwargs):
            if kwargs.get('bloqueo'):
                Usuario.objects.filter(pk=actor.pk).update(rol=Rol.FUNCIONARIO, cargo=self.cargo)
            return actor_vigente(actor, **kwargs)
        with patch('organizacion.felicitaciones_reclamos.actor_vigente', side_effect=cambiar):
            self.assertEqual(self.client.post(self.nueva, self.datos).status_code, 403)
        self.assertEqual(self.foto(), antes)
        with self.assertRaises(ValidationError):
            FelicitacionReclamo.objects.create(tipo='malo', fecha=date.today(), asunto=' ', descripcion='x',
                procedencia='x', delegacion=self.norte, creado_por=self.delegado)
        with self.assertRaises(ValidationError):
            crear(self.delegado, {**self.datos, 'delegacion': self.sur})

    def test_busqueda_paginacion_y_ausencia_de_edicion(self):
        self.client.force_login(self.delegado)
        for numero in range(26):
            FelicitacionReclamo.objects.create(tipo='reclamo', fecha=date(2026, 10, 1),
                asunto=f'Caso {numero:02}', descripcion='Detalle', procedencia='Vecindario',
                delegacion=self.norte, creado_por=self.delegado)
        antes = self.foto()
        self.assertEqual(len(self.client.get(self.lista).context['pagina']), 25)
        self.assertEqual(len(self.client.get(self.lista, {'page': 2}).context['pagina']), 1)
        respuesta = self.client.get(self.lista, {'q': 'Caso 03'})
        self.assertEqual(len(respuesta.context['pagina']), 1)
        self.assertContains(respuesta, 'Caso 03')
        pk = FelicitacionReclamo.objects.first().pk
        for accion in ('editar', 'eliminar'):
            self.assertEqual(self.client.post(self.lista + f'{pk}/{accion}/').status_code, 404)
        self.assertEqual(self.foto(), antes)

    def test_inactivo_y_actor_obsoleto_no_pueden_registrar(self):
        self.client.force_login(self.delegado)
        antes = self.foto()
        Usuario._base_manager.filter(pk=self.delegado.pk).update(is_active=False)
        self.assertEqual(self.client.post(self.nueva, self.datos).status_code, 302)
        with self.assertRaises(PermissionDenied):
            crear(self.delegado, self.datos)
        self.assertEqual(self.foto(), antes)

    def test_delegacion_y_permiso_se_releen_despues_de_serializar(self):
        from contextlib import contextmanager
        from cuentas.servicios import _identidad_serializada

        self.client.force_login(self.delegado)

        @contextmanager
        def trasladar(actor):
            with _identidad_serializada(actor) as vigente:
                Usuario.objects.filter(pk=vigente.pk).update(delegacion=self.sur)
                yield vigente

        with patch('organizacion.felicitaciones_reclamos._identidad_serializada', trasladar):
            respuesta = self.client.post(self.nueva, self.datos)
        # La delegación releída ya no coincide con el funcionario asignado: se rechaza sin escribir.
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'El funcionario debe estar activo y pertenecer a su delegación.')
        self.assertEqual(FelicitacionReclamo.objects.count(), 0)
        # Con un funcionario de la delegación vigente, el alta se guarda en la delegación releída.
        Usuario.objects.filter(pk=self.delegado.pk).update(delegacion=self.sur)
        funcionario_sur = self.usuario('funcionario.sur', Rol.FUNCIONARIO, self.sur)
        respuesta = self.client.post(self.nueva, {**self.datos, 'funcionario': str(funcionario_sur.pk)})
        self.assertEqual(respuesta.status_code, 302)
        registro = FelicitacionReclamo.objects.get()
        self.assertEqual((registro.delegacion_id, registro.creado_por_id, registro.funcionario_id),
                         (self.sur.pk, self.delegado.pk, funcionario_sur.pk))
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(respuesta['Location']).status_code, 404)
        self.client.force_login(self.delegado)
        grupo = Group.objects.get(name='Perfil: Delegado')
        permiso = grupo.permissions.get(codename='perfil_felicitaciones_creacion')

        @contextmanager
        def revocar(actor):
            with _identidad_serializada(actor) as vigente:
                grupo.permissions.remove(permiso)
                yield vigente

        antes = self.foto()
        with patch('organizacion.felicitaciones_reclamos._identidad_serializada', revocar):
            self.assertEqual(self.client.post(self.nueva,
                                              {**self.datos, 'funcionario': str(funcionario_sur.pk)}).status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.assertTrue(grupo.permissions.filter(pk=permiso.pk).exists())

    def test_fallo_posterior_al_insert_revierte_registro_y_cupos(self):
        self.client.force_login(self.delegado)
        guardar = FelicitacionReclamo.save

        def fallar(registro, *args, **kwargs):
            guardar(registro, *args, **kwargs)
            raise RuntimeError('Fallo posterior al registro')

        antes = self.foto()
        with patch.object(FelicitacionReclamo, 'save', fallar):
            with self.assertRaisesRegex(RuntimeError, 'Fallo posterior al registro'):
                self.client.post(self.nueva, self.datos)
        self.assertEqual(self.foto(), antes)

    def test_lectura_revocada_y_superusuario_no_crea(self):
        grupo = Group.objects.get(name='Perfil: Funcionario')
        permiso = grupo.permissions.get(codename='perfil_felicitaciones_lectura')
        grupo.permissions.remove(permiso)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(self.lista).status_code, 403)
        self.admin.is_superuser = True
        self.admin.save(update_fields=['is_superuser'])
        self.admin.groups.add(Group.objects.get(name='Perfil: Delegado'))
        antes = self.foto()
        self.assertEqual(self.alta(self.admin).status_code, 403)
        self.assertEqual(self.foto(), antes)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class SinPuntajeTests(BaseActividades):
    """S6, S8 y S9: cargo compartido intacto y ajuste individual solo del destinatario."""

    def test_registros_nuevos_cambian_solo_el_resultado_individual(self):
        from indicadores.models import MetaItem
        MetaItem.objects.create(item=self.item, periodo=self.periodo, objetivo=4, peso=100)
        crear_asignacion(self.funcionario, self.item, objetivo=4)
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        actividad = evidencia.actividad
        actividad.revisar_puntaje(self.delegado, revision=actividad.revision_puntaje,
                                  tipo='ejecucion', beneficiario='otro', puntuar=True)
        par = crear_usuario('par.sinpuntaje@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        par.first_name = 'Par'
        par.save(update_fields=['first_name'])
        # La base también es propia: el par necesita su asignación y su propia actividad
        # aprobada para mostrar 25 %, no la plantilla compartida del cargo.
        crear_asignacion(par, self.item, objetivo=4)
        evidencia_par = self.crear_evidencia(self.crear_actividad(funcionario=par))
        evidencia_par.aprobar(self.delegado)
        actividad_par = evidencia_par.actividad
        actividad_par.revisar_puntaje(self.delegado, revision=actividad_par.revision_puntaje,
                                      tipo='ejecucion', beneficiario='otro', puntuar=True)

        def paneles():
            resultados = []
            for actor, ruta in ((self.funcionario, 'agenda:perfil'), (self.delegado, 'agenda:dashboard')):
                self.client.force_login(actor)
                respuesta = self.client.get(reverse(ruta))
                self.assertEqual(respuesta.status_code, 200)
                resultados.append((respuesta.context['total'], respuesta.context['conteos']))
            return resultados
        antes = paneles()
        self.assertEqual(antes[0][0], 25)
        conteos = (Actividad.objects.count(), Solicitud.objects.count(), list(CupoDiario.objects.values()))
        self.client.force_login(self.delegado)
        for tipo in ('felicitacion', 'reclamo'):
            datos = {'tipo': tipo, 'fecha': '2026-10-01', 'asunto': 'Asunto',
                     'descripcion': 'Detalle', 'procedencia': 'Vecino',
                     'funcionario': str(self.funcionario.pk)}
            if tipo == 'felicitacion':
                datos['respaldo'] = imagen_png('respaldo.png')
            respuesta = self.client.post('/organizacion/felicitaciones-reclamos/nueva/', datos)
            self.assertEqual(respuesta.status_code, 302)
        # Sin escrituras en actividades, solicitudes ni cupos.
        self.assertEqual(conteos, (Actividad.objects.count(), Solicitud.objects.count(), list(CupoDiario.objects.values())))
        # La base compartida del cargo no cambia: 25 % para todo el cargo.
        self.assertEqual(paneles(), antes)
        # El resultado individual sí cambia, solo para el funcionario con registros.
        self.client.force_login(self.funcionario)
        self.assertContains(self.client.get(reverse('agenda:perfil')),
                            '<dt>Resultado individual (límite 0–120)</dt><dd><b>5%</b></dd>',
                            html=True)
        self.client.force_login(par)
        self.assertContains(self.client.get(reverse('agenda:perfil')),
                            '<dt>Resultado individual (límite 0–120)</dt><dd><b>25%</b></dd>',
                            html=True)
        # Un registro histórico sin funcionario no tiene destinatario ni puntaje.
        FelicitacionReclamo.objects.create(tipo='felicitacion', fecha=date(2025, 5, 5),
            asunto='Histórico', descripcion='Detalle', procedencia='Vecino',
            delegacion=self.delegacion, creado_por=self.delegado)
        for actor, puntaje, felicitaciones in ((self.funcionario, '5%', 1), (par, '25%', 0)):
            with self.subTest(actor=actor.email):
                self.client.force_login(actor)
                respuesta = self.client.get(reverse('agenda:perfil'))
                self.assertContains(respuesta,
                    f'<dt>Resultado individual (límite 0–120)</dt><dd><b>{puntaje}</b></dd>',
                    html=True)
                self.assertContains(
                    respuesta,
                    f'<dt>Felicitaciones del período</dt><dd>{felicitaciones} × 10 puntos</dd>',
                    html=True)


PDF_BYTES = b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n'


def imagen_png_bytes():
    buffer = io.BytesIO()
    Image.new('RGB', (4, 4), 'red').save(buffer, 'PNG')
    return buffer.getvalue()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AsignacionRespaldoTests(TestCase):
    """S1, S2, S4, S9 y S10: funcionario asignado y respaldo formal privado."""

    lista = '/organizacion/felicitaciones-reclamos/'
    nueva = lista + 'nueva/'
    mensaje_funcionario = 'El funcionario debe estar activo y pertenecer a su delegación.'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.media, ignore_errors=True)
        cls.enterClassContext(override_settings(MEDIA_ROOT=cls.media))

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.cargo = Cargo.objects.create(nombre='Gestor')
        self.delegado = self.usuario('delegado', Rol.DELEGADO, self.norte)
        self.otro = self.usuario('otro', Rol.DELEGADO, self.sur)
        self.funcionario = self.usuario('funcionario', Rol.FUNCIONARIO, self.norte)
        self.ajeno = self.usuario('ajeno', Rol.FUNCIONARIO, self.sur)
        self.admin = self.usuario('admin', Rol.ADMINISTRADOR)
        self.coordinador = self.usuario('coord', Rol.COORDINADOR)
        self.datos = {'tipo': 'felicitacion', 'fecha': '2026-10-01', 'asunto': 'Asunto',
                      'descripcion': 'Descripción', 'procedencia': 'Vecindario',
                      'funcionario': str(self.funcionario.pk)}

    def usuario(self, nombre, rol, delegacion=None):
        return Usuario.objects.create_user(email=nombre+'@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name=nombre.capitalize(), rol=rol, delegacion=delegacion,
            cargo=self.cargo if rol == Rol.FUNCIONARIO else None)

    def respaldo(self, nombre='constancia.png', contenido=None, tipo='image/png'):
        return SimpleUploadedFile(nombre, contenido if contenido is not None else imagen_png_bytes(),
                                  content_type=tipo)

    def alta(self, actor=None, archivo=None, **cambios):
        self.client.force_login(actor or self.delegado)
        datos = {**self.datos, **cambios}
        if archivo is not None:
            datos['respaldo'] = archivo
        return self.client.post(self.nueva, datos)

    def archivos(self):
        return sorted(str(ruta.relative_to(settings.MEDIA_ROOT))
                      for ruta in Path(settings.MEDIA_ROOT).rglob('*') if ruta.is_file())

    def foto(self):
        return (list(FelicitacionReclamo.objects.order_by('pk').values()),
                self.archivos())

    def ruta_respaldo(self, registro):
        return reverse('organizacion:felicitacion_reclamo_respaldo', args=[registro.pk])

    def test_felicitacion_asigna_funcionario_y_guarda_respaldo_privado(self):
        for nombre, contenido, tipo in (('constancia.png', imagen_png_bytes(), 'image/png'),
                                        ('Respaldo Final.PDF', PDF_BYTES, 'application/pdf')):
            with self.subTest(nombre=nombre):
                respuesta = self.alta(asunto='Asunto '+nombre, archivo=self.respaldo(nombre, contenido, tipo))
                self.assertEqual(respuesta.status_code, 302)
                registro = FelicitacionReclamo.objects.latest('pk')
                self.assertEqual(registro.funcionario_id, self.funcionario.pk)
                self.assertEqual(registro.respaldo.name, f'felicitaciones/{registro.pk}{Path(nombre).suffix.lower()}')
                self.assertEqual(Path(settings.MEDIA_ROOT, registro.respaldo.name).read_bytes(), contenido)
                for dato in ('ana', 'prueba', 'funcionario', 'constancia'):
                    self.assertNotIn(dato, registro.respaldo.name)
                detalle = self.client.get(respuesta['Location'])
                self.assertEqual(detalle.status_code, 200)
                self.assertContains(detalle, self.funcionario.get_full_name())
                self.assertContains(detalle, self.ruta_respaldo(registro))
                self.assertNotContains(detalle, registro.respaldo.name)
                archivo = self.client.get(self.ruta_respaldo(registro))
                self.assertEqual(archivo.status_code, 200)
                self.assertEqual(b''.join(archivo.streaming_content), contenido)
                self.assertEqual(archivo['Content-Type'], tipo)

    def test_asignacion_exige_funcionario_activo_de_la_delegacion(self):
        Usuario._base_manager.filter(pk=self.funcionario.pk).update(is_active=False)
        antes = self.foto()
        for funcionario in (str(self.ajeno.pk), str(self.delegado.pk), str(self.admin.pk), str(self.funcionario.pk)):
            with self.subTest(funcionario=funcionario):
                respuesta = self.alta(funcionario=funcionario, archivo=self.respaldo())
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, self.mensaje_funcionario)
                self.assertEqual(self.foto(), antes)
        respuesta = self.alta(funcionario='', archivo=self.respaldo())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Este campo es obligatorio.')
        self.assertEqual(self.foto(), antes)

    def test_respaldo_ausente_o_invalido_no_registra(self):
        antes = self.foto()
        casos = [
            (None, 'Adjunte el respaldo formal en PDF, JPG o PNG.'),
            (self.respaldo('respaldo.txt', b'texto', 'text/plain'), 'Formato no permitido. Use PDF, JPG o PNG.'),
            (self.respaldo('falso.pdf', imagen_png_bytes(), 'application/pdf'),
             'El archivo no corresponde al formato declarado.'),
            (self.respaldo('vacio.png', b'', 'image/png'), 'El fichero enviado está vacío.'),
            (self.respaldo('grande.png', b'\x89PNG\r\n\x1a\n' + b'0' * (5 * 1024 * 1024), 'image/png'),
             'El archivo supera los 5 MB.'),
            (self.respaldo('rota.png', b'\x89PNG\r\n\x1a\n' + b'0' * 40, 'image/png'), 'La imagen no es válida.'),
        ]
        for archivo, error in casos:
            with self.subTest(archivo=getattr(archivo, 'name', None)):
                respuesta = self.alta(archivo=archivo)
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, error)
                self.assertEqual(self.foto(), antes)
        with self.assertRaisesMessage(ValidationError, 'El archivo está vacío.'):
            validar_archivo_respaldo(SimpleUploadedFile('vacio.png', b'', content_type='image/png'))

    def test_reclamo_es_mala_atencion_y_no_admite_respaldo(self):
        antes = self.foto()
        respuesta = self.alta(tipo='reclamo', archivo=self.respaldo())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'El respaldo formal solo aplica a felicitaciones.')
        self.assertEqual(self.foto(), antes)
        respuesta = self.alta(tipo='reclamo', asunto='Mala atención en mesa')
        self.assertEqual(respuesta.status_code, 302)
        registro = FelicitacionReclamo.objects.get()
        self.assertEqual((registro.tipo, registro.funcionario_id, registro.respaldo.name),
                         ('reclamo', self.funcionario.pk, ''))
        self.assertContains(self.client.get(respuesta['Location']), 'Mala atención del funcionario')

    def cuerpo_multipart(self, campos):
        """Cuerpo multipart de un navegador: el input de archivo vacío viaja como respaldo=''."""
        partes = [f'--limite\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'
                  for nombre, valor in campos.items()]
        partes.append('--limite\r\nContent-Disposition: form-data; name="respaldo"; filename=""\r\n'
                      'Content-Type: application/octet-stream\r\n\r\n\r\n')
        partes.append('--limite--\r\n')
        return ''.join(partes).encode('utf-8')

    def test_reclamo_con_input_de_archivo_vacio_del_navegador_se_registra(self):
        self.client.force_login(self.delegado)
        antes = self.foto()
        actividades = (Actividad.objects.count(), Solicitud.objects.count(), list(CupoDiario.objects.values()))
        cuerpo = self.cuerpo_multipart({**self.datos, 'tipo': 'reclamo', 'fecha': '2026-11-13',
                                        'asunto': 'Mala atención en mesa'})
        respuesta = self.client.generic('POST', self.nueva, cuerpo,
                                        content_type='multipart/form-data; boundary=limite')
        self.assertEqual(respuesta.status_code, 302)
        registro = FelicitacionReclamo.objects.get()
        self.assertEqual((registro.tipo, registro.funcionario_id, registro.respaldo.name, registro.delegacion_id),
                         ('reclamo', self.funcionario.pk, '', self.norte.pk))
        self.assertEqual(registro.fecha, date(2026, 11, 13))
        self.assertEqual(self.archivos(), antes[1])
        self.assertEqual(actividades, (Actividad.objects.count(), Solicitud.objects.count(),
                                       list(CupoDiario.objects.values())))
        self.assertContains(self.client.get(respuesta['Location']), 'Mala atención del funcionario')

    def test_felicitacion_con_input_de_archivo_vacio_exige_respaldo_real(self):
        self.client.force_login(self.delegado)
        antes = self.foto()
        respuesta = self.client.generic('POST', self.nueva, self.cuerpo_multipart(self.datos),
                                        content_type='multipart/form-data; boundary=limite')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Adjunte el respaldo formal en PDF, JPG o PNG.')
        self.assertNotContains(respuesta, 'Se enviaron campos no permitidos.')
        self.assertEqual(self.foto(), antes)

    def test_respaldo_forjado_como_texto_sigue_rechazado(self):
        self.client.force_login(self.delegado)
        antes = self.foto()
        for valor in ('privado.txt', 'respaldo.png', ' '):
            with self.subTest(valor=valor):
                respuesta = self.client.post(self.nueva, {**self.datos, 'respaldo': valor})
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'Se enviaron campos no permitidos.')
                self.assertEqual(self.foto(), antes)
        respuesta = self.client.post(self.nueva, {**self.datos, 'archivo': 'privado.txt'})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Se enviaron campos no permitidos.')
        self.assertEqual(self.foto(), antes)

    def test_respaldo_privado_respeta_el_alcance_visible(self):
        self.assertEqual(self.alta(asunto='Norte privado', archivo=self.respaldo()).status_code, 302)
        norte = FelicitacionReclamo.objects.get(asunto='Norte privado')
        respuesta = self.alta(self.otro, asunto='Sur privado', funcionario=str(self.ajeno.pk),
                              archivo=self.respaldo())
        self.assertEqual(respuesta.status_code, 302)
        sur = FelicitacionReclamo.objects.get(asunto='Sur privado')
        for actor, norte_ok, sur_ok in ((self.delegado, True, False), (self.funcionario, True, False),
                                        (self.admin, True, True), (self.coordinador, True, True)):
            with self.subTest(actor=actor.email):
                self.client.force_login(actor)
                self.assertEqual(self.client.get(self.ruta_respaldo(norte)).status_code, 200 if norte_ok else 404)
                self.assertEqual(self.client.get(self.ruta_respaldo(sur)).status_code, 200 if sur_ok else 404)
                self.assertEqual(self.client.post(self.ruta_respaldo(norte)).status_code, 405)
        self.client.logout()
        respuesta = self.client.get(self.ruta_respaldo(norte))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/login/?next=', respuesta['Location'])

    def test_registro_historico_sin_funcionario_ni_respaldo_se_conserva(self):
        antes = self.archivos()
        historico = FelicitacionReclamo.objects.create(tipo='felicitacion', fecha=date(2025, 5, 5),
            asunto='Histórico', descripcion='Detalle', procedencia='Vecino',
            delegacion=self.norte, creado_por=self.delegado)
        self.assertEqual(self.archivos(), antes)
        self.client.force_login(self.delegado)
        self.assertContains(self.client.get(self.lista), 'Histórico')
        detalle = self.client.get(reverse('organizacion:felicitacion_reclamo_detail', args=[historico.pk]))
        self.assertEqual(detalle.status_code, 200)
        self.assertContains(detalle, 'Sin funcionario asignado')
        self.assertContains(detalle, 'Sin respaldo adjunto')
        self.assertEqual(self.client.get(self.ruta_respaldo(historico)).status_code, 404)

    def test_fallo_al_guardar_respaldo_elimina_archivo_y_no_deja_fila(self):
        self.client.force_login(self.delegado)
        antes = self.foto()
        guardar = FelicitacionReclamo.save

        def fallar(registro, *args, **kwargs):
            if 'respaldo' in (kwargs.get('update_fields') or ()):
                raise RuntimeError('Fallo posterior al almacenamiento')
            return guardar(registro, *args, **kwargs)

        with patch.object(FelicitacionReclamo, 'save', fallar):
            with self.assertRaisesRegex(RuntimeError, 'Fallo posterior al almacenamiento'):
                self.client.post(self.nueva, {**self.datos, 'respaldo': self.respaldo()})
        self.assertEqual(self.foto(), antes)
