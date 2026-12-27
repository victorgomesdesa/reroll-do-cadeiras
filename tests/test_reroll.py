"""Testes offline. Nenhum clique ou captura da tela real."""
import json
import tempfile
import time
import unittest
from dataclasses import replace
from decimal import Decimal
from itertools import count
from pathlib import Path
from unittest.mock import Mock, patch

from src.attributes import Criteria, Requirement, parse_line, parse_tooltip
from src.automation import AutomationEngine
from PIL import Image

from src.ocr_engine import OCRReader, parse_item
from src.readers import JsonReader, Reading


ARMOR = """Dragon Plate Armor +8
Quality: +20%
Implicits
Armor +96
Health +304
Modifiers
T4 Health +825
T3 Health Regen +112
T6 Health Percent +32%
T3 Health Regen +32%
T4 All Attributes +17
T3 Vitality +19
All Spells +8
Item Level: 100
Requirement: Level 90"""

DUNGEON = """T3 Boss Life: +39%
T3 Monster Life: +30%
T3 Spell Avoid: +12%
TS Dodge Chance: +24%
T3 Duality Protection: +25%
T3 Strike Chance: +8%"""


def criteria(mode, rows, count=None):
    tab = Mock()
    tab.get_entries_data.return_value = rows
    tab.get_mode.return_value = "ALL" if count is None else "MIN"
    tab.get_min_count.return_value = str(count)
    return Criteria.from_tab(mode, tab)


