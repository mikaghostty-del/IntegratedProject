from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from indicadores.models import Item
from organizacion.models import Cargo, Delegacion


class AsignacionesItemTests(TestCase):
    def test_admin_rechaza_post_inactivo(self):
        from cuentas.models import Usuario
        admin = Usuario.objects.create_superuser(
            email='admin@example.com', password='Clave-larga-123', first_name='Admin',
            last_name='Prueba', rol='Administrador',
        )
        self.client.force_login(admin)
        cargo = Cargo.objects.create(nombre='Inactivo', activo=False)
        delegacion = Delegacion.objects.create(nombre='Delegación')
        respuesta = self.client.post('/admin/indicadores/item/add/', {
            'nombre': 'Nuevo', 'cargo': cargo.pk, 'delegacion': delegacion.pk, 'activo': 'on',
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('cargo', respuesta.context['adminform'].form.errors)
        self.assertEqual(Item.objects.count(), 0)

    @override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
    def test_admin_ambos_campos_alta_edicion_y_opciones_sin_mutar(self):
        from cuentas.models import Usuario
        admin = Usuario.objects.create_superuser(
            email='admin@example.com', password='Clave-fixture!7824', first_name='Admin',
            last_name='Pruebas', rol='Administrador',
        )
        self.client.force_login(admin)
        cargo = Cargo.objects.create(nombre='Cargo')
        delegacion = Delegacion.objects.create(nombre='Delegación')
        item = Item.objects.create(nombre='Original', cargo=cargo, delegacion=delegacion)
        cargo.activo = False
        cargo.save()
        delegacion.activa = False
        delegacion.save()
        otro_cargo = Cargo.objects.create(nombre='Otro', activo=False)
        otra_delegacion = Delegacion.objects.create(nombre='Otra', activa=False)
        cargo_activo = Cargo.objects.create(nombre='Activo')
        delegacion_activa = Delegacion.objects.create(nombre='Activa')

        def estado():
            return tuple(list(modelo.objects.order_by('pk').values())
                         for modelo in (Item, Usuario, Cargo, Delegacion))

        for crear in (True, False):
            ruta = (reverse('admin:indicadores_item_add') if crear else
                    reverse('admin:indicadores_item_change', args=[item.pk]))
            respuesta = self.client.get(ruta)
            self.assertEqual(respuesta.status_code, 200)
            formulario = respuesta.context['adminform'].form
            for campo, actual, activo, otro in (
                ('cargo', cargo, cargo_activo, otro_cargo),
                ('delegacion', delegacion, delegacion_activa, otra_delegacion),
            ):
                with self.subTest(crear=crear, campo=campo):
                    opciones = list(formulario.fields[campo].queryset)
                    self.assertIn(activo, opciones)
                    self.assertNotIn(otro, opciones)
                    self.assertEqual(actual in opciones, not crear)
                    datos = dict(nombre='Intento', cargo=cargo_activo.pk if crear else cargo.pk,
                                 delegacion=delegacion_activa.pk if crear else delegacion.pk,
                                 activo='on', _save='Guardar')
                    datos[campo] = otro.pk
                    antes = estado()
                    respuesta = self.client.post(ruta, datos)
                    self.assertEqual(respuesta.status_code, 200)
                    self.assertIn(campo, respuesta.context['adminform'].form.errors)
                    self.assertEqual(estado(), antes)
                    self.assertEqual(self.client.get('/admin/').status_code, 200)
        respuesta = self.client.post(reverse('admin:indicadores_item_change', args=[item.pk]), {
            'nombre': 'Histórico editado', 'cargo': cargo.pk, 'delegacion': delegacion.pk,
            'activo': 'on', '_save': 'Guardar',
        })
        self.assertEqual(respuesta.status_code, 302)
        item.refresh_from_db()
        self.assertEqual((item.nombre, item.cargo_id, item.delegacion_id),
                         ('Histórico editado', cargo.pk, delegacion.pk))

    def test_cache_activa_no_bypassa(self):
        cargo = Cargo.objects.create(nombre='Cargo')
        delegacion = Delegacion.objects.create(nombre='Delegación')
        item = Item(nombre='Nuevo', cargo=cargo, delegacion=delegacion)
        Delegacion.objects.filter(pk=delegacion.pk).update(activa=False)
        with self.assertRaisesMessage(ValidationError, 'No se puede asignar una delegación inactiva.'):
            item.save()
        self.assertEqual(Item.objects.count(), 0)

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
                    Item.objects.create(nombre='Nuevo', **datos)
                item = Item.objects.create(nombre='Original', cargo=cargo, delegacion=delegacion)
                setattr(actual, estado, False)
                actual.save()
                item.nombre = 'Editado'
                item.save()
                setattr(item, campo, otro)
                item.save(update_fields=['nombre'])
                with self.assertRaises(ValidationError):
                    item.save()
                item.refresh_from_db()
                self.assertEqual(getattr(item, campo + '_id'), actual.pk)
                self.assertEqual(item.nombre, 'Editado')
                setattr(otro, estado, True)
                otro.save()
                setattr(item, campo, otro)
                item.save()
