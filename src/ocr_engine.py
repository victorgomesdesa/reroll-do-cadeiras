"""Leitura das molduras e do texto do VisionOT com fallback para recortes simples."""
import os
import re
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageChops, ImageGrab, ImageOps

from src.attributes import normalize, parse_line, parse_tooltip
from src.config import get_tesseract_path
from src.readers import Reading


# Traços horizontais dourados das bordas do VisionOT em escala nativa.
BORDER = re.compile(b"(?:\x5a\x50\x3a){120,}")


def borders(image):
    groups = defaultdict(list)
    for y in range(image.height):
        row = image.crop((0, y, image.width, y + 1)).tobytes()
        for m in BORDER.finditer(row):
            if m.start() % 3 == 0:
                groups[m.start() // 3, m.end() // 3].append(y)
    return groups


def prepare(image, low=65, high=190):
    # O maior canal preserva tiers vermelhos, roxos e amarelos em fundo escuro.
    red, green, blue = image.convert("RGB").split()
    light = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    ink = light.point(lambda p: 255 - (p - low) * 255 / (high - low))
    return ink.resize((image.width * 3, image.height * 3), Image.Resampling.LANCZOS)


def read_lines(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    rows = parse_tooltip(text)
    return rows, len(lines) == len(rows)


def parse_item(text):
    lines = text.splitlines()
    headers = [normalize(line).strip("- :|") for line in lines]
    if "modifiers" not in headers:
        if "implicits" in headers or re.search(r"quality:|item level|requirement:", text, re.I):
            return Reading((), text=text, problem="Seção Modifiers ausente.")
        rows, complete = read_lines(text)
        return Reading(rows, text=text, problem="" if complete else "Recorte apenas as linhas dos mods.")
    start = headers.index("modifiers")
    implicit = ()
    if "implicits" in headers[:start]:
        implicit = parse_tooltip("\n".join(lines[headers.index("implicits") + 1:start]))
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"(item level|requirement|quality)\b", headers[i])), len(lines))
    rows, complete = read_lines("\n".join(lines[start + 1:end]))
    return Reading(rows, implicit, text, "" if complete else "Há linhas de Modifiers ilegíveis.")


class OCREngine:
    @staticmethod
    def capture_fullscreen():
        return ImageGrab.grab()

    @staticmethod
    def capture_region(region):
        return ImageGrab.grab(bbox=region)

    def extract_text(self, image, config="--psm 6"):
        import pytesseract
        exe = Path(get_tesseract_path())
        if not exe.is_file():
            raise FileNotFoundError("Instale Tesseract com o idioma eng ou selecione JSON.")
        pytesseract.pytesseract.tesseract_cmd = str(exe)
        data = exe.parent / "tessdata"
        if (data / "eng.traineddata").is_file():
            os.environ["TESSDATA_PREFIX"] = str(data)
        return pytesseract.image_to_string(image, lang="eng", config=config, timeout=6).strip()

    def read_item(self, image):
        image = image.convert("RGB")
        # Caixas de Implicits e Modifiers separadas por uma margem de 5 px.
        for (left, right), ys in borders(image).items():
            for top, bottom, following, end in zip(ys, ys[1:], ys[2:], ys[3:]):
                if bottom - top < 35 or not 2 <= following - bottom <= 9 or end - following < 35:
                    continue
                mods = image.crop((left, following + 1, right, end))
                text = self.extract_text(prepare(mods))
                if not text.lower().startswith("modifiers"):
                    continue
                imp = image.crop((left, top + 1, right, bottom))
                result = parse_item(self.extract_text(prepare(imp)) + "\n" + text)
                if len(result.modifiers) != round((end - following) / 20) - 1:
                    return Reading(result.modifiers, result.implicits, result.text,
                                   "Contagem de linhas diferente da altura de Modifiers.")
                return result
        # F1 também pode selecionar somente o bloco Modifiers.
        best = None
        for candidate in (prepare(image), prepare(image, 85, 160), ImageOps.grayscale(image)):
            result = parse_item(self.extract_text(candidate))
            if result.modifiers and not result.problem:
                return result
            if best is None or len(result.modifiers) > len(best.modifiers):
                best = result
        return best

    def read_dungeon(self, image):
        image = image.convert("RGB")
        groups = borders(image)
        for (left, right), ys in groups.items():
            if not 299 <= right - left <= 303:
                continue
            for bottom in ys:
                if not all(bottom + i * 57 in ys for i in range(6)) or bottom < 50:
                    continue
                # Só aceita o botão à direita, abaixo dos seis slots, com legenda validada.
                last = bottom + 5 * 57
                button_box = (right - 146, last + 11, right - 1, last + 37)
                if image.height < last + 38:
                    continue
                label = self.extract_text(prepare(image.crop(button_box)))
                if normalize(label) != "reroll mods":
                    continue
                area = (left + 45, bottom - 49, right - 11, last + 1)
                raw = self.extract_text(prepare(image.crop(area)))
                mods = []
                for line in raw.splitlines():
                    if not line.strip() or normalize(line).startswith("stat multiplier"):
                        continue
                    mod = parse_line(line, dungeon=True)
                    if mod is None or not mod.is_complete_dungeon_mod():
                        return Reading(tuple(mods), text=raw, problem=f"Mod ilegível em {line}")
                    mods.append(mod)
                return Reading(tuple(mods), text=raw, button=(right - 74, last + 24))
        return Reading((), problem="Inclua os seis slots e Reroll Mods em F1 na escala nativa.")


class OCRReader:
    def __init__(self, region, dungeon=False):
        self.region = region
        self.dungeon = dungeon
        self.engine = OCREngine()

    def read(self):
        image = self.engine.capture_region(self.region)
        if not self.dungeon:
            return self.engine.read_item(image)
        result = self.engine.read_dungeon(image)
        if result.button:
            x, y = result.button
            return Reading(result.modifiers, text=result.text, problem=result.problem,
                           button=(x + self.region[0], y + self.region[1]))
        return result
