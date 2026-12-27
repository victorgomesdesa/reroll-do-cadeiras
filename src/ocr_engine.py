"""Leitura das molduras e do texto do VisionOT com fallback para recortes simples."""
import os
import re
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

from src.attributes import BAD_TIER, TIER, normalize, parse_line, parse_tooltip
from src.config import get_tesseract_path
from src.readers import Reading
from src.window import capture, find_game


FIXED = "Este item só tem efeito fixo: não há valor para rolar."
NO_IMPLICITS = "Este item não tem implícitos para rolar."
SIDE = 3  # colunas da borda lateral, que o OCR lê como | ou I
# Traços horizontais dourados das bordas do VisionOT em escala nativa, com folga de 5 tons porque o jogo
# às vezes desenha a moldura um pouco transparente sobre o cenário.
BORDER_COLOR = (90, 80, 58)
BORDER = re.compile(rb"\xff{120,}")
KEPT_TEXTS = 12  # uma leitura usa até quatro recortes, e a conferência repete os mesmos


def borders(image):
    """Linhas (topo de cada traço) por par de colunas (esquerda, direita)."""
    red, green, blue = (channel.point([255 if abs(p - tone) <= 5 else 0 for p in range(256)])
                        for channel, tone in zip(image.split(), BORDER_COLOR))
    mask = ImageChops.darker(ImageChops.darker(red, green), blue).tobytes()
    groups = defaultdict(list)
    for y in range(image.height):
        start = y * image.width
        for m in BORDER.finditer(mask, start, start + image.width):
            groups[m.start() - start, m.end() - start].append(y)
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
            # Sem Implicits, restam dois quadros. O tooltip tem 282 px; os painéis da Enciclopédia, mais de 600.
            if len(blocks) >= (2 if right - left < 300 else 3):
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


def hide_effects(image):
    """Apaga as linhas laranja do quadro Modifiers e diz quantas eram.

    São os efeitos dos itens únicos: não têm valor nem mudam no roll. Toda linha com valor tem texto branco.
    """
    red, green, blue = image.split()
    def between(channel, low, high):
        return channel.point(lambda p: 255 if low < p < high else 0)
    orange = ImageChops.darker(ImageChops.darker(between(red, 170, 256), between(green, 60, 175)), between(blue, -1, 60))
    orange = ImageChops.darker(orange, between(ImageChops.subtract(red, green), 60, 256))
    white = between(ImageChops.darker(ImageChops.darker(red, green), blue), 140, 256)
    count = 0
    image = image.copy()
    for top in range(10, image.height - 10, 20):
        row = (0, top, image.width, min(top + 20, image.height))
        ink = orange.crop(row)
        if ink.histogram()[255] > 40 and white.crop(row).histogram()[255] < 5:
            # Só o texto, para não cortar o título logo acima.
            x0, y0, x1, y1 = ink.getbbox()
            image.paste((0, 0, 0), (x0 - 2, top + y0 - 1, x1 + 2, top + y1 + 1))
            count += 1
    return image, count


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
        return Reading(rows, text=text, problem="" if complete else "Recorte apenas as linhas dos mods.")
    start = headers.index("modifiers")
    implicit = ()
    if "implicits" in headers[:start]:
        implicit = parse_tooltip("\n".join(lines[headers.index("implicits") + 1:start]))
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"(item level|requirement|quality)\b", headers[i])), len(lines))
    rows, complete = read_lines("\n".join(lines[start + 1:end]))
    return Reading(rows, implicit, text, "" if complete else "Há linhas de Modifiers ilegíveis.")


def implicits_only(text):
    """Leitura das linhas de Implicits de um texto que pode ter o item inteiro."""
    lines = text.splitlines()
    headers = [header(line) for line in lines]
    if "modifiers" in headers and "implicits" not in headers:
        return Reading((), text=text, problem=NO_IMPLICITS, implicit=True)
    start = headers.index("implicits") + 1 if "implicits" in headers else 0
    end = headers.index("modifiers") if "modifiers" in headers else len(lines)
    return as_implicit(parse_item("\n".join(["Modifiers", *lines[start:end]])))


def as_implicit(reading):
    """Os dois quadros têm o mesmo formato e são lidos do mesmo jeito. Aqui as linhas vão para o lugar certo."""
    return replace(reading, modifiers=(), implicits=reading.modifiers, effects=0, implicit=True,
                   problem=NO_IMPLICITS if reading.problem == FIXED else reading.problem.replace("Modifiers", "Implicits"))


