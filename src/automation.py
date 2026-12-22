"""Um ciclo de leitura e decisão por reroll de item ou de dungeon."""
import threading
from time import monotonic
from tkinter import messagebox

import keyboard
import pyautogui
import win32gui

from src.readers import Reader
from src.window import is_game_title

CHANGE_LIMIT = 3  # segundos à espera do novo roll


def check_window(point):
    hwnd = win32gui.GetForegroundWindow()
    if not is_game_title(win32gui.GetWindowText(hwnd)):
        raise ValueError("Deixe a janela do VisionOT em primeiro plano.")
    if win32gui.WindowFromPoint(point) != hwnd:
        raise ValueError("O ponto de clique está fora da janela do jogo.")


class AutomationEngine:
    def __init__(self, app):
        self.app = app
        self.cancelled = threading.Event()
        self._thread = None

    def start(self, mode, reader: Reader, criteria, delay, click_delay, limit):
        if self._thread and self._thread.is_alive():
            return False
        self.cancelled.clear()
        self._thread = threading.Thread(
            target=self._run, args=(mode, reader, criteria, delay, click_delay, limit), daemon=True
        )
        self._thread.start()
        return True

    def stop(self):
        self.cancelled.set()

    def _shift_click(self, pause, point):
        keyboard.press("shift")
        try:
            if self.cancelled.wait(pause):
                return
            if tuple(pyautogui.position()) != point:
                raise ValueError("O mouse saiu do lugar. Deixe-o parado sobre o item.")
            check_window(point)
            if self.cancelled.is_set():
                return
            pyautogui.mouseDown(button="left")
            try:
                self.cancelled.wait(pause)
            finally:
                pyautogui.mouseUp(button="left")
        finally:
            keyboard.release("shift")

    def _run(self, mode, reader, criteria, delay, click_delay, limit):
        try:
            success, message = self._loop(mode, reader, criteria, delay, click_delay, limit)
        except Exception as exc:
            success, message = False, f"Automação interrompida. {exc}"
        if not self.cancelled.is_set():
            self.app.root.after(0, self._finish, success, message)

    def _finish(self, success, message):
        if self.cancelled.is_set():
            return
        self.app.stop_automation()
        self.app.log(message)
        self.app.log_to_detail(message, "success" if success else "warning")
        show = messagebox.showinfo if success else messagebox.showwarning
        show("Reroll", message)

    def _progress(self, reading, attempts, limit, found, message):
        if not self.cancelled.is_set():
            self.app.log_to_detail(" • ".join(map(str, reading.modifiers)), "info")
            self.app.log_to_detail(f"Rerolls {attempts} • {message}", "success" if found else "info")
            self.app.update_status(f"Rerolls {attempts}/{limit} • {message[:90]}")

    def _wait_change(self, reader, previous, dungeon, needs_tiers, delay):
        """Só devolve um roll novo lido duas vezes. None significa cancelado."""
        if self.cancelled.wait(delay):
            return None
        deadline = monotonic() + CHANGE_LIMIT
        while True:
            reading = reader.read()
            if self.cancelled.is_set():
                return None
            if not reading.missing:
                reading.validate(dungeon, needs_tiers)
                if reading.modifiers != previous:
                    break
            if monotonic() >= deadline:
                raise ValueError(f"O roll não mudou em {CHANGE_LIMIT} segundos. "
                                 "Confira se há recursos e se o material está selecionado.")
            if self.cancelled.wait(0.05):
                return None
        if reading.confirmed:
            return reading
        again = reader.read()
        if self.cancelled.is_set():
            return None
        if again.modifiers != reading.modifiers:
            raise ValueError("Leituras diferentes após o reroll.")
        return again

    def _loop(self, mode, reader, criteria, delay, click_delay, limit):
        dungeon = mode == "dungeon"
        needs_tiers = any(rule.tier is not None for rule in criteria.rules)
        previous = None
        target = None if dungeon else tuple(pyautogui.position())
        for attempts in range(limit + 1):
            if self.cancelled.is_set():
                break
            if previous is None:
                reading = reader.read()
            else:
                reading = self._wait_change(reader, previous, dungeon, needs_tiers, delay)
                if reading is None:
                    break
            reading.validate(dungeon, needs_tiers)
            found, message = criteria.check(reading.modifiers)
            if self.cancelled.is_set():
                break
            self.app.root.after(0, self.app.learn, mode, reading.modifiers)
            self.app.root.after(0, self._progress, reading, attempts, limit, found, message)
            if found:
                return True, f"Alvo encontrado após {attempts} reroll(s).\n{message}"
            if attempts == limit:
                return False, f"Limite de {limit} reroll(s) atingido."
            previous = reading.modifiers
            point = reading.button if dungeon else tuple(pyautogui.position())
            if point is None:
                raise ValueError("Botão Reroll Mods não confirmado.")
            if target is not None and target != point:
                raise ValueError("O botão Reroll Mods mudou de lugar." if dungeon else
                                 "O mouse saiu do lugar. Deixe-o parado sobre o item.")
            target = point
            check_window(point)
            if self.cancelled.is_set():
                break
            if dungeon:
                pyautogui.click(*point)
            else:
                self._shift_click(click_delay, point)
        return False, "Parado"
