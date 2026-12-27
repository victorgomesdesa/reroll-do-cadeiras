"""Ícones coloridos do menu e dos tipos de modificador, desenhados em código."""
import math
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageChops, ImageDraw, ImageOps

SMOOTH = 4  # desenha maior e reduz, para não serrilhar

ICONS = {  # cores do quadrado, de cima para baixo. As dos tipos vêm das gemas do jogo: brilho, meio e sombra
    "item": ("#e08a2e", "#a85a12"),
    "dungeon": ("#7c4ddb", "#5a30b0"),
    "skill": ("#2f8fe6", "#1c62ad"),
    "settings": ("#7d8896", "#4a5462"),
    "attack": ("#ff4056", "#c01028", "#6b0004"),
    "defense": ("#8fe05a", "#2ea349", "#0f4a3c"),
    "support": ("#d9a0ff", "#8f3fe0", "#35107a"),
    "attributes": ("#43e4fa", "#1590ee", "#0a3a9a"),
    "unique": ("#ffc54d", "#f07a0c", "#7a2a00"),
}


def gradient(size, *colors):
    ramp = Image.linear_gradient("L").resize(size)
    picture, steps = Image.new("RGB", size, colors[0]), len(colors) - 1
    for step, color in enumerate(colors[1:]):
        part = ramp.point(lambda value: max(0, min(255, value * steps - 255 * step)))
        picture = Image.composite(Image.new("RGB", size, color), picture, part)
    return picture


def box(size, area, radius):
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
    elif name == "attack":  # duas espadas cruzadas
        shape((22, 2), (18.3, 3.2), (3.1, 19.1), (4.9, 20.9), (20.8, 5.7))
        line(4.4, 14.4, 9.6, 19.6, 2.2)
        mask = ImageChops.lighter(mask, ImageOps.mirror(mask))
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
    elif name == "defense":  # escudo
        shape((12, 2.6), (20, 5.4), (20, 11.6), (19.2, 15), (17.2, 18), (14.8, 20.2), (12, 21.6),
              (9.2, 20.2), (6.8, 18), (4.8, 15), (4, 11.6), (4, 5.4))
    elif name == "support":  # duas setas para cima
        for y in (12.4, 19.6):
            line(4, y, 12, y - 7.8, 3.2)
            line(12, y - 7.8, 20, y, 3.2)
    elif name == "attributes":  # estrela
        shape((12, 2.2), (14.8, 9.2), (21.8, 12), (14.8, 14.8), (12, 21.8), (9.2, 14.8), (2.2, 12), (9.2, 9.2))
    elif name == "unique":  # coroa
        shape((3.4, 6.6), (8.2, 11), (12, 4.2), (15.8, 11), (20.6, 6.6), (18.8, 16.4), (5.2, 16.4))
        shape((5.2, 18), (18.8, 18), (18.8, 20.4), (5.2, 20.4))
    else:  # engrenagem
        shape(*[(12 + radius * math.sin(math.radians(turn + angle)), 12 - radius * math.cos(math.radians(turn + angle)))
                for turn in range(0, 360, 45) for angle, radius in ((-15, 7.2), (-9.5, 9.8), (9.5, 9.8), (15, 7.2))])
        circle(12, 12, 3.3, fill=0)
    return mask


def tile(name, side, unit):
    """Quadrado colorido com o desenho branco. Devolve a imagem e o recorte dos cantos."""
    size = round(side * unit), round(side * unit)
    picture = gradient(size, *ICONS[name])
    shape = box(size, (0, 0, *size), side * 0.27 * unit)
    shine = ImageChops.subtract(shape, ImageChops.offset(shape, 0, round(unit))).point(lambda value: value // 4)
    picture.paste("#ffffff", mask=shine)
    glyph = _glyph(name, round(side * (0.72 if name == "attack" else 0.62) * unit))
    picture.paste("#ffffff", ((size[0] - glyph.width) // 2, (size[1] - glyph.height) // 2), glyph)
    return picture, shape


@lru_cache(maxsize=None)
def kind_badge(kind, side=20):
    """Selo do tipo de um modificador. Sem tipo, um espaço vazio do mesmo tamanho."""
    if kind is None:
        picture = Image.new("RGBA", (side, side))
    else:
        picture, shape = tile(kind, side, SMOOTH)
        picture.putalpha(shape)
    return ctk.CTkImage(picture, size=(side, side))
