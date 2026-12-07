"""Contrato de la API móvil del Funcionario."""
import json
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone

from actividades.models import Actividad, Evidencia
from actividades.tests.base import CLAVE, HOY, BaseActividades, crear_usuario, imagen_png
from api_movil.models import TokenMovil, resumir
from cuentas.validadores import Rol
from django.core.files.uploadedfile import SimpleUploadedFile


def url(nombre, *args):
    return reverse(f'api_movil:{nombre}', args=args)


class BaseApi(BaseActividades):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    def ingresar(self, correo='funcionario@example.com', clave=CLAVE):
        return self.client.post(url('sesion'), json.dumps({'correo': correo, 'clave': clave}),
                                content_type='application/json')

    def token(self, usuario=None):
        _, clave = TokenMovil.emitir(usuario or self.funcionario)
        return {'HTTP_AUTHORIZATION': f'Bearer {clave}'}


class Sesion(BaseApi):
    def test_ingreso_entrega_token_y_perfil(self):
        respuesta = self.ingresar('  FUNCIONARIO@example.com ')
        self.assertEqual(respuesta.status_code, 201)
        datos = respuesta.json()
        self.assertEqual(datos['funcionario']['correo'], 'funcionario@example.com')
        self.assertEqual(datos['funcionario']['delegacion'], self.delegacion.nombre)
        self.assertEqual(datos['funcionario']['cargo'], self.cargo.nombre)
        # La base guarda solo el resumen del token.
        token = TokenMovil.objects.get()
        self.assertEqual(token.clave_hash, resumir(datos['token']))
        self.assertNotEqual(token.clave_hash, datos['token'])

    def test_credenciales_invalidas(self):
        respuesta = self.ingresar(clave='otra')
        self.assertEqual(respuesta.status_code, 401)
        self.assertEqual(respuesta.json()['codigo'], 'credenciales')
        self.assertFalse(TokenMovil.objects.exists())

    def test_solo_funcionarios(self):
        for correo in ('delegado@example.com', 'coordinador@example.com', 'admin@example.com'):
            respuesta = self.ingresar(correo)
            self.assertEqual(respuesta.status_code, 403, correo)
            self.assertEqual(respuesta.json()['codigo'], 'rol_no_permitido')
        self.assertFalse(TokenMovil.objects.exists())

    def test_contrasena_temporal_se_cambia_en_la_web(self):
        self.funcionario.contrasena_temporal = True
        self.funcionario.save(update_fields=['contrasena_temporal'])
        respuesta = self.ingresar()
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(respuesta.json()['codigo'], 'contrasena_temporal')

    def test_cuerpo_invalido(self):
        respuesta = self.client.post(url('sesion'), 'no-json', content_type='application/json')
        self.assertEqual(respuesta.status_code, 400)

    def test_cerrar_sesion_revoca_el_token(self):
        cabecera = self.token()
        self.assertEqual(self.client.delete(url('sesion'), **cabecera).status_code, 204)
        self.assertFalse(TokenMovil.objects.exists())
        self.assertEqual(self.client.get(url('perfil'), **cabecera).status_code, 401)


class Token(BaseApi):
    def test_sin_token_o_token_falso(self):
        self.assertEqual(self.client.get(url('perfil')).status_code, 401)
        respuesta = self.client.get(url('perfil'), HTTP_AUTHORIZATION='Bearer inventado')
        self.assertEqual(respuesta.status_code, 401)
        self.assertEqual(respuesta.json()['codigo'], 'sesion_invalida')

    def test_la_cookie_de_sesion_web_no_basta(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(url('perfil')).status_code, 401)

    def test_token_expirado(self):
        cabecera = self.token()
        TokenMovil.objects.update(expira_en=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.get(url('perfil'), **cabecera).status_code, 401)

    def test_desactivar_la_cuenta_invalida_el_token(self):
        cabecera = self.token()
        self.funcionario.is_active = False
        self.funcionario.save()
        self.assertEqual(self.client.get(url('perfil'), **cabecera).status_code, 401)
        self.assertFalse(TokenMovil.objects.exists())

    def test_perfil(self):
        respuesta = self.client.get(url('perfil'), **self.token())
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['rol'], Rol.FUNCIONARIO)


