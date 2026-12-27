"""Dados das telas: presets antigos, nomes desconhecidos e fonte de leitura."""
import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.catalog import (
    DUNGEON_NAMES, IMPLICIT_NAMES, ITEM_KINDS, ITEM_NAMES, implicit_kind, item_kind, new_names, same_words, unknown_names
)
from src.config import AUTO, CUSTOM_SPEED, MANUAL, capture_source, speed_name
from src.presets import PresetManager


class Names(unittest.TestCase):
    def test_every_implicit_has_a_colour(self):
        self.assertEqual(len(IMPLICIT_NAMES), len(set(IMPLICIT_NAMES)))
        for name in (*IMPLICIT_NAMES, "Critical Damage", "Chaos Damage"):
            self.assertIsNotNone(implicit_kind(name), name)
        self.assertEqual(("attack", "unique"), (implicit_kind("Damage"), item_kind("Damage")))

    def test_item_kinds(self):
        """O total em defesa e a recuperação em suporte. Cada nome tem um tipo só."""
        self.assertEqual(len(ITEM_NAMES), len(set(ITEM_NAMES)))
        self.assertEqual({"attack", "defense", "support", "attributes", "unique"}, set(ITEM_KINDS))
        for kind, names in (("defense", ("Health", "Health %", "Mana", "Mana Percent", "Energy Shield")),
                            ("support", ("Health Regen", "Energy Shield on Hit", "Mana on Kill", "quick heal")),
                            ("attack", ("Suppression Chance", "Harvest Chance")), (None, ("Inventado", ""))):
            for name in names:
                self.assertEqual(kind, item_kind(name), name)

    def test_unknown_names(self):
        rows = [{"name": "Helth"}, {"name": "health %"}, {"name": "Mana"}]
        self.assertEqual([("Helth", "Health")], unknown_names(rows, ITEM_NAMES, set()))
        self.assertEqual([], unknown_names(rows, ITEM_NAMES, {"helth"}))

    def test_t7_names_checked(self):
        self.assertEqual([("helth", "Health")], unknown_names(["helth", "mana"], ITEM_NAMES, set()))

    def test_encyclopedia_names_are_known_and_distinct(self):
        names = ["Basic Spells", "Chill Chance", "Cooldown Reduction", "Cost Reduction", "Duality Spells",
                 "Elemental Penetration", "Energy Shield on Block", "Ignite Chance", "Mastery", "Physical Spells",
                 "Shock Chance"]
        self.assertEqual([], unknown_names(names, ITEM_NAMES, set()))
        for a in ITEM_NAMES:
            self.assertEqual([a], [b for b in ITEM_NAMES if same_words(a, b)])

    def test_unique_item_names(self):
        """Afixos vistos nos itens únicos."""
        for name in ("Added Adaptive Damage", "Ailments Chance", "Brute Damage", "Damage", "Damage Reduction",
                     "Earth Damage", "Lightning Spells", "Penetration"):
            self.assertEqual("unique", item_kind(name), name)
        for name in ("Magic Damage", "Lightning Damage"):  # só saem em Implicits, que nunca mudam
            self.assertNotIn(name, ITEM_NAMES)

    def test_learning(self):
        self.assertEqual(["Lava Walk"], new_names(["lava walk", "health", "healtn"], ITEM_NAMES))

    def test_learns_names_close_to_known(self):
        known = ["Energy Shield on Kill", "Added Physical Damage"]
        self.assertEqual(["Energy Shield On Hit", "Added Elemental Damage"],
                         new_names(["energy shield on hit", "added elemental damage", "energy shleld on kill"], known))

    def test_saved_names_do_not_repeat_the_list(self):
        from src.app import GameAutomation
        app = Mock(names={"item": list(ITEM_NAMES)}, learned={"item": []})
        GameAutomation.add_names(app, "item", ["Health On Kill", "Lava Walk"])
        self.assertEqual([*ITEM_NAMES, "Lava Walk"], app.names["item"])
        self.assertEqual(["Lava Walk"], app.learned["item"])


