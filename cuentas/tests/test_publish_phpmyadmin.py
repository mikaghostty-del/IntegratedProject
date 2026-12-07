"""Public CLI contract; host commands are doubled and never provision resources."""
from pathlib import Path
import os
import subprocess
import tempfile
from unittest import skipUnless

from django.test import SimpleTestCase
from .test_bootstrap_ec2 import BASH_BIN

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'deploy/aws/publish_phpmyadmin.sh'


@skipUnless(BASH_BIN, 'bash unavailable')
class PublishCLI(SimpleTestCase):
    def invoke(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            marker = folder / 'calls'
            identity = folder / 'id'
            identity.write_text('#!/bin/sh\nprintf "1000\\n"\n', encoding='utf-8')
            identity.chmod(0o755)
            for name in ('docker', 'nginx', 'systemctl', 'openssl', 'curl', 'sleep'):
                stub = folder / name
                stub.write_text('#!/bin/sh\necho invoked >> "$MARKER"\nexit 99\n', encoding='utf-8')
                stub.chmod(0o755)
            p = subprocess.run([BASH_BIN, '-c', 'cd "$1"; export PATH="$PWD:$PATH"; shift; bash "$@"',
                                'stubbed-cli', folder.as_posix(), SCRIPT.as_posix(), *args],
                               capture_output=True, text=True, timeout=5,
                               env=dict(os.environ, MARKER=marker.as_posix()))
            return p.returncode, p.stdout, p.stderr, marker.exists()

    def test_help_is_side_effect_free(self):
        code, out, err, called = self.invoke('--help')
        self.assertEqual((code, err, called), (0, '', False))
        self.assertIn('publish_phpmyadmin.sh [--plan] PUBLIC_IPV4', out)

    def test_plan_is_side_effect_free(self):
        self.assertEqual(self.invoke('--plan', '54.83.57.24'),
                         (0, 'Plan: https://54.83.57.24/phpmyadmin/ (no changes).\n', '', False))

    def test_render_policy_without_host_calls(self):
        code, out, err, called = self.invoke('--render-config', '54.83.57.24')
        self.assertEqual((code, err, called), (0, '', False))
        for text in ('location = /phpmyadmin', 'location ^~ /phpmyadmin/',
                     'auth_basic_user_file /etc/nginx/sgr-phpmyadmin.htpasswd;',
                     'proxy_set_header Authorization "";',
                     'proxy_cookie_path ~^/$ /phpmyadmin/;',
                     "'allow sgr_viewer from all'", "['AllowRoot'] = false",
                     "['AllowNoPassword'] = false", "['AllowArbitraryServer'] = false"):
            self.assertIn(text, out)

    def test_apply_preflight_rejects_without_mutation(self):
        code, out, err, called = self.invoke('54.83.57.24')
        self.assertNotEqual(code, 0)
        self.assertEqual(out, '')
        self.assertFalse(called)

    def test_rejected_inputs_have_exact_errors(self):
        cases = [
            ((), 'expected PUBLIC_IPV4 (see --help)'),
            (('--plan', '127.0.0.1'), 'expected a public unicast IPv4 address'),
            (('--render-config', '01.2.3.4'), 'expected a public unicast IPv4 address'),
        ]
        for args, message in cases:
            with self.subTest(args=args):
                self.assertEqual(self.invoke(*args), (2, '', f'error: {message}\n', False))

    def test_rejected_arguments_never_touch_host_commands(self):
        for args in ((), ('--help', 'extra'), ('--plan', '127.0.0.1'),
                     ('--plan', '1.2.3.999'), ('--plan', '01.2.3.4')):
            with self.subTest(args=args):
                code, out, err, called = self.invoke(*args)
                self.assertEqual((code, out, called), (2, '', False))
                self.assertTrue(err.startswith('error: '))