class Items(unittest.TestCase):
    def test_sections_and_repetitions(self):
        reading = parse_item(ARMOR)
        self.assertEqual([96, 304], [a.value for a in reading.implicits])
        self.assertEqual(7, len(reading.modifiers))
        self.assertEqual([4, 3, 6, 3, 4, 3, None], [a.tier for a in reading.modifiers])
        self.assertEqual(825, reading.modifiers[0].value)
        self.assertFalse(reading.modifiers[1].percent)
        self.assertTrue(reading.modifiers[3].percent)
        self.assertFalse(criteria("attributes", [{"name": "Armor"}]).check(reading.modifiers)[0])

    def test_formats(self):
        for text, expected in [
            ("T7Mana: +440", "T7 mana +440"),
            ("Thunder Damage −4,5% [T6]", "T6 thunder damage -4.5%"),
            ("+1500 Health (Tier 10)", "T10 health +1500"),
            ("T1 Health: 40", "T1 health +40"),
            ("Boss Cione", "boss clone"),
            ("T7 Thunder Realm", "T7 thunder realm"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(str(parse_line(text)), expected)
        self.assertIsNone(parse_line("T7"))
        self.assertIsNone(parse_line("T4 Health +20 T7"))

    def test_values_and_tiers_on_same_line(self):
        target = criteria("attributes", [{"name": "Health", "tier": "T4", "value": "800"},
                                     {"name": "Health Percent", "tier": "6", "value": "31,5%"}])
        self.assertTrue(target.check(parse_item(ARMOR).modifiers)[0])
        self.assertFalse(target.check(parse_tooltip("T4 Health +50\nT6 Health +825\nT6 Health +32%"))[0])

    def test_t7(self):
        exact = criteria("t7", {"mode": "SPECIFIC", "specific_attributes": ["Mana"]})
        self.assertFalse(exact.check(parse_tooltip("T7 Mana Percent +10%\nT7 Mana Regen +4"))[0])
        self.assertTrue(exact.check(parse_tooltip("T7 Mana +120"))[0])
        self.assertTrue(criteria("t7", {"mode": "ANY"}).check(parse_tooltip("T7 Boss Clone"))[0])

    def test_invalid_input(self):
        for rows in ([], [{"name": "Life", "value": "abc"}], [{"name": "Life", "value": "2", "tier": "??"}]):
            with self.assertRaises(ValueError):
                criteria("attributes", rows)
        with self.assertRaises(ValueError):
            parse_item("Implicits\nHealth +400").validate(False, False)
        with self.assertRaises(ValueError):
            parse_item("Modifiers\nT3 Health +12\nT? Mana ?").validate(False, False)

    def test_count_messages(self):
        def message(mode, names, minimum):
            tab = Mock()
            tab.get_entries_data.return_value = [{"name": name} for name in names]
            tab.get_mode.return_value = "MIN"
            tab.get_min_count.return_value = minimum
            with self.assertRaises(ValueError) as error:
                Criteria.from_tab(mode, tab)
            return str(error.exception)

        ring = ["Cooldown Reduction", "Critical Damage", "Penetration"]
        self.assertEqual(message("attributes", ring, "4"),
                         "Você pediu 4 modificadores, mas a lista só tem 3. Mude para 3 ou menos.")
        self.assertEqual(message("dungeon", ["Boss Life"], "2"),
                         "Você pediu 2 modificadores, mas a lista só tem 1. Mude para 1 ou menos.")
        self.assertIn("a partir de 1", message("attributes", ring, "0"))
        self.assertIn("a partir de 1", message("attributes", ring, ""))
        self.assertEqual(message("attributes", [], "4"), "Adicione pelo menos um modificador à lista.")
        self.assertEqual(message("implicits", ["Damage"], "2"),
                         "Você pediu 2 implícitos, mas a lista só tem 1. Mude para 1 ou menos.")

    def test_impossible_dungeon(self):
        with self.assertRaises(ValueError):
            criteria("dungeon", [{"name": f"mod {i}"} for i in range(7)])
        with self.assertRaises(ValueError):
            criteria("dungeon", [{"name": "Boss Life"}, {"name": "boss  life"}])

    def test_health_regen_units(self):
        flat = criteria("attributes", [{"name": "Health Regen", "value": "30"}])
        relative = criteria("attributes", [{"name": "Health Regen", "value": "30%"}])
        self.assertFalse(flat.check(parse_tooltip("T3 Health Regen +32%"))[0])
        self.assertFalse(relative.check(parse_tooltip("T3 Health Regen +112"))[0])

    def test_distinct_matches(self):
        target = criteria("attributes", [{"name": "Mana"}, {"name": "Mana", "tier": "7"}])
        self.assertFalse(target.check(parse_tooltip("T7 Mana +5"))[0])
        self.assertTrue(target.check(parse_tooltip("T7 Mana +5\nT1 Mana +7"))[0])

    def test_compare_for_display(self):
        rows = [{"name": "Health", "value": "800", "tier": "6"}, {"name": "Mana"}, {"name": "Gold"}]
        read = parse_tooltip("T5 Health +742\nT3 Mana +5\nT2 Armor +9")
        self.assertEqual([("health", 0, False), ("mana", 1, True), ("gold", None, False)],
                         [(rule.name, near, ok) for rule, near, ok in criteria("attributes", rows).compare(read)])
        two = criteria("attributes", [{"name": "Mana"}, {"name": "Mana", "tier": "7"}])
        self.assertEqual([(0, True), (None, False)], [r[1:] for r in two.compare(parse_tooltip("T1 Mana +5"))])

    def test_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            doc = dict(kind="item", revision=1, timestamp_ms=time.time_ns() // 1_000_000,
                       modifiers=[dict(name="Mana", value=10.5, tier=7)])
            path.write_text(json.dumps(doc))
            reader = JsonReader(path)
            self.assertEqual(Decimal("10.5"), reader.read().modifiers[0].value)
            repeated = reader.read()
            self.assertTrue(repeated.missing)
            with self.assertRaises(ValueError):
                repeated.validate(False, False)
            for change in (dict(kind="dungeon"), dict(timestamp_ms=0), dict(modifiers=[{"name": "Mana", "tier": True}])):
                path.write_text(json.dumps({**doc, **change}))
                with self.assertRaises(ValueError):
                    JsonReader(path).read()


class DungeonCapture(unittest.TestCase):
    def setUp(self):
        self.reader = OCRReader((200, 350, 540, 780), dungeon=True)
        image = Image.new("RGB", (340, 430))
        for i in range(6):
            y = 60 + i * 57
            image.paste((90, 80, 58), (10, y, 311, y + 1))
        self.reader.engine.capture_region = Mock(return_value=image)
        self.reader.engine.extract_text = Mock()

    def test_button_and_relative_coordinates(self):
        self.reader.engine.extract_text.side_effect = [
            "Reroll Mods", DUNGEON.replace("\n", "\nStat Multiplier: +6%\n")
        ]
        result = self.reader.read()
        result.validate(True, False)
        self.assertEqual((437, 719), result.button)
        self.assertEqual(5, result.modifiers[3].tier)
        self.assertEqual("strike chance", result.modifiers[5].name)

    def test_name_only_realms(self):
        target = criteria("dungeon", [{"name": "Abyss Realm", "required": True}])
        for name in ("Golden Realm", "Abyss Realm", "Iced Realm", "Tar Realm", "Thunder Realm"):
            with self.subTest(name=name):
                text = DUNGEON.replace("T3 Boss Life: +39%", name + "\nStat Multiplier: +30%")
                self.reader.engine.extract_text.side_effect = ["Reroll Mods", text]
                result = self.reader.read()
                result.validate(True, False)
                realm = result.modifiers[0]
                self.assertEqual(realm.name, name.lower())
                self.assertIsNone(realm.tier)
                self.assertIsNone(realm.value)
                self.assertEqual(target.check(result.modifiers)[0], name == "Abyss Realm")
                self.assertTrue(criteria("dungeon", [{"name": name}]).check(result.modifiers)[0])

    def test_iced_realm_second_slot(self):
        text = """TS Dodge Chance: +21%
Stat Multiplier: +10%
Iced Realm
Stat Multiplier: +40%
T3 Boss Life: +33%
Stat Multiplier: +6%
T3 Movement Speed: +47
Stat Multiplier: +6%
T4 Physical Protection: +35%
Stat Multiplier: +12%
T3 Elemental Protection: +24%
Stat Multiplier: +9%"""
        self.reader.engine.extract_text.side_effect = ["Reroll Mods", text]
        result = self.reader.read()
        result.validate(True, False)
        self.assertEqual([21, None, 33, 47, 35, 24], [m.value for m in result.modifiers])
        self.assertEqual([5, None, 3, 3, 4, 3], [m.tier for m in result.modifiers])
        self.assertEqual("iced realm", result.modifiers[1].name)

    def test_boss_clone_fifth_slot(self):
        text = """T3 Dodge Chance: +12%
Stat Multiplier: +6%
T3 Boss Life: +37%
Stat Multiplier: +6%
T3 Monster Damage: +40%
Stat Multiplier: +9%
T4 Boss Damage: +41%
Stat Multiplier: +12%
Boss Clone
Stat Multiplier: +28%
T3 Strike Chance: +6%
Stat Multiplier: +9%"""
        self.reader.engine.extract_text.side_effect = ["Reroll Mods", text]
        result = self.reader.read()
        result.validate(True, False)
        mods = result.modifiers
        self.assertEqual([12, 37, 40, 41, None, 6], [m.value for m in mods])
        self.assertEqual([3, 3, 3, 4, None, 3], [m.tier for m in mods])
        self.assertEqual("boss clone", mods[4].name)
        self.assertTrue(criteria("dungeon", [{"name": "Boss Clone"}]).check(mods)[0])
        self.assertFalse(criteria("dungeon", [{"name": "Abyss Realm"}]).check(mods)[0])

    def test_incomplete_dungeon_ocr(self):
        for line in ("Boss", "Clone", "Boss Clon", "Boss Done", "Boss Clone EA", "Unknown Mod",
                     "T3 Boss Clone", "Boss Clone +28%", "Iced", "Tar", "Thunder", "ig rer", "realm le", "i rr rer", "i rer",
                     "T3 Iced Realm", "Tar Realm +40%", "Golden", "Unknown Realm", "T3 Golden Realm", "Abyss Realm +30%",
                     "Boss Life +39%", "T3 Boss Life", "Stat Multiplier: +30%"):
            with self.subTest(line=line):
                text = DUNGEON.replace("T3 Boss Life: +39%", line)
                self.reader.engine.extract_text.side_effect = ["Reroll Mods", text]
                with self.assertRaises(ValueError):
                    self.reader.read().validate(True, False)

    def test_different_button(self):
        self.reader.engine.extract_text.return_value = "Enter Dungeon"
        result = self.reader.read()
        self.assertIsNone(result.button)
        with self.assertRaises(ValueError):
            result.validate(True, False)


class RerollCase(unittest.TestCase):
    def setUp(self):
        self.engine = AutomationEngine(Mock())
        self.engine.app.root.after.side_effect = lambda delay, callback, *args: callback(*args)
        self.engine.app.root.after_idle.side_effect = lambda callback: callback()
        self.reader = Mock()
        self.dungeon = Reading(parse_tooltip(DUNGEON), button=(547, 473))
        self.target = criteria("dungeon", [{"name": "Boss Life", "required": True},
                                           {"name": "Dodge Chance"}, {"name": "Spell Avoid"}], 2)
        self.miss = Reading(parse_tooltip(DUNGEON.replace("Boss Life", "Boss Damage")), button=(547, 473))
        for name in ("pyautogui", "keyboard", "check_window"):
            mock = patch("src.automation." + name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        clock = patch("src.automation.monotonic", side_effect=count())
        clock.start()
        self.addCleanup(clock.stop)


class Rerolls(RerollCase):
    def run_loop(self, *readings, limit=5):
        self.reader.read.side_effect = readings
        return self.engine._loop("dungeon", self.reader, self.target, 0, 0, limit)[0]

    def test_acceptable_initial_roll(self):
        self.assertTrue(self.run_loop(self.dungeon))
        self.pyautogui.click.assert_not_called()

    def test_final_roll_and_mandatory(self):
        self.assertTrue(self.run_loop(self.miss, self.dungeon, self.dungeon, limit=1))
        self.pyautogui.click.assert_called_once_with(547, 473)
        self.keyboard.press.assert_not_called()

    def test_partial_unverified_and_stale(self):
        for invalid in (Reading(self.miss.modifiers[:5]), Reading(self.miss.modifiers)):
            with self.assertRaises(ValueError):
                self.run_loop(invalid)
        self.pyautogui.click.assert_not_called()
        with self.assertRaisesRegex(ValueError, "não mudou em 3 segundos"):
            self.run_loop(*[self.miss] * 9)
        self.pyautogui.click.assert_called_once()

    def test_incomplete_with_realm_never_clicks(self):
        mods = (parse_line("Golden Realm"), *self.miss.modifiers[1:])
        for invalid in (mods[:-1], mods + mods[:1], (*mods[:-1], parse_line("Movement Speed +48"))):
            with self.assertRaises(ValueError):
                self.run_loop(Reading(invalid, button=(547, 473)))
        self.pyautogui.click.assert_not_called()

    def test_stop_during_read(self):
        def stop():
            self.engine.stop()
            return self.miss
        self.reader.read.side_effect = stop
        self.engine._loop("dungeon", self.reader, self.target, 0, 0, 2)
        self.pyautogui.click.assert_not_called()

    def test_wrong_focus(self):
        self.check_window.side_effect = ValueError("Sem foco")
        with self.assertRaises(ValueError):
            self.run_loop(self.miss)
        self.pyautogui.click.assert_not_called()

    def test_cursor_moved_during_first_read(self):
        self.reader.read.return_value = parse_item(ARMOR)
        self.pyautogui.position.side_effect = [(100, 200), (200, 300)]
        with self.assertRaises(ValueError):
            self.engine._loop("t7", self.reader, criteria("t7", {"mode": "ANY"}), 0, 0, 1)
        self.keyboard.press.assert_not_called()

    def test_item_shift_click(self):
        self.reader.read.side_effect = [parse_item(ARMOR)] + [parse_item("T7 Health +999")] * 2
        self.pyautogui.position.return_value = (100, 200)
        target = criteria("t7", {"mode": "ANY"})
        found, _ = self.engine._loop("t7", self.reader, target, 0, 0, 1)
        self.assertTrue(found)
        self.keyboard.release.assert_called_once_with("shift")
        self.pyautogui.mouseUp.assert_called_once_with(button="left")


class WaitForChange(RerollCase):
    """O item antigo ainda na tela nunca provoca outro clique."""
    bad = parse_item("T3 Health +10")
    other_bad = parse_item("T3 Health +11")
    good = parse_item("T7 Health +999")
    other = parse_item("T7 Health +998")
    gone = Reading((), problem="Nenhum item aberto.", missing=True)
    illegible = Reading((), problem="Linha ilegível.")

    def items(self, *readings, limit=5):
        self.pyautogui.position.return_value = (100, 200)
        self.reader.read.side_effect = readings
        return self.engine._loop("t7", self.reader, criteria("t7", {"mode": "ANY"}), 0, 0, limit)

    def clicks(self):
        return self.pyautogui.mouseDown.call_count

    def test_late_game(self):
        self.assertTrue(self.items(self.bad, self.bad, self.bad, self.good, self.good)[0])
        self.assertEqual(1, self.clicks())

    def test_items_draw_before_click_and_wait_for_current_target(self):
        events = []
        self.engine.app.show_progress.side_effect = lambda mode, mods, *args: events.append(mods[0].value)
        self.engine.app.root.after_idle.side_effect = lambda callback: (events.append("draw"), callback())
        self.pyautogui.mouseDown.side_effect = lambda **kwargs: events.append("click")
        self.pyautogui.position.return_value = (100, 200)
        self.reader.read.side_effect = [self.bad, self.bad, self.good, self.good]
        rule = criteria("attributes", [{"name": "Health", "value": "999"}])
        self.assertTrue(self.engine._loop("attributes", self.reader, rule, 0, 0, 5)[0])
        self.assertEqual(events, [10, "draw", "click", 999, "draw"])

    def test_never_changes(self):
        with self.assertRaisesRegex(ValueError, "iguais em 5 rolls seguidos.*use a aba Implícitos"):
            self.items(*[self.bad] * 99, limit=50)
        self.assertEqual(5, self.clicks())

    def test_same_roll_again_keeps_rolling(self):
        """O material foi usado e o sorteio saiu igual."""
        def rolls():
            for item in (self.bad, self.bad, self.bad, self.other_bad, self.other_bad, self.good):
                clicks = self.clicks()
                while self.clicks() == clicks:
                    yield item
        self.assertEqual((True, "Alvo encontrado após 5 reroll(s)."), self.roll(rolls()))
        self.assertEqual(5, self.clicks())

    def test_unique_item_may_repeat_more(self):
        """Só o valor rola: com poucos valores possíveis, repetir é comum."""
        def rolls(times, last):
            for item in [parse_item("Damage Reduction +3%")] * times + [last]:
                clicks = self.clicks()
                while self.clicks() == clicks:
                    yield item
        rule = criteria("attributes", [{"name": "Damage Reduction", "value": "5"}])
        self.pyautogui.position.return_value = (100, 200)
        self.reader.read.side_effect = rolls(15, parse_item("Damage Reduction +5%"))
        self.assertTrue(self.engine._loop("attributes", self.reader, rule, 0, 0, 50)[0])
        self.reader.read.side_effect = rolls(16, parse_item("Damage Reduction +5%"))
        with self.assertRaisesRegex(ValueError, "iguais em 15 rolls seguidos"):
            self.engine._loop("attributes", self.reader, rule, 0, 0, 50)

    def test_implicits_roll_with_the_modifiers_still(self):
        """O material dos implícitos não mexe nos modificadores, e o contrário também vale."""
        def item(value):
            return Reading(parse_tooltip("T3 Health +10"), parse_tooltip(f"Physical Damage +{value}%"), implicit=True)

        def rolls(*values):
            for value in values:
                clicks = self.clicks()
                while self.clicks() == clicks:
                    yield item(value)
        rule = criteria("implicits", [{"name": "Physical Damage", "value": "350%"}])
        self.pyautogui.position.return_value = (100, 200)
        self.reader.read.side_effect = rolls(*range(301, 330), 355)
        self.assertEqual((True, "Alvo encontrado após 29 reroll(s)."),
                         self.engine._loop("implicits", self.reader, rule, 0, 0, 50))
        self.reader.read.side_effect = rolls(*[301] * 99)
        with self.assertRaisesRegex(ValueError, "implícitos continuaram iguais em 15.*use a aba Modificadores"):
            self.engine._loop("implicits", self.reader, rule, 0, 0, 50)

    def roll(self, readings):
        self.pyautogui.position.return_value = (100, 200)
        self.reader.read.side_effect = readings
        return self.engine._loop("t7", self.reader, criteria("t7", {"mode": "ANY"}), 0, 0, 20)

    def test_same_count_restarts_after_a_change(self):
        def rolls():
            for item in [self.bad] * 5 + [self.other_bad] * 5 + [self.good]:
                clicks = self.clicks()
                while self.clicks() == clicks:
                    yield item
        self.assertTrue(self.roll(rolls())[0])

    def test_same_roll_counts_for_the_limit(self):
        self.assertFalse(self.items(*[self.bad] * 99, limit=2)[0])
        self.assertEqual(2, self.clicks())

    def test_stale_json_never_clicks_again(self):
        with self.assertRaisesRegex(ValueError, "não mudou em 3 segundos"):
            self.items(*[replace(self.bad, confirmed=True)] * 9)
        self.assertEqual(1, self.clicks())

    def test_disagreement(self):
        """Enquanto as leituras não se repetem, espera sem clicar. No prazo, para."""
        with self.assertRaisesRegex(ValueError, "Leituras diferentes"):
            self.items(self.bad, *[self.good, self.other] * 9)
        self.assertEqual(1, self.clicks())

    def test_half_drawn_roll_is_read_again(self):
        self.assertTrue(self.items(self.bad, self.other_bad, self.good, self.good)[0])
        self.assertEqual(1, self.clicks())

    def test_box_blinks(self):
        self.assertTrue(self.items(self.bad, self.gone, self.good, self.good)[0])
        self.assertEqual(1, self.clicks())

    def test_illegible_after_click(self):
        self.assertTrue(self.items(self.bad, self.illegible, self.good, self.good)[0])
        self.assertEqual(1, self.clicks())

    def test_still_illegible_after_click(self):
        with self.assertRaisesRegex(ValueError, "ilegível"):
            self.items(self.bad, *[self.illegible] * 9)
        self.assertEqual(1, self.clicks())

    def test_stop_while_waiting(self):
        readings = iter([self.bad, self.bad])

        def read():
            reading = next(readings)
            if self.clicks():
                self.engine.stop()
            return reading
        self.pyautogui.position.return_value = (100, 200)
        self.reader.read.side_effect = read
        self.assertEqual((False, "Parado"),
                         self.engine._loop("t7", self.reader, criteria("t7", {"mode": "ANY"}), 0, 0, 5))
        self.assertEqual(1, self.clicks())

    def test_json_single_read(self):
        self.assertTrue(self.items(self.bad, replace(self.good, confirmed=True))[0])
        self.assertEqual(2, self.reader.read.call_count)

    def test_mouse_moved_between_rolls(self):
        self.pyautogui.position.side_effect = [(100, 200)] * 3 + [(101, 200)]
        with self.assertRaisesRegex(ValueError, "mouse saiu do lugar"):
            self.items(self.bad, self.other_bad, self.other_bad)
        self.assertEqual(1, self.clicks())
