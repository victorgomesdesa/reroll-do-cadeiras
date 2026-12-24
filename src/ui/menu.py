"""Menu lateral: ícones coloridos e relevo na opção sob o mouse."""
import math
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk

from src.config import THEME, UI_CONFIG

ROW, GAP, SIDE, TOP, BOTTOM = 42, 4, 10, 4, 9  # altura da opção, espaço entre elas e margens; a sombra usa a de baixo
SMOOTH = 4  # desenha maior e reduz, para não serrilhar

ICONS = {  # cor de cima e de baixo do quadrado
    "item": ("#e08a2e", "#a85a12"),
    "dungeon": ("#7c4ddb", "#5a30b0"),
    "skill": ("#2f8fe6", "#1c62ad"),
    "settings": ("#7d8896", "#4a5462"),
}
# Relevo, no tema claro e no escuro: fundo de cima e de baixo, borda, luz no topo e força da sombra
RAISED = (("#f8fbff", "#dbe7f6", "#96b4dd", "#ffffff", 50), ("#253246", "#1a2431", "#3c5c84", "#354154", 150))


def _gradient(size, top, bottom):
    ramp = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), ramp)


def _box(size, area, radius):
    mask = Image.new("L", size)
    left, top, right, bottom = area
    ImageDraw.Draw(mask).rounded_rectangle((left, top, right - 1, bottom - 1), radius, fill=255)
    return mask


def _glyph(name, size):
    """Desenho branco do ícone, numa grade de 24 por 24."""
    mask = Image.new("L", (size, size))
    draw, unit = ImageDraw.Draw(mask), size / 24

    def shape(*points, fill=255):
        draw.polygon([(x * unit, y * unit) for x, y in points], fill=fill)

    def circle(x, y, radius, fill=255):
        draw.ellipse([value * unit for value in (x - radius, y - radius, x + radius, y + radius)], fill=fill)

    def line(x1, y1, x2, y2, width):
        draw.line([value * unit for value in (x1, y1, x2, y2)], fill=255, width=round(width * unit))
        for x, y in ((x1, y1), (x2, y2)):
            circle(x, y, width / 2)

    if name == "item":  # espada
        shape((20.6, 3.4), (15.8, 4), (7.2, 12.6), (11.4, 16.8), (20, 8.2))
        line(5, 11.6, 12.4, 19, 2.6)
        line(8.2, 15.8, 4.4, 19.6, 2.6)
    elif name == "dungeon":  # portão com grade
        circle(12, 11.2, 8.2)
        shape((3.8, 11.2), (20.2, 11.2), (20.2, 20.6), (3.8, 20.6))
        circle(12, 11.8, 4.4, fill=0)
        shape((7.6, 11.8), (16.4, 11.8), (16.4, 20.6), (7.6, 20.6), fill=0)
        for x in (10.4, 13.6):
            line(x, 8.4, x, 20, 1.3)
        line(8, 15, 16, 15, 1.3)
    elif name == "skill":  # raio
        shape((13.4, 2.6), (4.8, 13.6), (10.8, 13.6), (9.8, 21.4), (19.2, 9.8), (12.6, 9.8))
    else:  # engrenagem
        shape(*[(12 + radius * math.sin(math.radians(turn + angle)), 12 - radius * math.cos(math.radians(turn + angle)))
                for turn in range(0, 360, 45) for angle, radius in ((-15, 7.2), (-9.5, 9.8), (9.5, 9.8), (15, 7.2))])
        circle(12, 12, 3.3, fill=0)
    return mask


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
                            mask=_box(big, area(SIDE, top, right, top + ROW), 8 * unit))
            elif name == self.hovered:
                self._raise(image, area, top, right, unit)
            self._icon(image, name, area(SIDE + 13, top + 8, SIDE + 39, top + 34), unit)
        return image.resize(size, Image.LANCZOS)

    def _raise(self, image, area, top, right, unit):
        above, below, border, light, strength = RAISED[self._get_appearance_mode() == "dark"]
        shadow = _box(image.size, area(SIDE, top + 3, right, top + ROW + 3), 8 * unit)
        shadow = shadow.filter(ImageFilter.GaussianBlur(3 * unit)).point(lambda value: value * strength // 255)
        image.paste("#000000", mask=shadow)
        image.paste(border, mask=_box(image.size, area(SIDE, top, right, top + ROW), 8 * unit))
        inner = _box(image.size, area(SIDE + 1, top + 1, right - 1, top + ROW - 1), 7 * unit)
        left, start, end, stop = area(SIDE, top, right, top + ROW)
        layer = Image.new("RGB", image.size)
        layer.paste(_gradient((end - left, stop - start), above, below), (left, start))
        image.paste(layer, mask=inner)
        image.paste(light, mask=ImageChops.subtract(inner, ImageChops.offset(inner, 0, round(unit))))

    @staticmethod
    def _icon(image, name, box, unit):
        left, top, right, bottom = box
        size = right - left, bottom - top
        tile = _gradient(size, *ICONS[name])
        shape = _box(size, (0, 0, *size), 7 * unit)
        shine = ImageChops.subtract(shape, ImageChops.offset(shape, 0, round(unit))).point(lambda value: value // 4)
        tile.paste("#ffffff", mask=shine)
        glyph = _glyph(name, round(16 * unit))
        tile.paste("#ffffff", (round(5 * unit), round(5 * unit)), glyph)
        image.paste(tile, (left, top), shape)