class Actividades(BaseApi):
    def test_lista_solo_las_propias_con_su_estado(self):
        sin_evidencia = self.crear_actividad(descripcion='Sin foto (demo)')
        pendiente = self.crear_evidencia(self.crear_actividad(descripcion='Pendiente (demo)'))
        rechazada = self.crear_evidencia(self.crear_actividad(descripcion='Rechazada (demo)'))
        rechazada.rechazar(self.delegado, 'Foto borrosa')
        companero = crear_usuario('otro@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.crear_actividad(funcionario=companero, descripcion='Ajena (demo)')

        respuesta = self.client.get(url('actividades'), **self.token())
        self.assertEqual(respuesta.status_code, 200)
        por_id = {a['id']: a for a in respuesta.json()['actividades']}
        self.assertEqual(len(por_id), 3)
        self.assertEqual(por_id[str(sin_evidencia.pk)]['estado'], 'sin_evidencia')
        self.assertTrue(por_id[str(sin_evidencia.pk)]['puedeSubirEvidencia'])
        self.assertEqual(por_id[str(pendiente.actividad.pk)]['estado'], 'revision')
        fila = por_id[str(rechazada.actividad.pk)]
        self.assertEqual(fila['estado'], 'rechazada')
        self.assertEqual(fila['observacion'], 'Foto borrosa')
        self.assertFalse(fila['puedeSubirEvidencia'])

    def test_subir_evidencia_a_actividad_existente(self):
        actividad = self.crear_actividad()
        cabecera = self.token()
        respuesta = self.client.post(url('evidencia', actividad.pk), {'foto': imagen_png()}, **cabecera)
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        self.assertEqual(respuesta.json()['estado'], 'revision')
        self.assertEqual(Evidencia.objects.get().estado, Evidencia.Estado.PENDIENTE)
        # Una segunda entrega ya no corresponde.
        otra = self.client.post(url('evidencia', actividad.pk), {'foto': imagen_png()}, **cabecera)
        self.assertEqual(otra.status_code, 404)

    def test_evidencia_de_otro_funcionario_no_existe(self):
        companero = crear_usuario('otro@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        ajena = self.crear_actividad(funcionario=companero)
        respuesta = self.client.post(url('evidencia', ajena.pk), {'foto': imagen_png()}, **self.token())
        self.assertEqual(respuesta.status_code, 404)
        self.assertFalse(Evidencia.objects.exists())

    def test_evidencia_rechaza_formato_no_permitido(self):
        actividad = self.crear_actividad()
        pdf = SimpleUploadedFile('acta.pdf', b'%PDF-1.4', content_type='application/pdf')
        respuesta = self.client.post(url('evidencia', actividad.pk), {'foto': pdf}, **self.token())
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('foto', respuesta.json()['campos'])

    def test_registrar_actividad_realizada_con_foto(self):
        datos = {'fecha': HOY.isoformat(), 'item': self.item.pk,
                 'descripcion': 'Visita a sede vecinal (demo)', 'accion': 'Levantamiento',
                 'foto': imagen_png()}
        respuesta = self.client.post(url('actividades'), datos, **self.token())
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.funcionario, self.funcionario)
        self.assertEqual(respuesta.json()['estado'], 'revision')
        self.assertTrue(respuesta.json()['codigo'])

    def test_registrar_aplica_las_reglas_de_la_web(self):
        cabecera = self.token()
        futura = {'fecha': (HOY + timedelta(days=1)).isoformat(), 'item': self.item.pk,
                  'descripcion': 'Futura (demo)'}
        respuesta = self.client.post(url('actividades'), futura, **cabecera)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('fecha', respuesta.json()['campos'])
        ajeno = {'fecha': HOY.isoformat(), 'item': self.item_otra_delegacion.pk,
                 'descripcion': 'Ítem ajeno (demo)'}
        respuesta = self.client.post(url('actividades'), ajeno, **cabecera)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('item', respuesta.json()['campos'])
        self.assertFalse(Actividad.objects.exists())

    def test_items_y_cabecera_de_su_delegacion(self):
        cabecera = self.token()
        items = self.client.get(url('items'), **cabecera).json()['items']
        self.assertEqual([i['nombre'] for i in items], [self.item.nombre])
        directivos = self.client.get(url('cabecera'), **cabecera).json()['directivos']
        self.assertEqual([d['correo'] for d in directivos], ['delegado@example.com'])


class Cors(BaseApi):
    def test_preflight_de_la_app(self):
        respuesta = self.client.options(url('actividades'), HTTP_ORIGIN='https://localhost')
        self.assertEqual(respuesta.status_code, 204)
        self.assertEqual(respuesta['Access-Control-Allow-Origin'], 'https://localhost')
        self.assertIn('Authorization', respuesta['Access-Control-Allow-Headers'])

    def test_origen_ajeno_no_recibe_cors(self):
        respuesta = self.client.options(url('actividades'), HTTP_ORIGIN='https://sitio-ajeno.example')
        self.assertNotIn('Access-Control-Allow-Origin', respuesta)

    def test_metodo_no_permitido(self):
        respuesta = self.client.put(url('perfil'), **self.token())
        self.assertEqual(respuesta.status_code, 405)
