"""Janela do VisionOT em qualquer monitor. Coordenadas sempre em pixels de tela."""
import win32gui
from PIL import ImageGrab


def is_game_title(title):
    return title.lower().startswith("visionot")


def find_game():
    found = []

    def collect(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and is_game_title(win32gui.GetWindowText(hwnd)):
            found.append(hwnd)
        return True

    win32gui.EnumWindows(collect, None)
    if not found:
        raise ValueError("Abra o VisionOT antes de continuar.")
    if len(found) > 1:
        raise ValueError("Mais de uma janela do VisionOT aberta. Deixe só uma.")
    if win32gui.IsIconic(found[0]):
        raise ValueError("A janela do VisionOT está minimizada.")
    left, top = win32gui.ClientToScreen(found[0], (0, 0))
    _, _, width, height = win32gui.GetClientRect(found[0])
    return left, top, left + width, top + height


def capture(bbox):
    return ImageGrab.grab(bbox=bbox, all_screens=True)
