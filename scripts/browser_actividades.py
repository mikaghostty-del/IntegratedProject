"""Optional real Chromium proof. Importing this module never configures Django."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import sys
import threading
import tempfile
from urllib.parse import urlsplit
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def copy_database(source, destination):
    """SQLite's consistent backup, with a strictly read-only source connection."""
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination:
        raise ValueError('Source and destination must differ')
    if not source.is_file():
        raise FileNotFoundError(source)
    if destination.exists():
        raise ValueError('Destination must be new')
    # as_uri quotes spaces, # and non-ASCII paths, including Windows drives.
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as original:
        with closing(sqlite3.connect(destination)) as copied:
            original.backup(copied)


def fingerprints(connection, tables=None):
    """In-memory hashes only: never serialize copied account/record contents."""
    if tables is None:
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    result = {}
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        rows = connection.execute(f'SELECT * FROM {quoted}').fetchall()
        result[table] = {hashlib.sha256(repr(row).encode()).hexdigest() for row in rows}
    return result


def configure(database, media):
    os.environ['DJANGO_DB_NAME'] = str(database)
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'
    os.environ['DJANGO_DEBUG'] = '1'
    os.environ['DJANGO_MAIL_MODE'] = 'console'
    sys.path.insert(0, str(ROOT))
    import django
    from django.conf import settings
    settings.MEDIA_ROOT = media
    settings.DEBUG = False  # 404 pages must not disclose debug metadata.
    settings.ALLOWED_HOSTS = ['127.0.0.1']
    django.setup()
    from django.core.management import call_command
    call_command('migrate', verbosity=0, interactive=False)


def arrange(tag):
    from cuentas.models import Usuario
    from cuentas.validadores import Rol
    from indicadores.models import Item, Periodo
    from organizacion.models import Cargo, Delegacion

    delegation = Delegacion.objects.create(nombre=f'Ficticia {tag}')
    other = Delegacion.objects.create(nombre=f'Ajena ficticia {tag}')
    cargo = Cargo.objects.create(nombre=f'Cargo ficticio {tag}')
    item = Item.objects.create(nombre=f'Imagen sintética {tag}', cargo=cargo,
                               delegacion=delegation)
    # A separate future day, disjoint from every copied period. No existing rows
    # are closed/rewritten. Periodo.save historically does not run clean(); the
    # activity form's public rule requires an open period covering its date.
    if Periodo.objects.filter(fecha_fin__gte=date(9000, 1, 1)).exists():
        raise RuntimeError('Synthetic date unavailable; refusing to change existing periods')
    period = Periodo.objects.create(nombre=f'Sintético {tag}',
                                    fecha_inicio=date(9000, 1, 1),
                                    fecha_fin=date(9000, 1, 2), abierto=True)
    actors = []
    for index, (role, place) in enumerate(((Rol.FUNCIONARIO, delegation),
                                          (Rol.DELEGADO, delegation),
                                          (Rol.DELEGADO, other))):
        email = f'fiction-{tag}-{index}@example.invalid'
        password = secrets.token_urlsafe(32)
        user = Usuario.objects.create_user(
            email, password, first_name='Persona ficticia', last_name=f'{tag}-{index}',
            rol=role, delegacion=place, cargo=cargo if index == 0 else None)
        actors.append((user, password))
    return actors, item, period


def orm_call(callback, *args, **kwargs):
    """Run eager ORM work outside Playwright's loop; close its thread's DBs.

    Callbacks must return materialized values or fully loaded model attributes,
    never lazy QuerySets or deferred relationships for the browser thread.
    """
    def invoke():
        from django.db import connections
        try:
            return callback(*args, **kwargs)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as worker:
        return worker.submit(invoke).result()


