"""Um ciclo de leitura e decisão por reroll de item ou de dungeon."""
import threading
from time import monotonic

import keyboard
import pyautogui
import win32gui

from src.readers import Reader
from src.window import is_game_title

CHANGE_LIMIT = 3  # segundos à espera do novo roll
SAME_LIMIT = 5  # rolls seguidos com o item igual: menos que isso pode ser sorteio repetido
SAME_LIMIT_VALUES = 15  # implícitos e item único, sem tiers: só o valor rola, e há poucos valores para sortear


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
        self.app.finish(success, message)

    def _progress(self, mode, reading, criteria, attempts, limit, found, message):
        if not self.cancelled.is_set():
            self.app.log_to_detail(" • ".join(map(str, reading.rows)), "info")
            self.app.log_to_detail(f"Rerolls {attempts} • {message}", "success" if found else "info")
            self.app.show_progress(mode, reading.rows, criteria, attempts, limit)

    def _display_item(self, mode, reading, criteria, attempts, limit, found, message):
        """Espera o Tk desenhar os valores antes de liberar outro clique."""
        drawn = threading.Event()
        errors = []

        def display():
            try:
                self._progress(mode, reading, criteria, attempts, limit, found, message)
                self.app.root.after_idle(drawn.set)
            except Exception as exc:
                errors.append(exc)
                drawn.set()

        self.app.root.after(0, display)
        while not drawn.wait(0.05):
            if self.cancelled.is_set():
                return False
        if errors:
            raise errors[0]
        return not self.cancelled.is_set()

    def _wait_change(self, reader, previous, dungeon, needs_tiers, delay):
        """Só devolve um roll novo lido duas vezes seguidas. None significa cancelado.

        O item pode sair igual: se nada mudou até o prazo, devolve a mesma leitura. Na dungeon, com seis mods,
        e no JSON, que pode ter parado de ser gravado, isso é tratado como erro.
        """
        if self.cancelled.wait(delay):
            return None
        deadline = monotonic() + CHANGE_LIMIT
        seen = None
        while True:
            reading = reader.read()
            if self.cancelled.is_set():
                return None
            # Uma leitura ruim logo após o clique pode ser o jogo redesenhando o item: lê de novo até o prazo.
            retry = reading.problem and monotonic() < deadline
            if not reading.missing and not retry:
                reading.validate(dungeon, needs_tiers)
                if reading.rows != previous:
                    if reading.confirmed or reading.rows == seen:
                        return reading
                    # Confere na hora. Se vier diferente, o jogo ainda estava redesenhando o item.
                    differs, seen = seen is not None, reading.rows
                    if differs and monotonic() >= deadline:
                        raise ValueError("Leituras diferentes após o reroll.")
                    continue
            seen = None
            if monotonic() >= deadline:
                if not (reading.missing or reading.confirmed or dungeon):
                    return reading
                raise ValueError(f"O roll não mudou em {CHANGE_LIMIT} segundos. "
                                 "Confira se há recursos e se o material está selecionado.")
            if self.cancelled.wait(0.05):
                return None

    def _loop(self, mode, reader, criteria, delay, click_delay, limit):
        dungeon = mode == "dungeon"
        needs_tiers = any(rule.tier is not None for rule in criteria.rules)
        previous, same = None, 0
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
            same = same + 1 if reading.rows == previous else 0
            same_limit = SAME_LIMIT if any(attr.tier is not None for attr in reading.rows) else SAME_LIMIT_VALUES
            if same == same_limit:
                rolled, other = "implícitos", "modificadores, use a aba Modificadores"
                if not reading.implicit:
                    rolled, other = "modificadores", "implícitos, use a aba Implícitos"
                raise ValueError(f"Os {rolled} continuaram iguais em {same_limit} rolls seguidos. Confira se há "
                                 f"recursos e se o material está selecionado. Se ele rola {other}.")
            found, message = criteria.check(reading.rows)
            if self.cancelled.is_set():
                break
            self.app.root.after(0, self.app.learn, mode, reading.rows)
            if dungeon:
                self.app.root.after(0, self._progress, mode, reading, criteria, attempts, limit, found, message)
            elif not self._display_item(mode, reading, criteria, attempts, limit, found, message):
                break
            if found:
                return True, f"Alvo encontrado após {attempts} reroll(s)."
            if attempts == limit:
                return False, f"Limite de {limit} reroll(s) atingido."
            previous = reading.rows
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
