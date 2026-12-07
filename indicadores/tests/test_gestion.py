from datetime import date
from tempfile import TemporaryDirectory
from django.test import TestCase, override_settings
from actividades.tests.base import imagen_png
from django.urls import reverse
from django.core.exceptions import ValidationError
from actividades.models import Actividad, Evidencia, Validacion
from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion
from indicadores.models import AsignacionMetaFuncionario, Item, MetaItem, Periodo


class GestionTests(TestCase):
    def setUp(self):
        self.d = Delegacion.objects.create(nombre='Centro')
        self.c = Cargo.objects.create(nombre='Inspector')
        self.u = Usuario.objects.create_user(email='delegado@example.com', password='Clave123!',
            first_name='Ana', last_name='Perez', rol=Rol.DELEGADO, delegacion=self.d)
        self.p = Periodo.objects.create(nombre='Actual', fecha_inicio=date(2026, 1, 1),
            fecha_fin=date(2026, 6, 30), abierto=True)
        self.client.force_login(self.u)

    def datos(self):
        return {'accion': 'guardar', 'cargo': self.c.pk, 'periodo': self.p.pk,
            'filas-TOTAL_FORMS': '2', 'filas-INITIAL_FORMS': '0',
            'filas-0-nombre': 'Visitas', 'filas-0-peso': '40', 'filas-0-objetivo': '2',
            'filas-1-nombre': 'Informes', 'filas-1-peso': '60', 'filas-1-objetivo': '3'}

    def estado(self):
        return [list(m.objects.order_by('pk').values()) for m in (Item, MetaItem, Periodo, Actividad, Evidencia, Validacion)]

    def test_crear_y_redistribuir(self):
        url = reverse('indicadores:pautas')
        self.assertEqual(self.client.post(url, self.datos()).status_code, 302)
        metas = list(MetaItem.objects.order_by('pk'))
        datos = self.datos()
        for n, meta in enumerate(metas):
            datos[f'filas-{n}-meta'] = meta.pk
        datos.update({'filas-0-peso': 70, 'filas-1-peso': 30, 'filas-0-objetivo': 9})
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        self.assertEqual(list(MetaItem.objects.order_by('pk').values_list('peso', 'objetivo')), [(70, 9), (30, 3)])

    def test_invalidos_atomicos(self):
        for campo, valor in [('filas-0-peso', '0'), ('filas-0-peso', '101'),
                ('filas-0-peso', '1.5'), ('filas-0-peso', '30'),
                ('filas-0-objetivo', '0'), ('filas-0-nombre', ' '),
                ('filas-0-nombre', 'x' * 61), ('filas-0-nombre', 'INFORMES'),
                ('periodo', '999'), ('cargo', '999'), ('accion', 'borrar'),
                ('filas-0-meta', '999'), ('delegacion', '999')]:
            with self.subTest(campo=campo, valor=valor):
                datos = self.datos(); datos[campo] = valor
                antes = self.estado()
                r = self.client.post(reverse('indicadores:pautas'), datos)
                self.assertContains(r, 'No se guardó', status_code=400)
                self.assertEqual(self.estado(), antes)

    def test_roles_y_catalogos(self):
        for rol in (Rol.COORDINADOR, Rol.ADMINISTRADOR, Rol.FUNCIONARIO):
            self.u.rol = rol
            self.u.cargo = self.c
            self.u.save()
            antes = self.estado()
            self.assertEqual(self.client.post(reverse('indicadores:pautas'), self.datos()).status_code, 403)
            self.assertEqual(self.estado(), antes)
        self.u.rol = Rol.DELEGADO; self.u.save()
        self.c.desactivar()
        antes = self.estado()
        self.assertContains(self.client.post(reverse('indicadores:pautas'), self.datos()), 'No se guardó', status_code=400)
        self.assertEqual(self.estado(), antes)

    def test_historia_y_referencias(self):
        item = Item.objects.create(nombre='Visitas', cargo=self.c, delegacion=self.d)
        meta = MetaItem.objects.create(item=item, periodo=self.p, peso=100, objetivo=4)
        pasado = Periodo.objects.create(nombre='Pasado', fecha_inicio=date(2025, 1, 1),
            fecha_fin=date(2025, 12, 31))
        historica = MetaItem.objects.create(item=item, periodo=pasado, peso=100, objetivo=8)
        otra = Delegacion.objects.create(nombre='Otra')
        ajeno = Item.objects.create(nombre='Ajeno', cargo=self.c, delegacion=otra)
        meta_ajena = MetaItem.objects.create(item=ajeno, periodo=self.p, peso=100, objetivo=7)
        funcionario = Usuario.objects.create_user(email='funcionario@example.com', password='Clave123!',
            first_name='Juan', last_name='Perez', rol=Rol.FUNCIONARIO, delegacion=self.d, cargo=self.c)
        # Desde T2a una actividad aporta solo si su autor tiene la asignación propia del ítem.
        AsignacionMetaFuncionario.objects.create(funcionario=funcionario, item=item, periodo=self.p,
                                                 objetivo=4, peso=100)
        actividad = Actividad.objects.create(item=item, funcionario=funcionario,
            fecha=date(2026, 2, 1), descripcion='Trabajo registrado', contacto='Vecino',
            telefono='+56912345678', tipo_declarado='ejecucion', beneficiario_declarado='otro')
        datos = self.datos()
        datos['filas-0-meta'] = meta.pk
        for campo, valor in [('filas-0-meta', meta_ajena.pk), ('periodo', pasado.pk),
                              ('filas-0-meta', ''), ('filas-1-meta', meta.pk)]:
            intento = datos.copy(); intento[campo] = valor
            antes = self.estado()
            self.assertContains(self.client.post(reverse('indicadores:pautas'), intento),
                'No se guardó', status_code=400)
            self.assertEqual(self.estado(), antes)
        carpeta = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=carpeta))
        evidencia = Evidencia.objects.create(actividad=actividad, archivo=imagen_png())
        evidencia.aprobar(self.u)
        actividad.revisar_puntaje(self.u, revision=actividad.revision_puntaje,
                                   tipo='ejecucion', beneficiario='otro', puntuar=True)
        self.assertEqual(Actividad.aprobadas_de(funcionario, meta.item, self.p).count(), 1)
        self.assertEqual(self.client.post(reverse('indicadores:pautas'), datos).status_code, 302)
        historica.refresh_from_db(); meta_ajena.refresh_from_db(); actividad.refresh_from_db(); item.refresh_from_db()
        self.assertEqual((historica.item_id, historica.objetivo, historica.peso), (item.pk, 8, 100))
        self.assertEqual((meta_ajena.objetivo, meta_ajena.peso), (7, 100))
        self.assertEqual((actividad.item_id, item.nombre, item.activo), (item.pk, 'Visitas', True))
        meta.refresh_from_db()
        self.assertEqual((meta.item_id, meta.objetivo, meta.peso), (item.pk, 2, 40))
        self.assertEqual(Actividad.aprobadas_de(funcionario, meta.item, self.p).count(), 1)
        nueva = MetaItem.objects.get(periodo=self.p, item__nombre='Informes')
        datos['filas-1-meta'] = nueva.pk
        datos['filas-0-nombre'] = 'Visitas nuevas'
        antes = self.estado()
        respuesta = self.client.post(reverse('indicadores:pautas'), datos)
        self.assertContains(respuesta, 'El nombre de un ítem existente no se puede cambiar desde la pauta.', status_code=400)
        self.assertEqual(self.estado(), antes)
        meta.refresh_from_db()
        self.assertEqual(Actividad.aprobadas_de(funcionario, meta.item, self.p).count(), 1)

    def test_identificador_opcional_positivo(self):
        url = reverse('indicadores:pautas')
        for valor in ('0', '-1', '999'):
            with self.subTest(valor=valor):
                datos = self.datos()
                datos['filas-0-meta'] = valor
                antes = self.estado()
                self.assertContains(self.client.post(url, datos), 'No se guardó', status_code=400)
                self.assertEqual(self.estado(), antes)
        datos = self.datos()
        datos['filas-0-meta'] = ''
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        self.assertEqual(MetaItem.objects.count(), 2)

    def test_nombres_existentes_solo_lectura(self):
        url = reverse('indicadores:pautas')
        self.assertEqual(self.client.post(url, self.datos()).status_code, 302)
        respuesta = self.client.get(url, {'cargo': self.c.pk, 'periodo': self.p.pk})
        self.assertEqual(respuesta.status_code, 200)
        filas = respuesta.context['filas']
        for fila in filas.initial_forms:
            self.assertIn('readonly', fila.fields['nombre'].widget.attrs)
            self.assertFalse(fila.fields['nombre'].disabled)
            self.assertEqual(fila['nombre'].value(), fila.initial['nombre'])
        self.assertNotIn('readonly', filas.extra_forms[0].fields['nombre'].widget.attrs)
        self.assertNotIn('readonly', filas.empty_form.fields['nombre'].widget.attrs)

    def test_cargo_ajeno_y_item_inactivo(self):
        self.assertEqual(self.client.post(reverse('indicadores:pautas'), self.datos()).status_code, 302)
        metas = list(MetaItem.objects.order_by('pk'))
        datos = self.datos()
        for n, meta in enumerate(metas):
            datos[f'filas-{n}-meta'] = meta.pk
        otro = Cargo.objects.create(nombre='Otro cargo')
        intento = datos.copy()
        intento['cargo'] = otro.pk
        antes = self.estado()
        self.assertContains(self.client.post(reverse('indicadores:pautas'), intento), 'No se guardó', status_code=400)
        self.assertEqual(self.estado(), antes)
        item = metas[0].item
        item.activo = False
        item.save()
        antes = self.estado()
        self.assertContains(self.client.post(reverse('indicadores:pautas'), datos), 'ítem inactivo', status_code=400)
        self.assertEqual(self.estado(), antes)

    def test_revocacion_y_delegacion_inactiva(self):
        self.d.desactivar()
        antes = self.estado()
        self.assertEqual(self.client.post(reverse('indicadores:pautas'), self.datos()).status_code, 403)
        self.assertEqual(self.estado(), antes)
        self.d.activar()
        self.u.is_active = False; self.u.save()
        antes = self.estado()
        self.assertEqual(self.client.post(reverse('indicadores:pautas'), self.datos()).status_code, 302)
        self.assertEqual(self.estado(), antes)

    def test_validadores_previos_y_navegacion(self):
        item = Item.objects.create(nombre='Uno', cargo=self.c, delegacion=self.d)
        MetaItem.objects.create(item=item, periodo=self.p, peso=60, objetivo=1)
        otro = Item.objects.create(nombre='Dos', cargo=self.c, delegacion=self.d)
        meta = MetaItem(item=otro, periodo=self.p, peso=41, objetivo=1)
        with self.assertRaisesMessage(ValidationError, 'Los pesos suman 101'):
            meta.full_clean()
        meta.peso = 40
        meta.full_clean()
        duplicada = MetaItem(item=item, periodo=self.p, peso=1, objetivo=1)
        with self.assertRaisesMessage(ValidationError, 'Este ítem ya tiene una meta'):
            duplicada.full_clean()
        respuesta = self.client.get(reverse('cuentas:inicio'), follow=True)
        self.assertContains(respuesta, reverse('actividades:asignar'))
        self.assertContains(respuesta, reverse('indicadores:metas'))
        self.assertEqual(self.client.get(reverse('indicadores:metas')).status_code, 200)

    def test_periodos(self):
        url = reverse('indicadores:periodos')
        self.assertEqual(self.client.get(url).status_code, 403)
        self.u.rol = Rol.ADMINISTRADOR; self.u.save()
        datos = {'accion': 'crear', 'nombre': 'Nuevo', 'fecha_inicio': '2026-07-01',
                 'fecha_fin': '2026-12-31', 'abierto': 'on'}
        antes = self.estado()
        self.assertContains(self.client.post(url, datos), 'Ya hay un período abierto', status_code=400)
        self.assertEqual(self.estado(), antes)
        self.assertEqual(self.client.post(url, {'accion': 'cerrar', 'periodo': self.p.pk}).status_code, 302)
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        antes = self.estado()
        self.assertContains(self.client.post(url, {'accion': 'abrir', 'periodo': self.p.pk}),
            'Ya hay un período abierto', status_code=400)
        self.assertContains(self.client.post(url, {'accion': 'eliminar', 'periodo': self.p.pk}),
            'Acción no admitida', status_code=400)
        self.assertContains(self.client.post(url, {'accion': 'cerrar', 'periodo': 'no-numérico'}),
            'Seleccione un período válido', status_code=400)
        self.assertEqual(self.estado(), antes)
        datos['fecha_inicio'] = '2026-06-30'
        self.assertContains(self.client.post(url, datos), 'solapan', status_code=400)
        self.assertEqual(self.estado(), antes)
