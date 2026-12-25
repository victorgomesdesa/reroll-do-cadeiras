"""Ícones coloridos do menu e dos tipos de modificador, desenhados em código."""
import math
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageChops, ImageDraw

SMOOTH = 4  # desenha maior e reduz, para não serrilhar

ICONS = {  # cor de cima e de baixo do quadrado
    "item": ("#e08a2e", "#a85a12"),
    "dungeon": ("#7c4ddb", "#5a30b0"),
    "skill": ("#2f8fe6", "#1c62ad"),
    "settings": ("#7d8896", "#4a5462"),
    "attack": ("#e8475f", "#8f1734"),
    "defense": ("#2fbd88", "#0c6349"),
    "support": ("#a87ce9", "#5733a0"),
    "attributes": ("#4896ec", "#184893"),
    "unique": ("#f59a3c", "#a8480a"),
}


def gradient(size, top, bottom):
    ramp = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), ramp)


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

    if name in ("item", "attack"):  # espada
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
    glyph = _glyph(name, round(side * 0.62 * unit))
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
