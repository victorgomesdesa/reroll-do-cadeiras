"""Painel pequeno por cima do jogo. Nunca recebe o foco, para não interromper os cliques."""
import tkinter as tk

import customtkinter as ctk

from src.config import THEME
from src.ui.components import CHECK, CROSS, button, icon_font, label, with_key

MARGIN = 16
MAX_ROWS = 8


def inside(point, left, top, size):
    return left <= point[0] < left + size[0] and top <= point[1] < top + size[1]


def panel_position(area, size, mouse, saved=None):
    """Lugar escolhido pelo jogador ou o canto da área mais distante do mouse."""
    if saved and not inside(mouse, *saved, size):
        return tuple(saved)
    left, top, right, bottom = area
    corners = [(x, y) for x in (left + MARGIN, max(left, right - size[0] - MARGIN))
               for y in (top + MARGIN, max(top, bottom - size[1] - MARGIN))]
    return max(corners, key=lambda c: (c[0] + size[0] / 2 - mouse[0]) ** 2 + (c[1] + size[1] / 2 - mouse[1]) ** 2)


class Panel(tk.Toplevel):
    COLORS = {"ok": 'ok', "warning": 'warning', "": 'text'}

    def __init__(self, root, area, on_stop, on_open, on_move):
        """area devolve o retângulo da tela onde o painel pode ficar."""
        super().__init__(root)
        self.withdraw()
        self.overrideredirect(True)  # sem moldura, o Windows não passa o foco ao mostrar
        self.attributes("-topmost", True)
        self.area, self.on_move = area, on_move
        self.saved = None
        self.visible = False
        self.grab_point = None

        box = ctk.CTkFrame(self, fg_color=THEME['window'], border_color=THEME['line'], border_width=1, corner_radius=0)
        box.pack(fill="both", expand=True)
        bar = ctk.CTkFrame(box, fg_color=THEME['side'], corner_radius=0)
        bar.pack(fill="x", padx=1, pady=1)
        name = label(bar, "Reroll do Cadeiras", 12, color='muted')
        name.pack(side="left", padx=12, pady=3)
        for widget in (bar, name):
            widget.bind("<Button-1>", self._grab)
            widget.bind("<B1-Motion>", self._drag)
            widget.bind("<ButtonRelease-1>", self._drop)
        head = ctk.CTkFrame(box, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(10, 0))
        self.title_label = label(head, "", 15, bold=True)
        self.title_label.pack(side="left")
        self.count_label = label(head, "", color='muted')
        self.count_label.pack(side="right")
        self.bar = ctk.CTkProgressBar(box, width=290, height=5, fg_color=THEME['button'], progress_color=THEME['accent'])
        self.bar.pack(fill="x", padx=14, pady=(8, 6))
        self.rows = ctk.CTkFrame(box, fg_color="transparent")
        self.rows.pack(fill="x", padx=14)
        self.row_labels = []
        self.row_count = None
        self.note = label(box, "", color='text', wraplength=290, justify="left", anchor="w")
        self.buttons = ctk.CTkFrame(box, fg_color="transparent")
        self.buttons.pack(fill="x", padx=14, pady=(10, 14))
        self.stop_button = button(self.buttons, "Parar", on_stop, height=38, fg_color=THEME['stop'],
                                  hover_color=THEME['stop_hover'], text_color="white")
        self.open_button = button(self.buttons, "Abrir janela", on_open, width=140)
        self.close_button = button(self.buttons, "Fechar", self.hide, width=140)

    # O CustomTkinter chama estes dois em toda janela que muda para um monitor de outra escala.
    def block_update_dimensions_event(self):
        pass

    def unblock_update_dimensions_event(self):
        pass

    def start(self, limit, stop_key):
        self.stop_button.configure(text=with_key("Parar", stop_key))
        self._fill("Lendo", "", [], "", running=True)
        self.count_label.configure(text=f"0 de {limit}")
        self.bar.set(0)
        self._show()

    def progress(self, attempts, limit, rows, note=""):
        self._fill("Rolando", "", rows, note, running=True)
        self.count_label.configure(text=f"{attempts} de {limit}")
        self.bar.set(attempts / limit)
        if not self.visible:
            self._show()

    def finish(self, title, kind, note, keep_rows=True):
        """Mantém o contador e os alvos da última leitura e mostra o motivo."""
        self._fill(title, kind, None if keep_rows else [], note, running=False)
        self._show()

    def message(self, title, kind, rows, note):
        self.count_label.configure(text="")
        self.bar.set(0)
        self._fill(title, kind, rows, note, running=False)
        self._show()

    def hide(self):
        self.visible = False
        self.withdraw()

    def _fill(self, title, kind, rows, note, running):
        self.title_label.configure(text=title, text_color=THEME[self.COLORS[kind]])
        if rows is not None and len(rows) != self.row_count:
            self.row_count = len(rows)
            self.row_labels.clear()
            for child in self.rows.winfo_children():
                child.destroy()
            for _ in rows[:MAX_ROWS]:
                row = ctk.CTkFrame(self.rows, fg_color="transparent")
                row.pack(fill="x")
                name_label = label(row, "", anchor="w")
                name_label.pack(side="left")
                mark_label = ctk.CTkLabel(row, text="", width=22, font=icon_font(12))
                mark_label.pack(side="right")
                value_label = label(row, "")
                value_label.pack(side="right", padx=6)
                self.row_labels.append((name_label, value_label, mark_label))
            if len(rows) > MAX_ROWS:
                label(self.rows, f"e mais {len(rows) - MAX_ROWS}", 12, color='muted', anchor="w").pack(fill="x")
            if not rows:  # um quadro vazio manteria a altura anterior
                ctk.CTkFrame(self.rows, height=1, fg_color="transparent").pack()
        if rows is not None:
            for labels, (name, value, state) in zip(self.row_labels, rows):
                name_label, value_label, mark_label = labels
                mark, color = {"ok": (CHECK, 'ok'), "bad": (CROSS, 'bad')}.get(state, ("", 'muted'))
                name_label.configure(text=name)
                value_label.configure(text=value)
                mark_label.configure(text=mark, text_color=THEME[color])
        self.note.configure(text=note)
        if note:
            self.note.pack(fill="x", padx=14, pady=(4, 0), before=self.buttons)
        else:
            self.note.pack_forget()
        for widget in (self.stop_button, self.open_button, self.close_button):
            widget.pack_forget()
        if running:
            self.stop_button.pack(fill="x")
        else:
            self.open_button.pack(side="left", fill="x", expand=True, padx=(0, 8))
            self.close_button.pack(side="left", fill="x", expand=True)

    def _show(self):
        self.update_idletasks()
        size = self.winfo_reqwidth(), self.winfo_reqheight()
        x, y = panel_position(self.area(), size, self.winfo_pointerxy(), self.saved)
        self.geometry(f"+{x}+{y}")
        if not self.visible:
            self.visible = True
            self.deiconify()
        self.attributes("-topmost", True)

    def _grab(self, event):
        self.grab_point = event.x_root - self.winfo_x(), event.y_root - self.winfo_y()

    def _drag(self, event):
        self.saved = event.x_root - self.grab_point[0], event.y_root - self.grab_point[1]
        self.geometry(f"+{self.saved[0]}+{self.saved[1]}")

    def _drop(self, _):
        if self.saved:
            self.on_move()
