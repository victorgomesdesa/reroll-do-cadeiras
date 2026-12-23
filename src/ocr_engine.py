"""Leitura das molduras e do texto do VisionOT com fallback para recortes simples."""
import os
import re
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

from src.attributes import BAD_TIER, TIER, normalize, parse_line, parse_tooltip
from src.catalog import UNIQUE_MODS
from src.config import get_tesseract_path
from src.readers import Reading
from src.window import capture, find_game


UNIQUE = "Item único: não pode ser rolado."
SIDE = 3  # colunas da borda lateral, que o OCR lê como | ou I
# Traços horizontais dourados das bordas do VisionOT em escala nativa. A cor é (90, 80, 58), com folga
# de 5 tons porque o jogo às vezes desenha a moldura um pouco transparente sobre o cenário.
BORDER = re.compile(rb"(?:[\x55-\x5f][\x4b-\x55][\x35-\x3f]){120,}")


def borders(image):
    groups = defaultdict(list)
    for y in range(image.height):
        row = image.crop((0, y, image.width, y + 1)).tobytes()
        for m in BORDER.finditer(row):
            if m.start() % 3 == 0:
                groups[m.start() // 3, m.end() // 3].append(y)
    return groups


def locate_items(image):
    """Blocos (esquerda, topo, direita, base) de cada tooltip de item na imagem."""
    found = []
    for (left, right), ys in borders(image).items():
        if right - left < 260:  # os painéis laterais têm até 228 px
            continue
        start = 0
        while start + 1 < len(ys):
            blocks = [(left, ys[start], right, ys[start + 1])]
            i = start + 2
            while i + 1 < len(ys) and 2 <= ys[i] - ys[i - 1] <= 9:
                blocks.append((left, ys[i], right, ys[i + 1]))
                i += 2
            if len(blocks) >= 3:
                found.append(tuple(blocks))
                start = i
            else:
                start += 1
    return found


def overlap(item, area):
    """Pixels do tooltip dentro da área (esquerda, topo, direita, base)."""
    width = min(item[0][2], area[2]) - max(item[0][0], area[0])
    height = min(item[-1][3], area[3]) - max(item[0][1], area[1])
    return max(width, 0) * max(height, 0)


def prepare(image, low=65, high=190):
    # O maior canal preserva tiers vermelhos, roxos e amarelos em fundo escuro.
    red, green, blue = image.convert("RGB").split()
    light = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    ink = light.point(lambda p: 255 - (p - low) * 255 / (high - low))
    return ink.resize((image.width * 3, image.height * 3), Image.Resampling.LANCZOS)


def prepare_gray(image, filter=Image.Resampling.LANCZOS):
    """Segunda leitura, só para conferir uma linha que a principal não entendeu."""
    return ImageOps.grayscale(image).resize((image.width * 3, image.height * 3), filter)


def combine(first, second):
    """Completa as linhas que a primeira leitura não entendeu com as da segunda.

    Só vale com as mesmas linhas, os mesmos números na linha trocada e nenhuma discordância nas demais.
    Se o tier da primeira saiu ilegível, vale o da segunda e só o resto é comparado.
    """
    pairs = [[line for line in text.splitlines() if line.strip()] for text in (first, second)]
    if len(pairs[0]) != len(pairs[1]):
        return None
    lines = []
    for a, b in zip(*pairs):
        mod, other = parse_line(a), parse_line(b)
        if mod and other and mod != other:
            return None
        if not mod and other:
            bad_tier = BAD_TIER.match(a)
            rest = TIER.sub("", b, count=1) if bad_tier else b
            if (bad_tier and other.tier is None) or re.findall(r"\d+", a) != re.findall(r"\d+", rest):
                return None
            a = b
        lines.append(a)
    return "\n".join(lines)


def read_lines(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    rows = parse_tooltip(text)
    return rows, len(lines) == len(rows)


def lines_problem(text, complete, message):
    if any(normalize(line).strip("- :|") in UNIQUE_MODS for line in text.splitlines()):
        return UNIQUE
    return "" if complete else message


def header(line):
    """O título da seção, mesmo com restos do cenário em volta, ou a própria linha normalizada."""
    line = normalize(line)
    found = re.search(r"\b(modifiers|implicits)\b", line)
    return found[1] if found and not re.search(r"\d", line) else line.strip("-—_ :|")


def parse_item(text):
    lines = text.splitlines()
    headers = [header(line) for line in lines]
    if "modifiers" not in headers:
        if "implicits" in headers or re.search(r"quality:|item level|requirement:", text, re.I):
            return Reading((), text=text, problem="Seção Modifiers ausente.")
        rows, complete = read_lines(text)
        return Reading(rows, text=text, problem=lines_problem(text, complete, "Recorte apenas as linhas dos mods."))
    start = headers.index("modifiers")
    implicit = ()
    if "implicits" in headers[:start]:
        implicit = parse_tooltip("\n".join(lines[headers.index("implicits") + 1:start]))
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"(item level|requirement|quality)\b", headers[i])), len(lines))
    rows, complete = read_lines("\n".join(lines[start + 1:end]))
    return Reading(rows, implicit, text, lines_problem(text, complete, "Há linhas de Modifiers ilegíveis."))


