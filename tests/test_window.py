"""Localização da janela do jogo, sem janelas reais."""
import unittest
from unittest.mock import patch

from src import window


class Window(unittest.TestCase):
    def setUp(self):
        self.gui = patch.object(window, "win32gui").start()
        self.addCleanup(patch.stopall)
        self.windows = {7: "VisionOT - Alguem"}
        self.gui.EnumWindows.side_effect = lambda callback, extra: [callback(h, extra) for h in self.windows]
        self.gui.GetWindowText.side_effect = self.windows.get
        self.gui.IsWindowVisible.return_value = True
        self.gui.IsIconic.return_value = False
        self.gui.GetClientRect.return_value = (0, 0, 1920, 1080)
        self.gui.ClientToScreen.return_value = (-1920, 0)

    def test_negative_monitor(self):
        self.assertEqual((-1920, 0, 0, 1080), window.find_game())
        with patch.object(window, "ImageGrab") as grab:
            window.capture((-1920, 0, 0, 1080))
            grab.grab.assert_called_once_with(bbox=(-1920, 0, 0, 1080), all_screens=True)

    def test_missing_minimized_or_duplicate(self):
        self.gui.IsIconic.return_value = True
        with self.assertRaisesRegex(ValueError, "minimizada"):
            window.find_game()
        self.gui.IsIconic.return_value = False
        self.windows[8] = "visionot"
        with self.assertRaisesRegex(ValueError, "Mais de uma"):
            window.find_game()
        self.windows.clear()
        with self.assertRaisesRegex(ValueError, "Abra o VisionOT"):
            window.find_game()