class OCREngine:
    def __init__(self, implicits=False, only_implicits=False):
        """
        implicits: lê também esse quadro, só para mostrar no teste de quem busca modificadores.
        only_implicits: lê só esse quadro, para rolar os implícitos.
        """
        self.implicits = implicits
        self.only_implicits = only_implicits
        self._texts = {}

    @staticmethod
    def capture_region(region):
        return capture(region)

    def extract_text(self, image, config="--psm 6"):
        """Texto da imagem. Uma imagem idêntica a outra recente não passa de novo pelo Tesseract."""
        key = image.mode, image.size, config, image.tobytes()
        text = self._texts.pop(key, None)
        if text is None:
            text = self._run_tesseract(image, config)
        self._texts[key] = text
        if len(self._texts) > KEPT_TEXTS:
            del self._texts[next(iter(self._texts))]
        return text

    @staticmethod
    def _run_tesseract(image, config):
        import pytesseract
        exe = Path(get_tesseract_path())
        if not exe.is_file():
            raise FileNotFoundError("Instale Tesseract com o idioma eng ou selecione JSON.")
        pytesseract.pytesseract.tesseract_cmd = str(exe)
        data = exe.parent / "tessdata"
        if (data / "eng.traineddata").is_file():
            os.environ["TESSDATA_PREFIX"] = str(data)
        return pytesseract.image_to_string(image, lang="eng", config=config, timeout=6).strip()

    def _read_mods(self, image, title="modifiers"):
        """Lê uma moldura. None se não for a do título pedido."""
        image, effects = hide_effects(image)
        text = self.extract_text(prepare(image))
        if not re.match(rf"[\W_]*{title}", normalize(text)):
            return None
        text = re.sub(title, "Modifiers", text, count=1, flags=re.I)
        first = replace(parse_item(text), effects=effects)
        if first.problem and first.modifiers:
            for filter in (Image.Resampling.LANCZOS, Image.Resampling.BICUBIC):
                text = combine(first.text, self.extract_text(prepare_gray(image, filter)))
                second = parse_item(text) if text else first
                if not second.problem:
                    return replace(second, effects=effects)
        return first

    @staticmethod
    def _check_height(result, height):
        if not result.problem and len(result.modifiers) + result.effects != round(height / 20) - 1:
            return replace(result, problem="Contagem de linhas diferente da altura de Modifiers.")
        if not result.problem and not result.modifiers:
            return replace(result, problem=FIXED)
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
        if self.only_implicits:
            return self._read_implicit_box(image, items[0])
        for left, top, right, bottom in sorted(items[0], key=lambda b: b[1] - b[3]):
            if bottom - top < 35:
                break
            result = self._read_mods(image.crop((left + SIDE, top + 1, right - SIDE, bottom)))
            if result:
                if self.implicits:
                    result = replace(result, implicits=self._read_implicits(image, items[0]))
                return self._check_height(result, bottom - top)
        return Reading((), problem="Este item não tem Modifiers legíveis.")

    def _read_implicit_box(self, image, item):
        for left, top, right, bottom in item:
            if bottom - top >= 35:
                result = self._read_mods(image.crop((left + SIDE, top + 1, right - SIDE, bottom)), "implicits")
                if result:
                    return as_implicit(self._check_height(result, bottom - top))
        return Reading((), problem=NO_IMPLICITS, implicit=True)

    def _read_implicits(self, image, item):
        for left, top, right, bottom in item:
            if bottom - top >= 35:
                lines = self.extract_text(prepare(image.crop((left + SIDE, top + 1, right - SIDE, bottom)))).splitlines()
                if lines and header(lines[0]) == "implicits":
                    return parse_tooltip("\n".join(lines[1:]))
        return ()

    def read_item(self, image):
        image = image.convert("RGB")
        if self.only_implicits:
            return self._read_item_implicits(image)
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
                return self._check_height(replace(result, effects=mods.effects), end - following)
        # F1 também pode selecionar somente o bloco Modifiers.
        best = None
        for candidate in (prepare(image), prepare(image, 85, 160), ImageOps.grayscale(image)):
            result = parse_item(self.extract_text(candidate))
            if result.modifiers and not result.problem:
                return result
            if best is None or len(result.modifiers) > len(best.modifiers):
                best = result
        return best

    def _read_item_implicits(self, image):
        for (left, right), ys in borders(image).items():
            result = self._read_implicit_box(image, [(left, top, right, bottom) for top, bottom in zip(ys, ys[1:])])
            if result.problem != NO_IMPLICITS:
                return result
        # Só o texto, sem as molduras.
        found = [implicits_only(self.extract_text(candidate))
                 for candidate in (prepare(image), prepare(image, 85, 160), ImageOps.grayscale(image))]
        # Se uma das leituras viu Modifiers e não Implicits, as linhas são dos modificadores.
        for reading in found:
            if reading.problem == NO_IMPLICITS:
                return reading
        return max(found, key=lambda reading: (not reading.problem and bool(reading.rows), len(reading.rows)))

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
    def __init__(self, region, dungeon=False, implicits=False, only_implicits=False):
        self.region = region
        self.dungeon = dungeon
        self.engine = OCREngine(implicits, only_implicits)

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
        if not reading.problem or reading.problem in (FIXED, NO_IMPLICITS):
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

    def __init__(self, dungeon=False, implicits=False, only_implicits=False):
        self.dungeon = dungeon
        self.engine = OCREngine(implicits, only_implicits)

    def read(self):
        area = find_game()
        image = capture(area)
        if self.dungeon:
            return shift_button(self.engine.read_dungeon(image), area)
        return self.engine.read_window_item(image)