class OCREngine:
    @staticmethod
    def capture_region(region):
        return capture(region)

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

    def _read_mods(self, image):
        """Lê uma moldura. None se não for a de Modifiers."""
        text = self.extract_text(prepare(image))
        if not re.match(r"[\W_]*modifiers", normalize(text)):
            return None
        first = parse_item(text)
        if first.problem and first.modifiers:
            for filter in (Image.Resampling.LANCZOS, Image.Resampling.BICUBIC):
                text = combine(first.text, self.extract_text(prepare_gray(image, filter)))
                second = parse_item(text) if text else first
                if not second.problem:
                    return second
        return first

    @staticmethod
    def _check_height(result, height):
        if not result.problem and len(result.modifiers) != round(height / 20) - 1:
            return replace(result, problem="Contagem de linhas diferente da altura de Modifiers.")
        return result

    def read_window_item(self, image, near=None, only_near=False):
        """Lê só Modifiers do único tooltip aberto na janela do jogo.

        Com mais de um, vale o que mais ocupa a área near. Com only_near, os que estão fora dela não contam.
        """
        image = image.convert("RGB")
        items = locate_items(image)
        if near:
            touching = [item for item in items if overlap(item, near)]
            if touching:
                items = [max(touching, key=lambda item: overlap(item, near))]
            elif only_near:
                items = []
        if not items:
            return Reading((), problem="Nenhum item aberto. Deixe o mouse sobre o item.", missing=True)
        if len(items) > 1:
            return Reading((), problem="Mais de um item aberto.")
        for left, top, right, bottom in sorted(items[0], key=lambda b: b[1] - b[3]):
            if bottom - top < 35:
                break
            result = self._read_mods(image.crop((left + SIDE, top + 1, right - SIDE, bottom)))
            if result:
                return self._check_height(result, bottom - top)
        return Reading((), problem="Este item não tem Modifiers legíveis.")

    def read_item(self, image):
        image = image.convert("RGB")
        # Caixas de Implicits e Modifiers separadas por uma margem de 5 px.
        for (left, right), ys in borders(image).items():
            for top, bottom, following, end in zip(ys, ys[1:], ys[2:], ys[3:]):
                if bottom - top < 35 or not 2 <= following - bottom <= 9 or end - following < 35:
                    continue
                mods = self._read_mods(image.crop((left + SIDE, following + 1, right - SIDE, end)))
                if not mods:
                    continue
                imp = image.crop((left + SIDE, top + 1, right - SIDE, bottom))
                result = parse_item(self.extract_text(prepare(imp)) + "\n" + mods.text)
                return self._check_height(result, end - following)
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
        return Reading((), problem="Os seis mods e Reroll Mods não estão visíveis.", missing=True)


def shift_button(reading, area):
    if not reading.button:
        return reading
    x, y = reading.button
    return replace(reading, button=(x + area[0], y + area[1]))


class OCRReader:
    def __init__(self, region, dungeon=False):
        self.region = region
        self.dungeon = dungeon
        self.engine = OCREngine()

    def _near(self, origin):
        x, y = origin[:2]
        left, top, right, bottom = self.region
        return left - x, top - y, right - x, bottom - y

    def _read_item(self):
        """Lê a moldura inteira do item aberto. A área marcada só é lida se nenhuma for encontrada."""
        try:
            area = find_game()
        except ValueError:
            pass  # sem a janela do jogo, resta a área
        else:
            reading = self.engine.read_window_item(capture(area), self._near(area))
            if not reading.missing:
                return reading
        return self._read_area(self.engine.capture_region(self.region))

    def read_marked(self, image, origin):
        """Lê o que foi marcado na imagem da janela do jogo, sem capturar a tela de novo."""
        near = self._near(origin)
        if self.dungeon:
            return shift_button(self.engine.read_dungeon(image.crop(near)), self.region)
        reading = self.engine.read_window_item(image, near, only_near=True)
        return self._read_area(image.crop(near)) if reading.missing else reading

    def _read_area(self, image):
        reading = self.engine.read_item(image)
        if not reading.problem or reading.problem == UNIQUE:
            return reading
        return replace(reading, missing=True, problem="Item não encontrado na área marcada. Deixe o mouse sobre "
                       "ele ou, em Ajustes, troque a Leitura para Automático.")

    def read(self):
        if not self.dungeon:
            return self._read_item()
        image = self.engine.capture_region(self.region)
        return shift_button(self.engine.read_dungeon(image), self.region)


class AutoReader:
    """Procura o item ou a dungeon na janela do jogo a cada leitura."""

    def __init__(self, dungeon=False):
        self.dungeon = dungeon
        self.engine = OCREngine()

    def read(self):
        area = find_game()
        image = capture(area)
        if self.dungeon:
            return shift_button(self.engine.read_dungeon(image), area)
        return self.engine.read_window_item(image)
