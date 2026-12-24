"""Menu lateral: ícones coloridos e relevo na opção sob o mouse."""
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageChops, ImageFilter, ImageTk

from src.config import THEME, UI_CONFIG
from src.ui.icons import SMOOTH, box, gradient, tile

ROW, GAP, SIDE, TOP, BOTTOM = 42, 4, 10, 4, 9  # altura da opção, espaço entre elas e margens; a sombra usa a de baixo

# Relevo, no tema claro e no escuro: fundo de cima e de baixo, borda, luz no topo e força da sombra
RAISED = (("#f8fbff", "#dbe7f6", "#96b4dd", "#ffffff", 50), ("#253246", "#1a2431", "#3c5c84", "#354154", 150))


class Menu(ctk.CTkBaseClass):
    """Opções do menu. items são pares (nome, texto) e command recebe o nome clicado."""

    def __init__(self, parent, items, command):
        super().__init__(parent, width=190, height=TOP + len(items) * (ROW + GAP) - GAP + BOTTOM,
                         bg_color=THEME['side'])
        self.items, self.command = items, command
        self.selected = self.hovered = None
        self.pictures = {}
        self.pack_propagate(False)  # senão a tela de desenho, maior por padrão, muda o tamanho do menu
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Motion>", lambda event: self.hover(self.item_at(event.x, event.y)))
        self.canvas.bind("<Leave>", lambda _: self.hover(None))
        self.canvas.bind("<Button-1>", self._click)
        self._draw()

    def select(self, name):
        self.selected = name
        self._draw()

    def hover(self, name):
        if name != self.hovered:
            self.hovered = name
            self.canvas.configure(cursor="hand2" if name else "")
            self._draw()

    def item_at(self, x, y):
        scale = self._get_widget_scaling()
        x, y = x / scale, y / scale - TOP
        index, inside = int(y // (ROW + GAP)), y % (ROW + GAP) < ROW
        if inside and 0 <= index < len(self.items) and SIDE <= x < self._desired_width - SIDE:
            return self.items[index][0]
        return None

    def _click(self, event):
        name = self.item_at(event.x, event.y)
        if name:
            self.command(name)

    def _lift(self, name):
        """A opção sob o mouse sobe 1 pixel. A selecionada fica como está."""
        return int(name == self.hovered and name != self.selected)

    def _set_scaling(self, *args, **kwargs):
        super()._set_scaling(*args, **kwargs)
        self.pictures.clear()
        self._draw()

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        if not hasattr(self, "canvas"):
            return
        scale = self._get_widget_scaling()
        key = self._get_appearance_mode(), self.selected, self.hovered
        if key not in self.pictures:
            self.pictures[key] = ImageTk.PhotoImage(self._render(scale), master=self.canvas)
        self.canvas.configure(bg=self._apply_appearance_mode(THEME['side']))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.pictures[key], anchor="nw")
        for index, (name, text) in enumerate(self.items):
            lit = name in (self.selected, self.hovered)
            self.canvas.create_text(
                round((SIDE + 49) * scale), round((TOP + index * (ROW + GAP) + ROW / 2 - self._lift(name)) * scale),
                text=text, anchor="w", font=(UI_CONFIG['font_family'], -round(14 * scale)),
                fill=self._apply_appearance_mode(THEME['text' if lit else 'muted']))

    def _render(self, scale):
        size = round(self._desired_width * scale), round(self._desired_height * scale)
        big = size[0] * SMOOTH, size[1] * SMOOTH
        unit = scale * SMOOTH
        image = Image.new("RGB", big, self._apply_appearance_mode(THEME['side']))

        def area(*values):
            return tuple(round(value * unit) for value in values)

        for index, (name, _) in enumerate(self.items):
            top = TOP + index * (ROW + GAP) - self._lift(name)
            right = self._desired_width - SIDE
            if name == self.selected:
                image.paste(self._apply_appearance_mode(THEME['selected']),
                            mask=box(big, area(SIDE, top, right, top + ROW), 8 * unit))
            elif name == self.hovered:
                self._raise(image, area, top, right, unit)
            picture, shape = tile(name, 26, unit)
            image.paste(picture, area(SIDE + 13, top + 8), shape)
        return image.resize(size, Image.LANCZOS)

    def _raise(self, image, area, top, right, unit):
        above, below, border, light, strength = RAISED[self._get_appearance_mode() == "dark"]
        shadow = box(image.size, area(SIDE, top + 3, right, top + ROW + 3), 8 * unit)
        shadow = shadow.filter(ImageFilter.GaussianBlur(3 * unit)).point(lambda value: value * strength // 255)
        image.paste("#000000", mask=shadow)
        image.paste(border, mask=box(image.size, area(SIDE, top, right, top + ROW), 8 * unit))
        inner = box(image.size, area(SIDE + 1, top + 1, right - 1, top + ROW - 1), 7 * unit)
        left, start, end, stop = area(SIDE, top, right, top + ROW)
        layer = Image.new("RGB", image.size)
        layer.paste(gradient((end - left, stop - start), above, below), (left, start))
        image.paste(layer, mask=inner)
        image.paste(light, mask=ImageChops.subtract(inner, ImageChops.offset(inner, 0, round(unit))))
