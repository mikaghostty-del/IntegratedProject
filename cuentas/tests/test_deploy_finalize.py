"""Public, non-mutating finalizer CLI checks."""
from pathlib import Path
import subprocess
import os
import tempfile
from django.test import SimpleTestCase
from .test_bootstrap_ec2 import BASH_BIN
from unittest import skipUnless

SCRIPT = Path(__file__).resolve().parents[2] / 'deploy/aws/secure_finalize.sh'
HELP = 'Usage: secure_finalize.sh [--plan] PUBLIC_IPV4 ACME_EMAIL\n       secure_finalize.sh --check-phpmyadmin\n       secure_finalize.sh --help\n'

@skipUnless(BASH_BIN, 'bash unavailable')
class FinalizeCLI(SimpleTestCase):
    def run_cli(self, *args):
        p = subprocess.run([BASH_BIN, SCRIPT.as_posix(), *args], capture_output=True, text=True, timeout=10)
        return p.returncode, p.stdout, p.stderr

    def run_stubbed_cli(self, folder, *args, env):
        # Git Bash prepends its own bin directories during Windows startup.
        # Prepend the stubs inside Bash so curl/sleep cannot hit real services.
        return subprocess.run(
            [BASH_BIN, '-c',
             'cd "$1"; export PATH="$PWD:$PATH"; shift; bash "$@"',
             'stubbed-cli', folder.as_posix(), SCRIPT.as_posix(), *args],
            capture_output=True, text=True, env=env, timeout=10,
        )

    def test_help(self):
        self.assertEqual(self.run_cli('--help'), (0, HELP, ''))

    def test_invalid_inputs(self):
        for args, message in [((), 'expected PUBLIC_IPV4 ACME_EMAIL (see --help)'), (('--help', 'x'), 'expected PUBLIC_IPV4 ACME_EMAIL (see --help)'), (('--plan', '127.0.0.1', 'a@b.cl'), 'expected a public unicast IPv4 address'), (('--plan', '54.83.57.24', 'bad'), 'expected a valid ACME email')]:
            with self.subTest(args=args):
                self.assertEqual(self.run_cli(*args), (2, '', 'error: ' + message + '\n'))

    def test_plan(self):
        self.assertEqual(self.run_cli('--plan', '54.83.57.24', 'contacto.sistema.sgr@gmail.com'), (0, 'Plan: 54.83.57.24; staging, TLS, renewal, phpMyAdmin (no changes).\n', ''))

    def test_diagnostic_retries_connection_without_provisioning(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            docker = folder / 'docker'
            docker.write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$CALLS"
case "$*" in
  'port sgr-phpmyadmin') echo '80/tcp -> 127.0.0.1:8080' ;;
  'port sgr-db') : ;;
  *) exit 99 ;;
esac
''', encoding='utf-8')
            curl = folder / 'curl'
            curl.write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$CURL_CALLS"
if [ ! -f "$FIRST" ]; then : > "$FIRST"; exit 7; fi
''', encoding='utf-8')
            sleep = folder / 'sleep'
            sleep.write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
            for stub in (docker, curl, sleep):
                stub.chmod(0o755)
            calls, curl_calls, first = (folder / name for name in ('calls', 'curl_calls', 'first'))
            env = dict(os.environ, PATH=tmp, CALLS=calls.as_posix(), CURL_CALLS=curl_calls.as_posix(), FIRST=first.as_posix())
            p = self.run_stubbed_cli(folder, '--check-phpmyadmin', env=env)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, 'phpMyAdmin: loopback y respuesta HTTP OK.\n', ''))
            self.assertEqual(calls.read_text().splitlines(), ['port sgr-phpmyadmin', 'port sgr-db'])
            requests = curl_calls.read_text().splitlines()
            self.assertEqual(len(requests), 2)
            self.assertTrue(all('--max-time 5' in request for request in requests))

    def test_diagnostic_rejects_exposed_ports_before_http(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            docker = folder / 'docker'
            docker.write_text('''#!/bin/sh
case "$*" in
  'port sgr-phpmyadmin') printf '%s\\n' "$PMA_PORTS" ;;
  'port sgr-db') printf '%s' "$DB_PORTS" ;;
  *) exit 99 ;;
esac
''', encoding='utf-8')
            curl = folder / 'curl'
            curl.write_text('#!/bin/sh\necho called > "$MARKER"\n', encoding='utf-8')
            for stub in (docker, curl):
                stub.chmod(0o755)
            marker = folder / 'marker'
            for pma, db, message in [('80/tcp -> 0.0.0.0:8080', '', 'puerto phpMyAdmin inesperado'), ('80/tcp -> 127.0.0.1:8080', '3306/tcp -> 0.0.0.0:3306', 'base publicada')]:
                with self.subTest(pma=pma, db=db):
                    env = dict(os.environ, PATH=tmp, MARKER=marker.as_posix(), PMA_PORTS=pma, DB_PORTS=db)
                    p = self.run_stubbed_cli(folder, '--check-phpmyadmin', env=env)
                    self.assertEqual((p.returncode, p.stdout, p.stderr), (1, '', 'error: ' + message + '; recursos conservados, no repetir a ciegas\n'))
                    self.assertFalse(marker.exists())

    def test_rejected_and_plan_never_run_host_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / 'marker'
            for name in ('docker', 'nginx', 'systemctl', 'openssl', 'curl', 'ss', 'df', 'free'):
                stub = Path(tmp) / name
                stub.write_text('#!/bin/sh\necho invoked > "$MARKER"\n', encoding='utf-8')
                stub.chmod(0o755)
            env = dict(os.environ, PATH=tmp, MARKER=marker.as_posix())
            for args in (('--plan', '54.83.57.24', 'contacto.sistema.sgr@gmail.com'), ('--plan', '127.0.0.1', 'a@b.cl'), ('--plan', '54.83.57.24', 'bad')):
                p = self.run_stubbed_cli(Path(tmp), *args, env=env)
                self.assertIn(p.returncode, (0, 2))
                self.assertFalse(marker.exists())