def browser_proof(origin, run, actors, item, period, headed, report):
    # Optional dependency: --help and the normal Django suite do not import it.
    from playwright.sync_api import sync_playwright, expect
    from PIL import Image
    from actividades.models import Actividad, Evidencia, Validacion

    def image(color):
        stream = io.BytesIO()
        Image.new('RGB', (32, 32), color).save(stream, 'PNG')
        return stream.getvalue()

    original_image, corrected_image = image('red'), image('blue')
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not headed)
        report['browser'] = {'name': 'chromium', 'version': browser.version}
        try:
            context = browser.new_context(service_workers='block')
            blocked = []

            def route_request(route):
                url = route.request.url
                parts = urlsplit(url)
                if (parts.scheme in ('data', 'blob') or
                        (parts.scheme == 'http' and
                         f'{parts.scheme}://{parts.netloc}' == origin)):
                    route.continue_()
                else:
                    blocked.append(parts.scheme)
                    route.abort()

            context.route('**/*', route_request)
            page = context.new_page()

            def check(name):
                report['checks'].append(name)

            def login(actor):
                context.clear_cookies()
                page.goto(origin + '/login/')
                page.locator('[name=username]').fill(actor[0].email)
                page.locator('[name=password]').fill(actor[1])
                page.get_by_role('button', name='Ingresar', exact=True).click()
                expect(page).to_have_url(origin + '/cuentas/inicio/')

            def search(code, agenda=False):
                destination = 'Agenda' if agenda else 'Mis actividades'
                page.locator('nav').get_by_role('link', name=destination, exact=True).click()
                if agenda:
                    # Explicit history selection also works after the fixture period closes.
                    selector = page.locator('form.periodo-filtro')
                    selector.locator('[name=periodo]').select_option(str(period.pk))
                    selector.get_by_role('button', name='Consultar', exact=True).click()
                page.get_by_label('Código de la actividad', exact=True).fill('  ' + code.lower() + '  ')
                page.get_by_role('button', name='Filtrar' if agenda else 'Buscar', exact=True).click()

            def submit(button, status):
                with page.expect_response(lambda response:
                        response.request.method == 'POST') as response:
                    page.get_by_role('button', name=button, exact=True).click()
                assert response.value.status == status, 'Unexpected UI POST status'

            def register(description):
                page.get_by_role('link', name='Registrar actividad', exact=True).click()
                page.locator('[name=item]').select_option(str(item.pk))
                page.locator('[name=fecha]').fill('9000-01-01')
                page.locator('[name=descripcion]').fill(description)
                page.locator('[name=ingresa_agenda]').check()
                page.locator('[name=foto]').set_input_files(
                    {'name': 'synthetic.png', 'mimeType': 'image/png', 'buffer': original_image})
                submit('Guardar', 302)
                row = page.locator('tbody tr').filter(has_text=description)
                expect(row).to_have_count(1)
                return row.locator('td').first.inner_text()

            def snapshot(evidence):
                evidence.refresh_from_db()
                return (list(Actividad.objects.filter(pk=evidence.actividad_id).values()),
                        list(Evidencia.objects.filter(pk=evidence.pk).values()),
                        list(Validacion.objects.filter(evidencia=evidence).order_by('pk').values()),
                        Path(evidence.archivo.path).read_bytes())

            login(actors[0])
            code = register('Recorrido completamente ficticio')
            search(code)
            expect(page.locator('tbody')).to_contain_text(code)
            check('real_login_menu_create_normalized_search')
            photo_path = page.get_by_role('link', name='Ver foto', exact=True).get_attribute('href')
            with page.expect_popup() as popup:
                page.get_by_role('link', name='Ver foto', exact=True).click()
            photo = popup.value
            expect(photo.locator('img')).to_be_visible()
            expect(photo.locator('img')).to_have_js_property('complete', True)
            expect(photo.locator('img')).to_have_js_property('naturalWidth', 32)
            photo.close()
            check('owner_photo_visible')
            evidence = orm_call(Evidencia.objects.get, actividad__codigo=code)
            login(actors[1])
            search(code, agenda=True)
            page.get_by_role('link', name='Revisar', exact=True).click()
            expect(page.get_by_alt_text('Foto de evidencia')).to_be_visible()
            page.locator('[name=observacion]').fill('Motivo exclusivamente ficticio')
            submit('Rechazar', 302)
            login(actors[0])
            page.get_by_role('link', name='Mis actividades', exact=True).click()
            expect(page.locator('tbody')).to_contain_text('Motivo exclusivamente ficticio')
            page.get_by_role('link', name='Corregir', exact=True).click()
            page.locator('[name=foto]').set_input_files(
                {'name': 'corrected.png', 'mimeType': 'image/png', 'buffer': corrected_image})
            submit('Reenviar', 302)
            login(actors[1])
            search(code, agenda=True)
            page.get_by_role('link', name='Revisar', exact=True).click()
            expect(page.get_by_alt_text('Foto de evidencia')).to_be_visible()
            submit('Aprobar', 302)
            page.locator('nav').get_by_role('link', name='Historial', exact=True).click()
            expect(page.locator('tbody')).to_contain_text('Rechazada')
            expect(page.locator('tbody')).to_contain_text('Aprobada')
            expect(page.locator('tbody tr')).to_have_count(2)
            page.screenshot(path=str(run / 'history.png'), full_page=True)
            approved = orm_call(snapshot, evidence)
            assert approved[1][0]['estado'] == 'aprobada'
            assert approved[3] == corrected_image
            check('reject_correct_approve_both_history_decisions')

            login(actors[2])
            search(code, agenda=True)
            expect(page.get_by_text('No hay actividades que coincidan con estos filtros.')).to_be_visible()
            expect(page.locator('tbody tr')).to_have_count(1)
            expect(page.locator('tbody tr .vacio')).to_be_visible()
            assert 'Recorrido completamente ficticio' not in page.content()
            response = page.goto(origin + photo_path)
            assert response.status == 404
            assert code not in page.content()
            assert 'Recorrido completamente ficticio' not in page.content()
            check('other_delegation_no_search_metadata_and_photo_404')

            login(actors[0])
            pending_code = register('Segunda actividad sintética')
            pending = orm_call(Evidencia.objects.get, actividad__codigo=pending_code)
            period.abierto = False
            orm_call(period.save, update_fields=['abierto'])
            login(actors[1])
            search(pending_code, agenda=True)
            page.get_by_role('link', name='Revisar', exact=True).click()
            before = orm_call(snapshot, pending)
            for button in ('Aprobar', 'Rechazar'):
                page.locator('[name=observacion]').fill('Motivo ficticio de período cerrado')
                submit(button, 409)
                expect(page.get_by_text('El período de esta actividad está cerrado.', exact=True)).to_be_visible()
                assert orm_call(snapshot, pending) == before, 'Denied decision changed persisted state'
                check('closed_period_' + button.lower() + '_409_unchanged_fields_history_bytes')
            page.screenshot(path=str(run / 'closed-period.png'), full_page=True)
            # The shared layout requests Google Fonts. Abort them, keep system
            # fallback fonts, and report only a count (never request URLs).
            report['external_requests_blocked'] = len(blocked)
            check('external_request_guard_active')
            context.close()
        finally:
            browser.close()


