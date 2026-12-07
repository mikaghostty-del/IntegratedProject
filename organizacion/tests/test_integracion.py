"""Integration contract exercised through HTTP and isolated migrations."""
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class OrganizacionIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre='Norte')
        cls.cargo = Cargo.objects.create(nombre='Analista')
        cls.admin = get_user_model().objects.create_user(
            email='admin@example.com', password='Prueba!Segura-73',
            first_name='Ana', last_name='Pérez', rol=Rol.ADMINISTRADOR,
        )

    def routes(self):
        for prefix, obj in [('delegacion', self.delegacion), ('cargo', self.cargo)]:
            for action in ['list', 'create', 'update', 'delete', 'activar']:
                kwargs = {'pk': obj.pk} if action in ['update', 'delete', 'activar'] else {}
                yield prefix, action, reverse(f'organizacion:{prefix}_{action}', kwargs=kwargs)

    def snapshot(self):
        return (list(Delegacion.objects.values()), list(Cargo.objects.values()),
                list(get_user_model().objects.values()))

    def test_all_routes_reject_anonymous_without_changes(self):
        before = self.snapshot()
        for _, _, url in self.routes():
            for method in ['get', 'post']:
                with self.subTest(url=url, method=method):
                    response = getattr(self.client, method)(url, {'nombre': 'Intrusión'})
                    self.assertEqual(response.status_code, 302)
                    self.assertIn('/login/', response.url)
                    self.assertEqual(self.snapshot(), before)

    def test_all_routes_reject_other_roles_and_inactive_admin(self):
        for role, active in [(Rol.COORDINADOR, True), (Rol.DELEGADO, True),
                             (Rol.FUNCIONARIO, True), (Rol.ADMINISTRADOR, False)]:
            user = get_user_model().objects.create_user(
                email=f'{role.lower()}{active}@example.com', password='Prueba!Segura-73',
                first_name='Luis', last_name='Pérez', rol=role,
                delegacion=self.delegacion, cargo=self.cargo, is_active=active,
            )
            self.client.force_login(user)
            before = self.snapshot()
            for prefix, _, url in self.routes():
                if role == Rol.COORDINADOR and prefix == 'delegacion':
                    continue  # Autorización nueva cubierta por test_gestion_coordinador.
                for method in ['get', 'post']:
                    with self.subTest(role=role, active=active, url=url, method=method):
                        response = getattr(self.client, method)(url, {'nombre': 'Intrusión'})
                        self.assertEqual(response.status_code, 403 if active else 302)
                        self.assertEqual(self.snapshot(), before)
            self.client.logout()

    def test_admin_can_render_forms_and_lists_but_state_changes_require_post(self):
        self.client.force_login(self.admin)
        before = self.snapshot()
        for _, action, url in self.routes():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code,
                                 405 if action in ['delete', 'activar'] else 200)
        self.assertEqual(self.snapshot(), before)

    def test_csrf_rejects_missing_and_invalid_tokens_without_changes(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        client.get(reverse('organizacion:delegacion_create'))
        for _, _, url in self.routes():
            for token in [None, 'invalid-token']:
                with self.subTest(url=url, token=token):
                    before = self.snapshot()
                    data = {'nombre': 'Rejected', 'activa': 'on', 'activo': 'on'}
                    if token is not None:
                        data['csrfmiddlewaretoken'] = token
                    response = client.post(url, data)
                    self.assertEqual(response.status_code, 403)
                    self.assertEqual(self.snapshot(), before)

    def test_csrf_state_changes_preserve_assigned_users_and_catalogs(self):
        worker = get_user_model().objects.create_user(
            email='worker@example.com', password='Prueba!Segura-73',
            first_name='Luis', last_name='Pérez', rol=Rol.FUNCIONARIO,
            delegacion=self.delegacion, cargo=self.cargo,
        )
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        users_before = list(get_user_model().objects.order_by('pk').values())
        for prefix, obj, state in [('delegacion', self.delegacion, 'activa'),
                                    ('cargo', self.cargo, 'activo')]:
            page = client.get(reverse(f'organizacion:{prefix}_update',
                                      kwargs={'pk': obj.pk}))
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, 'csrfmiddlewaretoken')
            token = client.cookies['csrftoken'].value
            for action, expected in [('delete', False), ('activar', True)]:
                with self.subTest(prefix=prefix, action=action):
                    before = self.snapshot()
                    response = client.post(
                        reverse(f'organizacion:{prefix}_{action}', kwargs={'pk': obj.pk}),
                        {'csrfmiddlewaretoken': token},
                    )
                    self.assertRedirects(response, reverse(f'organizacion:{prefix}_list'))
                    obj.refresh_from_db()
                    self.assertEqual(getattr(obj, state), expected)
                    # Only the targeted catalog's state may change, never IDs,
                    # names, descriptions, other rows, or account/session fields.
                    expected_snapshot = before
                    rows = expected_snapshot[0 if prefix == 'delegacion' else 1]
                    next(row for row in rows if row['id'] == obj.pk)[state] = expected
                    self.assertEqual(self.snapshot(), expected_snapshot)
                    self.assertEqual(list(get_user_model().objects.order_by('pk').values()),
                                     users_before)
                    worker.refresh_from_db()
                    self.assertEqual((worker.delegacion_id, worker.cargo_id, worker.is_active),
                                     (self.delegacion.pk, self.cargo.pk, True))

    def test_admin_crud_preserves_names_duplicates_and_references(self):
        self.client.force_login(self.admin)
        for prefix, model, state in [('delegacion', Delegacion, 'activa'),
                                     ('cargo', Cargo, 'activo')]:
            with self.subTest(model=prefix):
                url = reverse(f'organizacion:{prefix}_create')
                for _ in range(2):
                    response = self.client.post(url, {'nombre': '  ' + 'N' * 150 + '  ',
                                                      state: 'on', 'descripcion': 'Detalle'})
                    self.assertRedirects(response, reverse(f'organizacion:{prefix}_list'))
                self.assertEqual(model.objects.filter(nombre='N' * 150).count(), 2)
                obj = model.objects.filter(nombre='N' * 150).first()
                response = self.client.post(reverse(f'organizacion:{prefix}_update',
                                                    kwargs={'pk': obj.pk}),
                                            {'nombre': '  Editado  ', 'descripcion': 'Nuevo'})
                self.assertEqual(response.status_code, 302)
                obj.refresh_from_db()
                self.assertEqual(obj.nombre, 'Editado')
                for action, expected in [('delete', False), ('activar', True)]:
                    response = self.client.post(reverse(f'organizacion:{prefix}_{action}',
                                                        kwargs={'pk': obj.pk}))
                    self.assertEqual(response.status_code, 302)
                    obj.refresh_from_db()
                    self.assertEqual(getattr(obj, state), expected)
                before = self.snapshot()
                response = self.client.post(url, {'nombre': ' ', state: 'on'})
                self.assertEqual(response.status_code, 200)
                self.assertIn('nombre', response.context['form'].errors)
                self.assertEqual(self.snapshot(), before)


