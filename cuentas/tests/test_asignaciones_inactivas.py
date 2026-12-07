from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.models import Usuario
from organizacion.models import Cargo, Delegacion


class AsignacionesUsuarioTests(TestCase):
    modelo = Usuario

    def crear(self, cargo, delegacion):
        return self.modelo.objects.create(
            email='prueba@example.com', first_name='Una', last_name='Persona',
            rol='Administrador', password='!inutilizable', cargo=cargo, delegacion=delegacion,
        )

    def test_opciones_y_rechazo_formulario(self):
        from cuentas.formularios import FormularioEditarUsuario
        cargo = Cargo.objects.create(nombre='Cargo')
        delegacion = Delegacion.objects.create(nombre='Delegación')
        usuario = self.crear(cargo, delegacion)
        otro = Cargo.objects.create(nombre='Inactivo', activo=False)
        cargo.activo = False
        cargo.save()
        formulario = FormularioEditarUsuario(instance=usuario)
        self.assertEqual(list(formulario.fields['cargo'].queryset), [cargo])
        datos = dict(email=usuario.email, first_name='Una', last_name='Persona',
                     rol='Administrador', is_active=True, cargo=otro.pk, delegacion=delegacion.pk)
        formulario = FormularioEditarUsuario(datos, instance=usuario)
        self.assertFalse(formulario.is_valid())
        self.assertIn('cargo', formulario.errors)
        usuario.refresh_from_db()
        self.assertEqual(usuario.cargo_id, cargo.pk)
        self.assertEqual(usuario.version_sesion, 0)

    def test_cache_y_retiro_opcional(self):
        cargo = Cargo.objects.create(nombre='Cargo')
        delegacion = Delegacion.objects.create(nombre='Delegación')
        usuario = self.crear(cargo, delegacion)
        otro = Cargo.objects.create(nombre='Otro')
        usuario.cargo = otro
        Cargo.objects.filter(pk=otro.pk).update(activo=False)
        with self.assertRaisesMessage(ValidationError, 'No se puede asignar un cargo inactivo.'):
            usuario.save()
        usuario.cargo = None
        usuario.delegacion = None
        usuario.password = '!otra'
        usuario.save()
        usuario.refresh_from_db()
        self.assertIsNone(usuario.cargo)
        self.assertIsNone(usuario.delegacion)
        self.assertEqual(usuario.password, '!otra')

    def test_catalogos(self):
        for modelo, campo, estado in ((Cargo, 'cargo', 'activo'), (Delegacion, 'delegacion', 'activa')):
            with self.subTest(campo=campo):
                cargo = Cargo.objects.create(nombre='Cargo')
                delegacion = Delegacion.objects.create(nombre='Delegación')
                actual = cargo if campo == 'cargo' else delegacion
                otro = modelo.objects.create(nombre='Otro', **{estado: False})
                datos = {'cargo': cargo, 'delegacion': delegacion}
                datos[campo] = otro
                with self.assertRaises(ValidationError):
                    self.crear(**datos)
                usuario = self.crear(cargo, delegacion)
                setattr(actual, estado, False)
                actual.save()
                usuario.first_name = 'Otra'
                usuario.save(update_fields=['first_name'])
                setattr(usuario, campo, otro)
                usuario.save(update_fields=['first_name'])
                with self.assertRaises(ValidationError):
                    usuario.save()
                usuario.refresh_from_db()
                self.assertEqual(getattr(usuario, campo + '_id'), actual.pk)
                self.assertEqual(usuario.version_sesion, 0)
                setattr(otro, estado, True)
                otro.save()
                setattr(usuario, campo, otro)
                usuario.save()
                usuario.delete()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class FronterasAsignacionesUsuarioTests(TestCase):
    clave = 'Clave-fixture!7824'
    nueva = 'Nueva!Bruma-84_Cauce'

    @classmethod
    def setUpTestData(cls):
        cls.cargo = Cargo.objects.create(nombre='Cargo')
        cls.delegacion = Delegacion.objects.create(nombre='Delegación')
        cls.actor = Usuario.objects.create_user(
            email='actor@example.com', password=cls.clave, first_name='Admin',
            last_name='Pruebas', rol='Administrador',
        )
        cls.usuario = Usuario.objects.create_user(
            email='funcionario@example.com', password=cls.clave, first_name='Una',
            last_name='Persona', rol='Funcionario', cargo=cls.cargo, delegacion=cls.delegacion,
        )
        cls.otro_cargo = Cargo.objects.create(nombre='Otro cargo', activo=False)
        cls.otra_delegacion = Delegacion.objects.create(nombre='Otra delegación', activa=False)

    def estado(self):
        from indicadores.models import Item
        return tuple(list(modelo.objects.order_by('pk').values())
                     for modelo in (Usuario, Cargo, Delegacion, Item))

    def datos(self):
        return dict(email=self.usuario.email, first_name='Modificado', last_name='Persona',
                    rol='Funcionario', cargo=self.cargo, delegacion=self.delegacion, is_active=True)

    def test_http_y_servicios_rechazan_altas_y_reasignaciones_sin_mutar(self):
        from cuentas.contratos import estado_usuario
        from cuentas.servicios import crear_usuario, editar_usuario
        self.client.force_login(self.actor)
        # La relación de origen ya es histórica; no autoriza otra inactiva.
        self.cargo.activo = False
        self.cargo.save()
        self.delegacion.activa = False
        self.delegacion.save()
        for campo, otro, mensaje in (
            ('cargo', self.otro_cargo, 'No se puede asignar un cargo inactivo.'),
            ('delegacion', self.otra_delegacion, 'No se puede asignar una delegación inactiva.'),
        ):
            for crear in (True, False):
                with self.subTest(campo=campo, crear=crear):
                    datos = self.datos()
                    datos[campo] = otro
                    if crear:
                        # La otra relación sí debe ser válida para aislar el rechazo.
                        datos['email'] = 'nuevo@example.com'
                        datos['contrasena1'] = datos['contrasena2'] = self.clave
                        otro_campo = 'delegacion' if campo == 'cargo' else 'cargo'
                        modelo = Delegacion if otro_campo == 'delegacion' else Cargo
                        datos[otro_campo] = modelo.objects.create(nombre='Válido')
                    antes = self.estado()
                    with self.assertRaisesMessage(ValidationError, mensaje) as error:
                        if crear:
                            crear_usuario(self.actor, datos)
                        else:
                            editar_usuario(self.actor, self.usuario.pk, datos, estado_usuario(self.usuario))
                    self.assertIn(campo, error.exception.message_dict)
                    self.assertEqual(self.estado(), antes)
                    post = {nombre: (valor.pk if isinstance(valor, (Cargo, Delegacion)) else valor)
                            for nombre, valor in datos.items()}
                    ruta = (reverse('cuentas:usuario_crear') if crear else
                            reverse('cuentas:usuario_editar', args=[self.usuario.pk]))
                    respuesta = self.client.post(ruta, post)
                    self.assertEqual(respuesta.status_code, 200)
                    self.assertIn(campo, respuesta.context['form'].errors)
                    self.assertEqual(self.estado(), antes)
                    self.assertEqual(self.client.get(reverse('cuentas:mi_cuenta')).status_code, 200)

    def test_historicas_conservan_login_perfil_y_cambio_de_clave(self):
        from cuentas.servicios import cambiar_contrasena_propia
        self.cargo.activo = False
        self.cargo.save()
        self.delegacion.activa = False
        self.delegacion.save()
        antes = self.estado()
        self.assertTrue(self.client.login(email=self.usuario.email, password=self.clave))
        tras_login = self.estado()
        self.assertIsNotNone(tras_login[0][1]['last_login'])
        esperado = antes[0][1].copy()
        esperado['last_login'] = tras_login[0][1]['last_login']
        self.assertEqual(tras_login[0][1], esperado)
        self.assertEqual(tras_login[0][0], antes[0][0])
        self.assertEqual(tras_login[1:], antes[1:])
        antes = tras_login
        self.assertEqual(self.client.get(reverse('cuentas:mi_cuenta')).status_code, 200)
        self.assertEqual(self.estado(), antes)
        vigente = cambiar_contrasena_propia(
            self.usuario, self.usuario.get_session_auth_hash(), self.clave, self.nueva,
        )
        self.assertTrue(vigente.check_password(self.nueva))
        self.usuario.refresh_from_db()
        despues = self.estado()
        anterior_usuario = antes[0][1].copy()
        actual_usuario = despues[0][1].copy()
        self.assertNotEqual(actual_usuario.pop('password'), anterior_usuario.pop('password'))
        self.assertEqual(actual_usuario, anterior_usuario)
        self.assertEqual(despues[1:], antes[1:])
        self.assertEqual(despues[0][0], antes[0][0])
        self.assertTrue(self.client.login(email=self.usuario.email, password=self.nueva))
        self.assertEqual(self.client.get(reverse('cuentas:mi_cuenta')).status_code, 200)

    def test_password_parcial_ignora_fk_inactiva_no_escrita(self):
        for campo, otro in (('cargo', self.otro_cargo), ('delegacion', self.otra_delegacion)):
            with self.subTest(campo=campo):
                self.usuario.refresh_from_db()
                anteriores = (self.usuario.cargo_id, self.usuario.delegacion_id, self.usuario.version_sesion)
                setattr(self.usuario, campo, otro)
                self.usuario.set_password(self.nueva)
                self.usuario.save(update_fields=['password'])
                self.usuario.refresh_from_db()
                self.assertTrue(self.usuario.check_password(self.nueva))
                self.assertEqual((self.usuario.cargo_id, self.usuario.delegacion_id,
                                  self.usuario.version_sesion), anteriores)
