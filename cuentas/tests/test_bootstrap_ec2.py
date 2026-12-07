"""Only side-effect-free public bootstrap invocations; never valid deployment args."""
from pathlib import Path
import shutil
import subprocess
from unittest import skipUnless

from django.test import SimpleTestCase


HELP = "Usage: bootstrap.sh PUBLIC_IPV4 SOURCE.tar\nOne-shot fresh dedicated Amazon Linux 2023 host; run as root.\n"


def _find_bash():
    for candidate in (Path(r"C:\Program Files\Git\bin\bash.exe"), Path(r"C:\Program Files\Git\usr\bin\bash.exe")):
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("bash")
    if found and "system32" not in found.lower() and "windowsapps" not in found.lower():
        return found
    return None


BASH_BIN = _find_bash()


@skipUnless(BASH_BIN, "bash unavailable; public shell CLI cannot run")
class BootstrapCLITests(SimpleTestCase):
    def invoke(self, *args):
        script = Path(__file__).resolve().parents[2] / "deploy/aws/bootstrap.sh"
        result = subprocess.run([BASH_BIN, script.as_posix(), *args],
                                capture_output=True, text=True, timeout=5)
        return result.returncode, result.stdout, result.stderr

    def test_help(self):
        self.assertEqual(self.invoke("--help"), (0, HELP, ""))

    def test_argument_count(self):
        for args in [(), ("1.2.3.4",), ("1", "2", "3"), ("--help", "extra")]:
            with self.subTest(args=args):
                self.assertEqual(self.invoke(*args), (2, "", "error: expected PUBLIC_IPV4 SOURCE.tar (see --help)\n"))

    def test_invalid_public_ipv4(self):
        for ip in ["999.2.3.4", "1.2.3", "01.2.3.4", "127.0.0.1", "10.0.0.1",
                   "192.168.1.1", "172.16.0.1", "0.0.0.0", "224.1.1.1",
                   "1.2.3.4;touch /tmp/sgr-invalid", "$(id)"]:
            with self.subTest(ip=ip):
                self.assertEqual(self.invoke(ip, "missing.tar"),
                                 (2, "", "error: expected a public unicast IPv4 address\n"))

    def test_missing_archive(self):
        self.assertEqual(self.invoke("8.8.8.8", "missing-bootstrap-source.tar"),
                         (2, "", "error: source must be an existing readable regular .tar archive\n"))