def execute(headed=False):
    source = ROOT / 'db_equipo_demo.sqlite3'
    # Read before creating runtime or initializing Django. Never use environment DB selection.
    before = sha256(source)
    run = ROOT / 'odd' / 'browser-runs' / uuid.uuid4().hex
    run.mkdir(parents=True, exist_ok=False)
    runtime = run / 'runtime'
    report = {'checks': [], 'source_sha256_before': before, 'success': False}
    server = thread = None
    configured = False
    exit_code = 1
    try:
        runtime.mkdir()
        temporary = runtime / 'temp'
        temporary.mkdir()
        for variable in ('TMP', 'TEMP', 'TMPDIR'):
            os.environ[variable] = str(temporary)
        tempfile.tempdir = str(temporary)
        media = runtime / 'media'
        media.mkdir()
        database = runtime / 'copy.sqlite3'
        copy_database(source, database)
        with closing(sqlite3.connect(database)) as db:
            original_rows = fingerprints(db)
        configure(database, media)
        configured = True
        actors, item, period = arrange(run.name[:10])
        from django.contrib.staticfiles.handlers import StaticFilesHandler
        from django.core.wsgi import get_wsgi_application
        from django.db import connections
        from wsgiref.simple_server import make_server, WSGIRequestHandler

        class QuietHandler(WSGIRequestHandler):
            def log_message(self, *args):
                pass  # Never log login bodies, account names or copied data.

        def application(environ, start_response):
            try:
                return handler(environ, start_response)
            finally:
                connections.close_all()

        handler = StaticFilesHandler(get_wsgi_application())
        server = make_server('127.0.0.1', 0, application, handler_class=QuietHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'odd' / 'browser-binaries'))
        browser_proof(f'http://127.0.0.1:{server.server_port}', run,
                      actors, item, period, headed, report)
        connections.close_all()
        with closing(sqlite3.connect(database)) as db:
            final_rows = fingerprints(db, original_rows)
        assert all(rows <= final_rows[table] for table, rows in original_rows.items()), \
            'Preexisting copied records changed'
        report['checks'].append('preexisting_copied_records_preserved')
        exit_code = 0
    except Exception as error:
        # Exception text/tracebacks may include SQL or account contents; retain type only.
        report['error_type'] = type(error).__name__
    finally:
        try:
            if server is not None:
                server.shutdown()
                server.server_close()
            if thread is not None:
                thread.join(timeout=10)
                if thread.is_alive():
                    raise RuntimeError('Server thread still alive')
            if configured:
                from django.db import connections
                connections.close_all()
            # Only the unique runtime created by this invocation is eligible.
            if runtime.exists():
                shutil.rmtree(runtime)
            assert not runtime.exists(), 'Runtime cleanup failed'
            report['cleanup_confirmed'] = True
        except Exception as error:
            report['cleanup_confirmed'] = False
            report['cleanup_error_type'] = type(error).__name__
            exit_code = 1
        try:
            report['source_sha256_after'] = sha256(source)
            report['source_unchanged'] = report['source_sha256_after'] == before
        except OSError:
            report['source_sha256_after'] = None
            report['source_unchanged'] = False
        if not report['source_unchanged']:
            exit_code = 1
        report['success'] = exit_code == 0
        (run / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f"{'PASS' if exit_code == 0 else 'FAIL'}: {run.relative_to(ROOT)}/report.json")
    return exit_code


def main():
    parser = argparse.ArgumentParser(description=(
        'Real Chromium UI proof using a read-only source db_equipo_demo.sqlite3 backup '
        'copy; never uses DJANGO_DB_NAME as source. Synthetic screenshots/report retained '
        'under ignored odd/browser-runs; copied DB/media/runtime removed even on failure. '
        'Default headless; no browser downloads.'))
    parser.add_argument('--headed', action='store_true', help='Show the isolated Chromium window')
    args = parser.parse_args()
    try:
        return execute(args.headed)
    except OSError as error:
        print(f'FAIL before runtime: {type(error).__name__}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
