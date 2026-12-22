"""Script que troca o executável e reabre o app."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.updater import AutoUpdater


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
