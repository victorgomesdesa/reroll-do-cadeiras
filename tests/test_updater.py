"""Script que troca o executável e reabre o app."""
import os
import re
import ssl
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import Mock, patch

from src.updater import CERTIFICATE_ERROR, AutoUpdater, open_url


class Certificate(unittest.TestCase):
    MISSING = urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate"))

    def open(self, *results):
        request = urllib.request.Request("https://example.com/a")
        with patch("urllib.request.urlopen", side_effect=results) as opened, patch("subprocess.run") as run:
            try:
                return open_url(request, 5), opened, run
            except urllib.error.URLError as error:
                return error, opened, run

    def test_missing_root_is_fetched_by_windows(self):
        page = Mock()
        result, opened, run = self.open(self.MISSING, page)
        self.assertIs(page, result)
        command = run.call_args.args[0]
        self.assertTrue(command[0].lower().endswith(r"system32\curl.exe"))
        self.assertEqual("https://example.com/a", command[-1])
        self.assertNotIn("-k", command)
        contexts = [call.kwargs["context"] for call in opened.call_args_list]
        self.assertIsNot(*contexts)  # o novo contexto relê as raízes
        for context in contexts:
            self.assertEqual(ssl.CERT_REQUIRED, context.verify_mode)
            self.assertTrue(context.check_hostname)

    def test_still_refuses_a_bad_certificate(self):
        self.assertIs(self.MISSING, self.open(self.MISSING, self.MISSING)[0])

    def test_other_errors_do_not_retry(self):
        _, opened, run = self.open(urllib.error.URLError("sem rede"))
        opened.assert_called_once()
        run.assert_not_called()

    def test_clear_message(self):
        with patch("src.updater.open_url", side_effect=self.MISSING):
            self.assertEqual(CERTIFICATE_ERROR, AutoUpdater("1.2.7", "x/y").check_for_updates()["error"])


class UpdateBatch(unittest.TestCase):
    def batch(self, exe):
        return AutoUpdater("1.2.7", "x/y")._create_update_batch("C:/tmp/novo.exe", exe)

    def test_waits_for_the_real_file_name(self):
        text = self.batch("C:/Downloads/RerollDoCadeiras (1).exe")
        self.assertIn('tasklist /FI "IMAGENAME eq RerollDoCadeiras (1).exe" /FO CSV /NH', text)
        self.assertIn('find /I "RerollDoCadeiras (1).exe"', text)
        self.assertNotIn('"RerollDoCadeiras.exe"', text)

    def test_reopens_as_a_new_instance(self):
        text = self.batch("C:/app/RerollDoCadeiras.exe")
        self.assertLess(text.index("set PYINSTALLER_RESET_ENVIRONMENT=1"), text.index('start "" "C:'))

    def test_script_runs_to_the_end(self):
        for name in ("TesteReroll.exe", "TesteReroll (1).exe"):  # nomes que nunca estão em execução
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                new, exe, script = (Path(folder, n) for n in ("novo.exe", name, "update.bat"))
                new.write_text("novo")
                exe.write_text("antigo")
                text = AutoUpdater("1.2.7", "x/y")._create_update_batch(str(new), str(exe))
                text = re.sub(r"timeout /t \d+ /nobreak", "rem", text).replace('start ""', "echo REABRE")
                script.write_text(text, encoding="utf-8")
                system = os.path.join(os.environ["SystemRoot"], "System32")
                result = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, errors="replace",
                                        stdin=subprocess.DEVNULL, timeout=30, env={**os.environ, "PATH": system})
                self.assertIn("REABRE", result.stdout, result.stderr)
                self.assertEqual("novo", exe.read_text())
                self.assertFalse(new.exists())
