"""Busca da caixa de item e de dungeon em recortes reais da interface."""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image, ImageEnhance

from src.attributes import Criteria, parse_line, parse_tooltip
from src.automation import AutomationEngine
from src.config import get_tesseract_path
from src.ocr_engine import KEPT_TEXTS, NO_IMPLICITS, SIDE, AutoReader, OCREngine, OCRReader, hide_effects, locate_items, parse_item

FIXTURES = Path(__file__).parent / "fixtures" / "itens"
EXPECTED = {
    "021": "T3 Critical Damage +20%|T4 Duality Damage +66%|T3 Strength +15|T3 Duality Penetration +13%",
    "058": "T7 All Attributes +49|T3 Duality Protection +27%|T3 Mana +676|T4 Elemental Protection +32%|"
           "T6 Movement Speed +68%|T5 Health +1191|All Spells +8",
    "060": "T3 Health Regen +35%|T3 Health +748|T7 All Attributes +49|T5 Health Regen +336|T3 Armor +30|"
           "T3 Physical Protection +28%|All Spells +8",
    "061": "T4 Health Percent +22%|T7 All Attributes +49|T4 Mana +982|T3 Armor +30|T3 Health Regen +90|"
           "T3 Mana Percent +17%|All Spells +8",
    "065": "T3 Basic Damage +73%|T7 All Attributes +49|T3 Dodge +5%|T3 Gold +39%|T3 Spell Damage +69%|"
           "T3 Critical Chance +5%|All Spells +8",
    "066": "T3 Haste on use +43%|T4 Health Regen +41%|T6 All Attributes +41|T6 Movement Speed +72%|"
           "T4 Experience +16%|T3 Health Recovery +178",
    "069": "T4 Added Physical Damage +35|T4 Poison Chance +25%|T4 Critical Damage +20%|T6 Physical Damage +73%|"
           "T3 Critical Chance +5%|T3 Attack Speed +30%|All Spells +8",
    "070": "T3 Added Physical Damage +47|T6 Physical Penetration +51%|T4 Critical Damage +47%|"
           "T3 Critical Chance +9%|T3 Attack Speed +62%|T4 Basic Damage +184%|All Spells +18",
    "071": "T3 Energy Shield on Kill +219|T3 Mana Regen +32%|T3 Basic Damage +74%|T6 All Attributes +39|"
           "T3 Critical Chance +5%|T3 Energy Shield Regen +30%",
    "076": "T3 Physical Damage +42%|T4 Armor +35|T4 Elemental Protection +34%|T3 Health Percent +15%|"
           "T6 Strength +39|T3 Basic Damage +73%",
    # A leitura principal troca o + de Health on Kill por #.
    "100": "T3 Critical Damage +17%|T3 DoT Damage +69%|T7 All Attributes +49|T3 Health on Kill +205|"
           "T3 Added Elemental Damage +23",
    # Moldura levemente transparente: a borda sai (88, 79, 58) e (89, 79, 58).
    "101": "T7 All Attributes +49|T3 Added Duality Damage +20|T4 Health +858|T3 DoT Damage +73%|T4 Health On Hit +34",
    # Cada leitura erra uma linha: a principal, o + de Energy Shield on Kill; a segunda, o T5.
    "102": "T7 All Attributes +49|T4 Health +846|T3 Energy Shield on Kill +202|T3 Chill Chance +17%|"
           "T5 Critical Damage +32%",
    # Itens únicos: a linha laranja (Bloody Pact, Executor, Void Walker) é um efeito fixo, sem valor.
    "067": "All Spells +4",
    "103": "Physical Damage +4%|Bleed Chance +25%",
    "104": "Health +55|Energy Shield +222|All Attributes +10",
    # Sem Implicits, a caixa tem só dois quadros.
    # O mesmo anel, antes e depois de rolar só os valores.
    "107": "Cooldown Reduction +10%|Critical Damage +12%|Penetration +5%",
    "108": "Cooldown Reduction +7%|Critical Damage +10%|Penetration +9%",
    "106": "Gold +71%|Experience +5%|All Attributes +11",
}


def screen(*items):
    image = Image.new("RGB", (1936, 1056))
    for i, name in enumerate(items):
        image.paste(Image.open(FIXTURES / f"{name}.png"), (300 + i * 500, 200))
    return image


def auto(image, dungeon=False, origin=(0, 0)):
    x, y = origin
    with patch("src.ocr_engine.find_game", return_value=(x, y, x + image.width, y + image.height)), \
            patch("src.ocr_engine.capture", return_value=image):
        return AutoReader(dungeon).read()