class Presets(unittest.TestCase):
    def test_values_presets_move_without_losing_any(self):
        """A aba Valores virou parte de Modificadores."""
        health, mana = [{"name": "Health", "value": "800"}], [{"name": "Mana", "value": "100"}]
        kept = {"attributes": mana, "mode": "MIN", "min_count": "1"}
        moved = {"attributes": health, "mode": "ALL", "min_count": "3"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "presets.json"
            path.write_text(json.dumps({"values": {"Preset 1": health, "Arco": health, "Vazio": []},
                                        "search": {"Preset 1": kept, "Arco": {"attributes": []}}, "t7": {}}), "utf8")
            manager = PresetManager(str(path))
            for _ in range(2):
                manager.move_values_presets()
                saved = manager.load_all_presets()
                self.assertEqual({"Preset 1": kept, "Preset 1 (Valores)": moved, "Arco": moved}, saved["search"])
                self.assertNotIn("values", saved)
            for _ in range(2):
                manager.keep_preset("search", "Preset 1", moved)
            self.assertEqual(moved, manager.get_preset("search", "Preset 1 (cópia)"))
            self.assertEqual(4, len(manager.get_preset_names("search")))


class Source(unittest.TestCase):
    def test_speed_of_saved_times(self):
        for times, name in ((("0.4", "20"), "Segura"), (("0,20", "20"), "Rápida"), (("0.05", "20"), "Máxima"),
                            (("0.2", "80"), CUSTOM_SPEED), (("", "abc"), CUSTOM_SPEED)):
            with self.subTest(times=times):
                self.assertEqual(name, speed_name(*times))

    def test_missing_capture_mode_is_auto(self):
        self.assertEqual(AUTO, capture_source({"source": "OCR", "regions": {"item": [1, 2, 3, 4]}}))
        self.assertEqual(MANUAL, capture_source({"source": "OCR", "capture_mode": "manual"}))
        self.assertEqual("JSON", capture_source({"source": "JSON", "json_path": "a.json"}))
        self.assertEqual(AUTO, capture_source({"source": "JSON"}))


class Rows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import customtkinter as ctk
        from src.ui.icons import kind_badge
        kind_badge.cache_clear()  # os selos guardados são da janela de outro teste
        try:
            cls.root = ctk.CTk()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc))
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def tab(self, kind):
        app = Mock()
        app.names = {"item": list(ITEM_NAMES), "dungeon": list(DUNGEON_NAMES),
                     "implicit": list(IMPLICIT_NAMES)}
        return kind(self.root, app)

    def test_legacy_row_round_trip(self):
        from src.ui.tabs import ImplicitsTab, SearchTab
        old = [{"name": "Health", "value": "800", "tier": "6"}]
        for kind in (ImplicitsTab, SearchTab):
            with self.subTest(tab=kind.__name__):
                tab = self.tab(kind)
                tab.load_data({"attributes": old})
                saved = tab.get_entries_data()
                self.assertEqual("exact" if tab.has_tier else None, saved[0].get("tier_mode"))
                tab.load_data({"attributes": saved})
                self.assertEqual(saved, tab.get_entries_data())

    def test_new_row_default(self):
        from src.ui.tabs import SearchTab
        row = self.tab(SearchTab).entries[0]
        row.set_name("Health")
        self.assertNotIn("tier_mode", row.to_dict())
        row.tier_entry.insert(0, "6")
        self.assertEqual("min", row.to_dict()["tier_mode"])

    def test_suggestions_while_typing(self):
        from src.ui.tabs import DungeonTab
        row = self.tab(DungeonTab).entries[0]
        row.set_name("realm")
        self.assertEqual(["Abyss Realm", "Golden Realm", "Iced Realm", "Tar Realm", "Thunder Realm"],
                         row.show_suggestions())
        row.choose("Tar Realm")
        self.assertEqual({"name": "Tar Realm", "required": False}, row.to_dict())
