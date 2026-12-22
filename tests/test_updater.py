"""Script que troca o executável e reabre o app."""
import unittest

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