class Locate(unittest.TestCase):
    def test_locate_each_fixture(self):
        for path in FIXTURES.glob("*.png"):
            with self.subTest(item=path.stem):
                self.assertEqual(1, len(locate_items(Image.open(path).convert("RGB"))))
                self.assertEqual(1, len(locate_items(screen(path.stem))))

    def test_translucent_border(self):
        for path in FIXTURES.glob("*.png"):
            item = Image.open(path).convert("RGB")
            expected = locate_items(item)
            for color in ("black", "white", "red", "blue"):
                with self.subTest(item=path.stem, color=color):
                    mixed = Image.blend(item, Image.new("RGB", item.size, color), 0.02)
                    self.assertEqual(expected, locate_items(mixed))

    def test_two_tooltips(self):
        reading = auto(screen("021", "058"))
        self.assertEqual((), reading.modifiers)
        self.assertEqual("Mais de um item aberto.", reading.problem)
        self.assertFalse(reading.missing)

    def test_no_tooltip(self):
        for dungeon in (False, True):
            reading = auto(screen(), dungeon)
            self.assertTrue(reading.missing)
            self.assertTrue(reading.problem)

    def second_reading(self, first, second):
        with patch.object(OCREngine, "extract_text", Mock(side_effect=[first, second, second])):
            return OCREngine()._read_mods(Image.new("RGB", (30, 30)))

    def test_second_reading_only_confirms(self):
        first = "Modifiers\nT3 Health on Kill ~205\nT5 Mana +90"
        reading = self.second_reading(first, first.replace("~", "+"))
        self.assertEqual("", reading.problem)
        self.assertEqual(parse_tooltip("T3 Health on Kill +205\nT5 Mana +90"), reading.modifiers)
        for wrong in ("Modifiers\nT3 Health on Kill +206\nT5 Mana +90", "Modifiers\nT3 Health on Kill +205\nT5 Mana +98",
                      "Modifiers\nT3 Health on Kill +205\nT5 Nana +90", "Modifiers\nT3 Health on Kill +205", first, ""):
            with self.subTest(wrong=wrong):
                self.assertTrue(self.second_reading(first, wrong).problem)

    def test_each_reading_fixes_the_other(self):
        reading = self.second_reading("Modifiers\nT3 Health on Kill ~205\nTS Mana +90",
                                      "Modifiers\nT3 Health on Kill +205\n[5 Mana +90")
        self.assertEqual("", reading.problem)
        self.assertEqual(parse_tooltip("T3 Health on Kill +205\nT5 Mana +90"), reading.modifiers)

    def test_hash_is_plus(self):
        for text, expected in (("T3 Health on Kill #205", "T3 Health on Kill +205"), ("T4 Mana +#32%", "T4 Mana +32%")):
            self.assertEqual(parse_line(expected), parse_line(text))
        self.assertIsNone(parse_line("T3 Health on Kill #2#5"))
        self.assertIsNone(parse_line("T3 Health on Kill #"))

    def test_unreadable_tier(self):
        for text, expected in (("T?7 Mana Percent +22%", "T7 Mana Percent +22%"), ("I T3 Experience +7%", "T3 Experience +7%"),
                               ("| T3 Gold +22%", "T3 Gold +22%")):
            self.assertEqual(parse_line(expected), parse_line(text))
        self.assertIsNone(parse_line("T& Movement Speed +72%"))
        first = "Modifiers\nT3 Gold +22%\nT? Mana Percent +22%"
        reading = self.second_reading(first, first.replace("T?", "T7"))
        self.assertEqual("", reading.problem)
        self.assertEqual(7, reading.modifiers[1].tier)
        for wrong in (first, first.replace("T?", "T7").replace("Percent +22", "Percent +27"), first.replace("T? ", "")):
            with self.subTest(wrong=wrong):
                self.assertTrue(self.second_reading(first, wrong).problem)

    @unittest.skipUnless(Path(get_tesseract_path()).is_file(), "Tesseract ausente")
    def test_bright_tooltip(self):
        """Mais claro, o OCR via a borda lateral como | ou I e o T7 como T?."""
        for name in ("060", "061", "065", "100", "101", "102"):
            with self.subTest(item=name):
                image = Image.open(FIXTURES / f"{name}.png").convert("RGB")
                left, top, right, bottom = max(locate_items(image)[0], key=lambda b: b[3] - b[1])
                bright = ImageEnhance.Brightness(image).enhance(1.6)
                reading = OCREngine()._read_mods(bright.crop((left + SIDE, top + 1, right - SIDE, bottom)))
                self.assertEqual("", reading.problem)
                self.assertEqual(parse_tooltip(EXPECTED[name].replace("|", "\n")), reading.modifiers)

    def test_good_reading_is_read_once(self):
        with patch.object(OCREngine, "extract_text", return_value="Modifiers\nT5 Mana +90") as read:
            self.assertEqual("", OCREngine()._read_mods(Image.new("RGB", (30, 30))).problem)
        read.assert_called_once()

    def test_same_image_is_not_read_twice(self):
        engine, one, two = OCREngine(), Image.new("L", (30, 30)), Image.new("L", (30, 30), 9)
        with patch.object(OCREngine, "_run_tesseract", Mock(side_effect=["um", "dois"])) as run:
            self.assertEqual(["um", "um", "dois", "um"], [engine.extract_text(i) for i in (one, one.copy(), two, one)])
            self.assertEqual(2, run.call_count)

    def test_failed_reading_is_not_kept(self):
        engine, image = OCREngine(), Image.new("L", (30, 30))
        with patch.object(OCREngine, "_run_tesseract", Mock(side_effect=[RuntimeError("tempo"), "um"])):
            with self.assertRaises(RuntimeError):
                engine.extract_text(image)
            self.assertEqual("um", engine.extract_text(image))

    def test_kept_texts_are_limited(self):
        engine = OCREngine()
        with patch.object(OCREngine, "_run_tesseract", return_value="um"):
            for tone in range(50):
                engine.extract_text(Image.new("L", (30, 30), tone))
        self.assertEqual(KEPT_TEXTS, len(engine._texts))

    def manual(self, image, region, game=(0, 0)):
        x, y = game
        def grab(box):
            return image.crop((box[0] - x, box[1] - y, box[2] - x, box[3] - y))
        with patch("src.ocr_engine.find_game", return_value=(x, y, x + image.width, y + image.height)), \
                patch("src.ocr_engine.capture", side_effect=grab):
            return OCRReader(region).read()

    @unittest.skipUnless(Path(get_tesseract_path()).is_file(), "Tesseract ausente")
    def test_marked_area_reads_the_whole_item(self):
        """A área só indica o item: cortar a moldura ou marcar outro lugar não perde linhas."""
        expected = parse_tooltip(EXPECTED["102"].replace("|", "\n"))
        for region in ((360, 350, 500, 400), (250, 340, 700, 520), (20, 20, 90, 90)):
            with self.subTest(region=region):
                shifted = tuple(v - 1920 if i % 2 == 0 else v for i, v in enumerate(region))
                reading = self.manual(screen("102"), shifted, (-1920, 0))
                self.assertEqual("", reading.problem)
                self.assertEqual(expected, reading.modifiers)
        both = self.manual(screen("021", "102"), (850, 340, 1000, 420))
        self.assertEqual(expected, both.modifiers)

    @unittest.skipUnless(Path(get_tesseract_path()).is_file(), "Tesseract ausente")
    def test_marking_reads_the_marked_item(self):
        """Com dois itens na tela, F1 lê o que mais ocupa a área, na própria imagem marcada."""
        image = screen("021", "102")
        for name, region in (("021", (320, 340, 560, 420)), ("102", (850, 340, 1000, 420)), ("102", (570, 330, 1090, 460))):
            with self.subTest(item=name, region=region), patch("src.ocr_engine.capture", side_effect=AssertionError):
                reading = OCRReader(tuple(v - 1920 if i % 2 == 0 else v for i, v in enumerate(region))).read_marked(
                    image, (-1920, 0))
                self.assertEqual("", reading.problem)
                self.assertEqual(parse_tooltip(EXPECTED[name].replace("|", "\n")), reading.modifiers)

    def test_marking_outside_never_reads_another_item(self):
        with patch.object(OCREngine, "extract_text", return_value="lixo da tela"):
            reading = OCRReader((20, 20, 90, 90)).read_marked(screen("021"), (0, 0))
        self.assertEqual((), reading.modifiers)
        self.assertIn("área marcada", reading.problem)

    def test_marked_area_without_item(self):
        with patch.object(OCREngine, "extract_text", return_value="lixo da tela"):
            reading = self.manual(screen(), (20, 20, 90, 90))
        self.assertTrue(reading.missing)
        self.assertIn("Automático", reading.problem)

    def test_header_with_leftovers(self):
        reading = parse_item("mS ; Modifiers he\nT3 Mana +443")
        self.assertEqual(("", 1), (reading.problem, len(reading.modifiers)))

    @unittest.skipUnless(Path(get_tesseract_path()).is_file(), "Tesseract ausente")
    def test_rolls_only_the_values_of_a_unique_item(self):
        """O mesmo anel antes (Penetration +5%) e depois (+9%) do material que rola os valores."""
        images = [screen("107"), screen("108")]
        rows = [{"name": "Penetration", "value": "8%"}]
        rule = Criteria.from_tab("attributes", Mock(get_entries_data=Mock(return_value=rows)))
        with patch("src.automation.pyautogui") as mouse, patch("src.automation.keyboard"), \
                patch("src.automation.check_window"), \
                patch("src.ocr_engine.find_game", return_value=(0, 0, *images[0].size)), \
                patch("src.ocr_engine.capture", side_effect=lambda area: images[mouse.mouseDown.call_count]):
            mouse.position.return_value = (400, 300)
            app = Mock()
            app.root.after.side_effect = lambda delay, callback, *args: callback(*args)
            app.root.after_idle.side_effect = lambda callback: callback()
            result = AutomationEngine(app)._loop("attributes", AutoReader(), rule, 0, 0, 1)
            self.assertEqual((True, "Alvo encontrado após 1 reroll(s)."), result)

    @unittest.skipUnless(Path(get_tesseract_path()).is_file(), "Tesseract ausente")
    def test_only_fixed_effect(self):
        reading = auto(screen("105"))
        self.assertEqual((), reading.modifiers)
        self.assertIn("efeito fixo", reading.problem)

    @unittest.skipUnless(Path(get_tesseract_path()).is_file(), "Tesseract ausente")
    def test_implicits_only_when_asked(self):
        """O teste mostra os implícitos; os rolls não gastam tempo com eles."""
        for name, expected in (("067", "Damage +79%\nAll Spells +13"), ("103", "Melee Damage +46\nBasic Damage +36%"),
                               ("106", "")):
            with self.subTest(item=name):
                image = Image.open(FIXTURES / f"{name}.png").convert("RGB")
                reading = OCREngine(implicits=True).read_window_item(image)
                self.assertEqual(("", parse_tooltip(expected)), (reading.problem, reading.implicits))
                self.assertEqual(parse_tooltip(EXPECTED[name].replace("|", "\n")), reading.modifiers)
                self.assertEqual((), OCREngine().read_window_item(image).implicits)

    @unittest.skipUnless(Path(get_tesseract_path()).is_file(), "Tesseract ausente")
    def test_rolling_implicits_reads_only_them(self):
        """Pela janela do jogo e pela área marcada."""
        for name, expected in (("067", "Damage +79%\nAll Spells +13"), ("103", "Melee Damage +46\nBasic Damage +36%"),
                               ("106", "")):
            image = Image.open(FIXTURES / f"{name}.png").convert("RGB")
            engine = OCREngine(only_implicits=True)
            for read in (engine.read_window_item, engine.read_item):
                with self.subTest(item=name, read=read.__name__):
                    reading = read(image)
                    self.assertEqual(((), parse_tooltip(expected)), (reading.modifiers, reading.rows))
                    self.assertEqual("" if expected else NO_IMPLICITS, reading.problem)

    def test_only_orange_lines_are_hidden(self):
        for name, effects in (("067", 1), ("100", 0), ("103", 1), ("104", 1), ("105", 1), ("106", 0)):
            with self.subTest(item=name):
                image = Image.open(FIXTURES / f"{name}.png").convert("RGB")
                blocks = locate_items(image)[0]
                left, top, right, bottom = blocks[{"067": 2, "100": 2, "103": 2, "104": 3, "105": 3, "106": 1}[name]]
                self.assertEqual(effects, hide_effects(image.crop((left + SIDE, top + 1, right - SIDE, bottom)))[1])

    def test_dungeon_button_offset(self):
        image = Image.new("RGB", (1000, 800))
        for i in range(6):
            image.paste((90, 80, 58), (400, 160 + i * 57, 701, 161 + i * 57))
        text = "\n".join(["T3 Boss Life: +39%"] * 6)
        with patch.object(OCREngine, "extract_text", Mock(side_effect=["Reroll Mods", text])):
            reading = auto(image, True, (-1920, 0))
        self.assertEqual((701 - 74 - 1920, 160 + 285 + 24), reading.button)

    @unittest.skipUnless(Path(get_tesseract_path()).is_file(), "Tesseract ausente")
    def test_real_text(self):
        for name, expected in EXPECTED.items():
            with self.subTest(item=name):
                reading = auto(screen(name))
                self.assertEqual("", reading.problem)
                self.assertEqual(parse_tooltip(expected.replace("|", "\n")), reading.modifiers)
