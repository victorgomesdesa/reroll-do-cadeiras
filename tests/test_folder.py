"""Mudança do app para a pasta própria, com arquivos de verdade em pastas temporárias."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import folder
from src.config import CONFIG_NAME, PRESETS_NAME


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.old, self.new = self.base / "Downloads", self.base / folder.FOLDER
        self.old.mkdir()
        self.exe = self.old / "RerollDoCadeiras (1).exe"
        self.exe.write_bytes(b"app novo")
        (self.old / CONFIG_NAME).write_text("config", encoding="utf8")
        (self.old / PRESETS_NAME).write_text("presets", encoding="utf8")
        (self.old / "foto.png").write_text("da pessoa")
        self.started = []

    def move(self, start=None):
        folder.move(str(self.new), str(self.exe), start or (lambda *a: self.started.append(a)))

    def names(self, path):
        return sorted(p.name for p in path.iterdir())

    def app(self, exe):
        return (patch.object(folder.sys, "frozen", True, create=True), patch.object(folder.sys, "executable", str(exe)))

    def test_moves_everything_and_touches_nothing_else(self):
        self.move()
        self.assertEqual(sorted([folder.EXE, CONFIG_NAME, PRESETS_NAME]), self.names(self.new))
        self.assertEqual("presets", (self.new / PRESETS_NAME).read_text(encoding="utf8"))
        self.assertEqual([(str(self.new / folder.EXE), str(self.exe))], self.started)
        self.assertTrue(self.exe.exists(), "o original só sai depois que o app novo abre")
        folder.remove_originals(folder.originals(str(self.exe), str(self.new / folder.EXE)), 1)
        self.assertEqual(["foto.png"], self.names(self.old))

    def test_original_different_from_the_copy_is_kept(self):
        self.move()
        (self.old / PRESETS_NAME).write_text("mudou depois", encoding="utf8")
        folder.remove_originals(folder.originals(str(self.exe), str(self.new / folder.EXE)), 1)
        self.assertEqual(["foto.png", PRESETS_NAME], self.names(self.old))

    def test_current_files_win_and_previous_are_kept(self):
        self.new.mkdir()
        (self.new / PRESETS_NAME).write_text("antigos", encoding="utf8")
        (self.new / folder.EXE).write_bytes(b"app velho")
        self.move()
        self.assertEqual("presets", (self.new / PRESETS_NAME).read_text(encoding="utf8"))
        kept = [p for p in self.new.glob("*-anterior-*")]
        self.assertEqual(["antigos"], [p.read_text(encoding="utf8") for p in kept])

    def test_new_download_keeps_the_presets_already_in_the_folder(self):
        for name in (CONFIG_NAME, PRESETS_NAME):
            (self.old / name).unlink()
        self.new.mkdir()
        (self.new / PRESETS_NAME).write_text("da pasta", encoding="utf8")
        self.move()
        self.assertEqual("da pasta", (self.new / PRESETS_NAME).read_text(encoding="utf8"))
        self.assertEqual(b"app novo", (self.new / folder.EXE).read_bytes())

    def blocked(self, *_):
        error = OSError("bloqueado")
        error.winerror = 4551
        raise error

    def test_blocked_by_windows_undoes_everything(self):
        with self.assertRaisesRegex(folder.FolderError, "bloqueou"):
            self.move(self.blocked)
        self.assertFalse(self.new.exists())
        self.assertEqual(4, len(self.names(self.old)))
        self.new.mkdir()
        (self.new / PRESETS_NAME).write_text("antigos", encoding="utf8")
        with self.assertRaises(folder.FolderError):
            self.move(self.blocked)
        self.assertEqual([PRESETS_NAME], self.names(self.new))
        self.assertEqual("antigos", (self.new / PRESETS_NAME).read_text(encoding="utf8"))

    def test_folder_without_permission(self):
        with patch.object(folder.os, "makedirs", side_effect=PermissionError()):
            with self.assertRaisesRegex(folder.FolderError, "Escolha outra"):
                self.move()

    def test_same_folder(self):
        with self.assertRaisesRegex(folder.FolderError, "já está"):
            folder.move(str(self.old), str(self.exe), self.blocked)
        self.assertTrue(self.exe.exists())

    def test_never_loose_in_a_general_folder(self):
        self.assertEqual("C:\\" + folder.FOLDER, folder.target("C:/"))
        self.assertEqual(rf"D:\Jogos\{folder.FOLDER}", folder.target("D:/Jogos"))
        self.assertEqual(rf"D:\{folder.FOLDER}", folder.target(f"D:/{folder.FOLDER}"))

    def test_asks_only_once(self):
        for exe, config, asks in ((self.exe, {}, True), (self.exe, {"folder_chosen": True}, False),
                                  (self.new / folder.EXE, {}, False)):
            a, b = self.app(exe)
            with self.subTest(exe=exe, config=config), a, b:
                self.assertEqual(asks, folder.needs_choice(config))
        self.assertFalse(folder.needs_choice({}), "pelo código-fonte não pergunta")

    def test_recovers_files_from_the_folder_it_was_opened_in(self):
        self.new.mkdir()
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        a, b = self.app(self.new / folder.EXE)
        with a, b:
            os.chdir(self.old)
            folder.recover_from_cwd()
            os.chdir(before)
        self.assertEqual([CONFIG_NAME, PRESETS_NAME], self.names(self.new))

    def test_started_app_does_not_inherit_the_temporary_folder(self):
        with patch.dict(os.environ, {"_MEIPASS2": "x", "_PYI_APPLICATION_HOME_DIR": "x"}), \
                patch.object(folder.subprocess, "Popen") as popen:
            folder._start(str(self.new / folder.EXE), str(self.exe))
        env = popen.call_args.kwargs["env"]
        self.assertFalse([k for k in env if k.startswith(("_MEI", "_PYI"))])
        self.assertEqual(str(self.new), popen.call_args.kwargs["cwd"])

    def test_shortcuts(self):
        try:
            from win32com.client import Dispatch
            shell = Dispatch("WScript.Shell")
        except Exception as e:
            raise unittest.SkipTest(str(e))
        self.move()
        desktop, bar = self.base / "Desktop", self.base / "TaskBar"
        desktop.mkdir(), bar.mkdir()
        other = self.base / "outro.exe"
        other.write_bytes(b"")

        def link(path, target):
            item = shell.CreateShortcut(str(path))
            item.TargetPath = str(target)
            item.Save()

        def goes_to(path):
            return shell.CreateShortcut(str(path)).TargetPath
        link(bar / "App.lnk", self.exe)
        link(desktop / "Outro.lnk", other)
        new = str(self.new / folder.EXE)
        folder.fix_shortcuts(str(self.exe), new, shell, [str(desktop), str(bar)])
        self.assertTrue(folder.same(new, goes_to(bar / "App.lnk")))
        self.assertTrue(folder.same(str(other), goes_to(desktop / "Outro.lnk")))
        self.assertTrue(folder.same(new, goes_to(desktop / f"{folder.FOLDER}.lnk")))
        folder.fix_shortcuts(str(self.exe), new, shell, [str(desktop), str(bar)])
        self.assertEqual(2, len(self.names(desktop)))


if __name__ == "__main__":
    unittest.main()