class OrganizationMigrationTests(TransactionTestCase):
    def test_incremental_migration_preserves_existing_catalogs_and_user_references(self):
        executor = MigrationExecutor(connection)
        leaves = executor.loader.graph.leaf_nodes()
        old = [('organizacion', '0001_initial')]
        new = [('organizacion', '0002_campos_mantenimiento')]
        try:
            executor.migrate(old)
            apps = executor.loader.project_state(old + [('cuentas', '0003_renombrar_superadmin_administrador')]).apps
            delegation = apps.get_model('organizacion', 'Delegacion')
            cargo = apps.get_model('organizacion', 'Cargo')
            first = delegation.objects.create(nombre='N' * 150)
            delegation.objects.create(nombre='N' * 150)
            job = cargo.objects.create(nombre='Analista')
            user = apps.get_model('cuentas', 'Usuario').objects.create(
                email='migration@example.com', first_name='Ana', last_name='Pérez',
                rol='Funcionario', delegacion_id=first.pk, cargo_id=job.pk,
            )
            executor = MigrationExecutor(connection)
            executor.migrate(new)
            current = executor.loader.project_state(new + [('cuentas', '0003_renombrar_superadmin_administrador')]).apps
            self.assertEqual(current.get_model('organizacion', 'Delegacion').objects.filter(nombre='N' * 150).count(), 2)
            self.assertTrue(current.get_model('organizacion', 'Delegacion').objects.get(pk=first.pk).activa)
            stored = current.get_model('organizacion', 'Cargo').objects.get(pk=job.pk)
            self.assertTrue(stored.activo)
            self.assertEqual(stored.descripcion, '')
            stored_user = current.get_model('cuentas', 'Usuario').objects.get(pk=user.pk)
            self.assertEqual((stored_user.delegacion_id, stored_user.cargo_id), (first.pk, job.pk))
        finally:
            MigrationExecutor(connection).migrate(leaves)
