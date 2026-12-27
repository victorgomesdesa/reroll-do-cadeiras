"""Janela, painel e configuração. O app inteiro é montado, sem atalhos globais nem cliques."""
import tkinter as tk
import unittest
from unittest.mock import MagicMock, Mock, patch

from src.attributes import Criteria, parse_tooltip
from src.config import THEME
from src.readers import Reading
from src.ui.icons import kind_badge
from src.ui.panel import panel_position

SAVED = {
    "regions": {"item": [1, 2, 301, 402]}, "source": "OCR", "capture_mode": "auto",
    "attributes": [{"name": "Health", "value": "800", "tier": "6", "tier_mode": "exact"}],
    "search_attributes": [{"name": "Mana", "value": "", "required": True}],
    "dungeon_attributes": [{"name": "Golden Realm", "required": False}, {"name": "Boss Clone", "required": True}],
    "t7_config": {"mode": "SPECIFIC", "specific_attributes": ["mana", "health"]},
    "delay": "0.5", "click_delay": "30", "max_attempts": "77", "active_tab": 3,
    "min_attributes_mode": "ALL", "min_attributes_count": "3",
    "dungeon_min_mode": "MIN", "dungeon_min_count": "2",
    "hotkeys": {"region": "F1", "test": "F3", "start": "F7", "stop": "F6"},
}


class Position(unittest.TestCase):
    area, size = (1920, 0, 3840, 1080), (320, 200)

    def test_farthest_corner(self):
        self.assertEqual((1936, 16), panel_position(self.area, self.size, (3700, 1000)))
        self.assertEqual((3504, 864), panel_position(self.area, self.size, (2000, 100)))

    def test_saved_place_unless_under_the_mouse(self):
        self.assertEqual((-500, 40), panel_position(self.area, self.size, (3700, 1000), [-500, 40]))
        self.assertEqual((1936, 16), panel_position(self.area, self.size, (3700, 1000), [3600, 900]))

    def test_never_under_the_mouse(self):
        for mouse in [(x, y) for x in range(0, 1025, 64) for y in range(0, 769, 64)]:
            x, y = panel_position((0, 0, 1024, 768), self.size, mouse)
            self.assertFalse(x <= mouse[0] < x + 320 and y <= mouse[1] < y + 200, mouse)


class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import customtkinter as ctk
        kind_badge.cache_clear()  # os selos guardados são da janela de outro teste
        try:
            cls.root = ctk.CTk()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc))
        cls.config, presets = Mock(), MagicMock()
        cls.config.load_config.return_value = SAVED
        presets.get_preset_names.return_value = ["Preset 1"]
        cls.patches = [patch("src.app.keyboard"), patch("src.app.messagebox"), patch("src.app.winsound"),
                       patch("src.app.ConfigManager", return_value=cls.config),
                       patch("src.app.PresetManager", return_value=presets),
                       patch("src.app.find_game", side_effect=ValueError("Abra o VisionOT")),
                       patch("src.app.GameAutomation._check_updates_auto")]
        for p in cls.patches:
            p.start()
        from src.app import GameAutomation
        cls.app = GameAutomation(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
        for p in cls.patches:
            p.stop()

    def tearDown(self):
        self.app.is_running = False
        self.app.panel.hide()

    def texts(self, widget):
        found = [widget.cget("text")] if hasattr(widget, "_text") else []
        return found + [t for child in widget.winfo_children() for t in self.texts(child)]

    def test_uninstall_only_after_confirming(self):
        from src.ui.dialogs import UninstallDialog
        with patch("src.app.folder") as folder, patch("src.app.UninstallDialog") as dialog, \
                patch.object(self.root, "wait_window"), patch.object(self.root, "destroy") as destroy:
            folder.FolderError = ValueError
            dialog.return_value.result = None
            self.app._uninstall()
            folder.uninstall.assert_not_called()
            destroy.assert_not_called()
            self.app.is_running = True
            dialog.return_value.result = False
            self.app._uninstall()
            folder.uninstall.assert_not_called()
            self.app.is_running = False
            folder.uninstall.return_value = []
            self.app._uninstall()
            folder.uninstall.assert_called_once_with(False)
            destroy.assert_called_once()
        real = UninstallDialog(self.root, "C:/Reroll do Cadeiras")
        self.assertFalse(real.delete_data.get(), "os presets só saem se a pessoa marcar")
        self.assertIsNone(real.result)
        real._confirm()
        self.assertIs(False, real.result)

    def test_speed(self):
        app = self.app
        app.show_page("settings")
        self.assertEqual("Personalizada", app.speed.get())  # os tempos salvos não são os de nenhuma velocidade
        self.assertEqual("0.5", app.delay_var.get())
        self.assertTrue(app.speed_fields.winfo_manager())
        app._change_speed("Rápida")
        self.assertEqual(("0.2", "20"), (app.delay_var.get(), app.click_delay_var.get()))
        self.assertFalse(app.speed_fields.winfo_manager())
        app._change_speed("Personalizada")
        self.assertEqual("0.2", app.delay_var.get())
        self.assertTrue(app.speed_fields.winfo_manager())
        app.delay_var.set("0.5")
        app.click_delay_var.set("30")

    def setUp(self):
        self.app.tab_search.load_data({"attributes": SAVED["attributes"]})

    def test_values_tab_joins_modifiers(self):
        """Abre a aba que estava em uso e guarda a outra em um preset."""
        values = {"attributes": SAVED["attributes"], "mode": "ALL", "min_count": "3"}
        search = {"attributes": SAVED["search_attributes"], "mode": "MIN", "min_count": "1"}
        keep = self.app.preset_manager.keep_preset
        for tab, shown, kept, name in ((0, values, search, "Atributos (anterior)"),
                                       (1, search, values, "Valores (anterior)")):
            keep.reset_mock()
            self.assertEqual(shown, self.app._merge_values_tab({**SAVED, "active_tab": tab}, search))
            keep.assert_called_once_with("search", name, kept)
        keep.reset_mock()
        self.assertEqual(values, self.app._merge_values_tab(SAVED, {**search, "attributes": []}))
        self.assertEqual(search, self.app._merge_values_tab({"attributes": []}, search))
        keep.assert_not_called()

    def test_active_tab_of_old_config(self):
        self.addCleanup(setattr, self.config.load_config, "return_value", SAVED)
        for config, page in (({**SAVED, "active_tab": 0}, "attributes"),
                             ({**SAVED, "active_tab": 0, "implicit_attributes": [{"name": "Damage", "value": "50%"}]},
                              "implicits")):
            self.config.load_config.return_value = config
            self.app.load_config()
            self.assertEqual(page, self.app.mode)
        self.assertEqual("Damage", self.app.tab_implicits.entries[0].get_name())
        self.assertEqual("Pronto para iniciar", self.app.status_label.cget("text"))

    def test_implicits_tab_compares_only_implicits(self):
        self.app.show_page("implicits")
        self.app.tab_implicits.load_data({"attributes": [{"name": "Damage", "value": "80%"}]})
        reading = Reading(parse_tooltip("Penetration +5%"), parse_tooltip("Damage +77%\nCrystal Focus +10"), implicit=True)
        with patch.object(self.app, "_reader", return_value=Mock(read=Mock(return_value=reading))):
            self.app.test_capture_detailed()
            self.app.test_capture_detailed()
        entries = self.app.tab_implicits.get_entries_data()
        self.assertEqual([(r["name"], r["value"]) for r in entries], [("Damage", "80%"), ("Crystal Focus", "10")])
        self.assertIn("Crystal Focus", self.app.learned["implicit"])
        texts = self.texts(self.app.tab_implicits.card.rows)
        for text in ("Damage", "+77%", "não atende", "Crystal Focus"):
            self.assertIn(text, texts)
        self.assertNotIn("Penetration", texts)
        next_item = Reading((), parse_tooltip("Damage +40%\nAll Spells +5"), implicit=True)
        self.app._show_test("implicits", self.app.tab_implicits, lambda: next_item)
        entries = self.app.tab_implicits.get_entries_data()
        self.assertEqual([(r["name"], r["value"]) for r in entries], [("Damage", "80%"), ("All Spells", "5")])
        self.assertIn("Crystal Focus", self.app.learned["implicit"])

    def test_toggle_attribute_from_reading(self):
        tab = self.app.tab_search
        previous = tab.get_entries_data()
        self.addCleanup(tab.load_data, {"attributes": previous})
        self.addCleanup(tab.card.clear)
        tab.load_data({"attributes": []})
        tab.card.show([("Mana", "+15%", "T4", None)], implicits=[("Health", "+100")])
        self.assertEqual(len(tab.card.actions), 1)
        _, action = tab.card.actions[0]
        action.invoke()
        self.assertEqual(tab.get_entries_data(), [
            {"name": "Mana", "value": "15%", "tier": "4", "tier_mode": "min", "required": False}])
        self.assertEqual(action.cget("text"), "−")
        action.invoke()
        self.assertEqual(tab.get_entries_data(), [])
        self.assertEqual(action.cget("text"), "+")

    def test_toggle_implicit_from_reading(self):
        tab = self.app.tab_implicits
        self.addCleanup(tab.load_data, {"attributes": tab.get_entries_data()})
        self.addCleanup(tab.card.clear)
        tab.load_data({"attributes": []})
        tab.card.show([("Physical Damage", "+301%", "", None), ("Ranged Damage", "+222", "", None)])
        tab.card.actions[0][1].invoke()
        self.assertEqual([{"name": "Physical Damage", "value": "301%", "required": False}], tab.get_entries_data())
        self.assertEqual(["−", "+"], [action.cget("text") for _, action in tab.card.actions])

    def test_old_config_round_trip(self):
        self.app.load_config()
        self.app.show_page("dungeon")
        self.app.save_config()
        saved = self.config.save_config.call_args[0][0]
        self.assertNotIn("attributes", saved)  # a aba Valores não existe mais
        self.assertEqual([], saved["implicit_attributes"])
        for key, value in SAVED.items():
            if key == "attributes":
                continue
            with self.subTest(key=key):
                got = saved[key]
                if key == "search_attributes":
                    got = [{k: v for k, v in row.items()} for row in got]
                self.assertEqual(value, got)

    def test_pages(self):
        for name in ("implicits", "attributes", "t7", "dungeon"):
            self.app.show_page(name)
            self.root.update_idletasks()
            self.assertEqual(name, self.app._mode()[0])
            self.assertTrue(self.app.bar.winfo_manager())
        self.app.show_page("settings")
        self.assertFalse(self.app.bar.winfo_manager())
        self.assertEqual("dungeon", self.app._mode()[0])
        self.app.show_page("skill")
        self.assertEqual((None, None), self.app._mode())

    def test_ready_only_with_a_target(self):
        self.app.show_page("attributes")
        self.assertEqual("Pronto para iniciar", self.app.status_label.cget("text"))
        row = self.app.tab_search.entries[0]
        row.set_name("")
        row.value_entry.delete(0, "end")
        self.app.refresh_ready()
        self.assertEqual("Falta configurar", self.app.status_label.cget("text"))
        self.app.tab_search.load_data({"attributes": SAVED["attributes"]})

    def test_preset_actions_keep_the_name(self):
        selector = self.app.tab_search.preset_selector
        selector.set_selected("Preset 1")
        selector.on_delete = Mock()
        selector.combo.set(selector.DELETE)
        selector._choose(selector.DELETE)
        selector.on_delete.assert_called_once_with()
        self.assertEqual("Preset 1", selector.get_selected())

    def test_reading_card(self):
        self.app.show_page("attributes")
        reading = Reading(parse_tooltip("T5 Health +742\nT3 Mana +5"))
        with patch.object(self.app, "_reader", return_value=Mock(read=Mock(return_value=reading))):
            self.app.test_capture_detailed()
        texts = self.texts(self.app.tab_search.card.rows)
        for text in ("Health", "+742", "T5", "não atende", "Mana", "fora do alvo"):
            self.assertIn(text, texts)

    def test_clear_reading(self):
        self.app.show_page("attributes")
        card = self.app.tab_search.card
        card.show([("Health", "+742", "T5", "ok")])
        self.root.update()
        self.assertTrue(card.clear_button.winfo_manager())
        card.clear_button.invoke()
        self.root.update()
        self.assertFalse(card.clear_button.winfo_manager())
        self.assertNotIn("Health", self.texts(card.rows))
        self.assertTrue(any("Nenhuma leitura" in text for text in self.texts(card.rows)))

    def test_menu_highlight_and_click(self):
        self.app.show_page("attributes")
        top, bottom = self.app.menus
        scale = top._get_widget_scaling()
        self.assertEqual(("item", "item"), (top.selected, bottom.selected))
        self.root.update()
        for menu in (top, bottom):  # as opções inteiras, sem uma empurrar a outra
            self.assertEqual((round(menu._desired_width * scale), round(menu._desired_height * scale)),
                             (menu.canvas.winfo_width(), menu.canvas.winfo_height()))

        def at(x, y):
            return Mock(x=x * scale, y=y * scale)

        self.assertEqual(["item", "dungeon", "skill"], [top.item_at(60 * scale, y * scale) for y in (20, 70, 115)])
        self.assertIsNone(top.item_at(60 * scale, 48 * scale))  # entre duas opções
        self.assertIsNone(top.item_at(3 * scale, 20 * scale))
        plain = top._render(1)
        top.hover("dungeon")
        self.assertNotEqual(plain.tobytes(), top._render(1).tobytes())
        self.assertEqual("hand2", str(top.canvas.cget("cursor")))
        top.hover("item")  # a selecionada não ganha relevo
        self.assertEqual(plain.tobytes(), top._render(1).tobytes())
        top.hover(None)
        self.assertEqual("", str(top.canvas.cget("cursor")))
        top._click(at(60, 70))
        self.assertEqual(("dungeon", "dungeon"), (self.app.mode, top.selected))
        bottom._click(at(60, 20))
        self.assertEqual("settings", bottom.selected)
        top._click(at(60, 20))
        self.assertEqual(("attributes", "item"), (self.app.mode, top.selected))

    def test_item_modifiers_show_their_kind(self):
        self.app.show_page("attributes")
        row = self.app.tab_search.entries[0]
        old = row.get_name()

        def shown():
            return row.name_entry.cget("text_color"), row.badge.cget("image")

        for name, kind in (("Physical Damage", "attack"), ("health %", "defense"), ("Gold", "support"),
                           ("Strength", "attributes"), ("Penetration", "unique"), ("Inventado", None)):
            with self.subTest(name=name):
                row.set_name(name)
                self.assertEqual((THEME[kind or "text"], kind_badge(kind)), shown())
        row.name_entry.set("Mana Regen")  # digitado
        row.show_suggestions()
        self.assertEqual((THEME["support"], kind_badge("support")), shown())
        row.choose(old)
        card = self.app.tab_search.card
        card.show([("Haste On Use", "+4%", "T3", "ok")])
        self.assertIn(THEME["support"], [w.cget("text_color") for w in card.rows.winfo_children()[0].winfo_children()])
        card.clear()

    def test_dungeon_modifiers_have_no_kind(self):
        """Movement Speed e as proteções existem nos dois, mas na dungeon são dos monstros."""
        tab = self.app.tab_dungeon
        self.assertIsNone(tab.entries[0].badge)
        tab.card.show([("Movement Speed", "+4%", "T3", "ok")])
        self.assertNotIn(THEME["support"], [w.cget("text_color") for w in tab.card.rows.winfo_children()[0].winfo_children()])
        tab.card.clear()

    def test_marking_replaces_the_last_reading(self):
        self.app.show_page("attributes")
        old, new = (Reading(parse_tooltip(text)) for text in ("T5 Health +742", "T3 Gold +22%"))
        with patch.object(self.app, "_reader", return_value=Mock(read=Mock(return_value=old))):
            self.app.test_capture_detailed()
        self.app.region = (10, 10, 60, 60)
        with patch("src.app.OCRReader") as reader:
            reader.return_value.read_marked.return_value = new
            self.app._read_marked("imagem", (0, 0))
        reader.return_value.read_marked.assert_called_once_with("imagem", (0, 0))
        texts = self.texts(self.app.tab_search.card.rows)
        self.assertIn("Gold", texts)
        self.assertNotIn("+742", texts)

    def test_incomplete_reading_is_not_compared(self):
        self.app.show_page("attributes")
        reading = Reading(parse_tooltip("T5 Health +842"), problem="Há linhas de Modifiers ilegíveis.")
        with patch.object(self.app, "_reader", return_value=Mock(read=Mock(return_value=reading))):
            self.app.test_capture_detailed()
        texts = self.texts(self.app.tab_search.card.rows)
        self.assertIn("não comparado", texts)
        self.assertNotIn("fora do alvo", texts)

    def test_implicits_are_shown_but_not_compared(self):
        self.app.show_page("attributes")
        reading = Reading(parse_tooltip("Penetration +5%"), parse_tooltip("Damage +77%"))
        with patch.object(self.app, "_reader", return_value=Mock(read=Mock(return_value=reading))):
            self.app.test_capture_detailed()
        rows = [self.texts(row) for row in self.app.tab_search.card.rows.winfo_children()]
        first = [next(text for text in row if text not in ("", "+", "−")) for row in rows if any(row)]
        self.assertLess(first.index("Penetration"), first.index("Implícitos"))
        self.assertEqual("Damage", first[-1])
        self.assertIn("+77%", rows[-1])
        self.assertFalse({"atende", "não atende", "fora do alvo"} & set(rows[-1]), rows[-1])

    def test_panel_during_and_after(self):
        self.app.show_page("attributes")
        tab = Mock(get_entries_data=Mock(return_value=[{"name": "Health", "value": "800"},
                                                       {"name": "Gold", "value": "1"}]))
        self.app.is_running = True
        self.app.panel.start(100, "F6")
        self.app.show_progress("attributes", parse_tooltip("T5 Health +842\nT3 Mana +5"),
                               Criteria.from_tab("attributes", tab), 37, 100)
        self.root.update()
        texts = self.texts(self.app.panel)
        for text in ("Rolando", "37 de 100", "Health", "+842 T5", "Gold", "não saiu"):
            self.assertIn(text, texts)
        self.assertTrue(self.app.panel.stop_button.winfo_ismapped())
        self.app.finish(False, "O roll não mudou em 3 segundos.")
        self.root.update()
        self.assertFalse(self.app.is_running)
        self.assertFalse(self.app.panel.stop_button.winfo_ismapped())
        self.assertEqual("Parou", self.app.panel.title_label.cget("text"))
        self.assertIn("aperte F7", self.app.panel.note.cget("text"))
        self.assertEqual("37 de 100", self.app.panel.count_label.cget("text"))

    def test_user_stop(self):
        self.app.is_running = True
        self.app.panel.start(100, "F6")
        self.app.stop_automation()
        self.assertEqual("Parado", self.app.panel.title_label.cget("text"))
        self.app.panel.hide()
        self.app.stop_automation()
        self.assertFalse(self.app.panel.visible)

    def registered(self):
        """Teclas que o app deixou ligadas no Windows."""
        import src.app
        src.app.keyboard.add_hotkey.reset_mock()
        self.app.setup_global_hotkeys()
        return [call.args[0] for call in src.app.keyboard.add_hotkey.call_args_list]

    def dialog(self):
        from src.ui.dialogs import HotkeySettingsDialog
        saved = Mock()
        dialog = HotkeySettingsDialog(self.root, self.app.hotkeys, saved)
        self.addCleanup(lambda: dialog.window.winfo_exists() and dialog.window.destroy())
        return dialog, saved

    def test_blank_hotkeys_register_nothing(self):
        before = self.app.hotkeys
        skill = self.app.tab_skill_spam.hotkey_entry
        self.addCleanup(lambda: (setattr(self.app, "hotkeys", before), self.app._update_hotkey_labels(),
                                 skill.delete(0, "end"), skill.insert(0, "F8")))
        self.assertEqual(["f1", "f3", "f7", "f6", "f8"], self.registered())
        self.app.hotkeys = {**before, "start": "", "stop": ""}
        self.assertEqual(["f1", "f3", "f8"], self.registered())
        self.app.hotkeys = dict.fromkeys(before, "")
        self.app.tab_skill_spam.load_data({"skills": [], "hotkey": ""})
        self.assertEqual([], self.registered())
        self.app._setup_local_hotkeys(True)
        self.app._setup_local_hotkeys(False)
        self.app._update_hotkey_labels()
        self.app.show_page("attributes")
        self.assertEqual("Iniciar", self.app.start_button.cget("text"))
        self.assertEqual("Atalho Iniciar desligado", self.app.status_label.cget("text"))
        self.app.save_config()
        saved = self.config.save_config.call_args[0][0]
        self.assertEqual(dict.fromkeys(before, ""), saved["hotkeys"])
        self.assertEqual("", saved["skill_spam_config"]["hotkey"])

    def test_dialog_accepts_blank_and_refuses_repeated(self):
        with patch("src.ui.dialogs.messagebox"):
            window, saved = self.dialog()
            window.hotkey_vars["test"].set("F7")
            window._save()
            saved.assert_not_called()
            window._clear_all()
            window._save()
            saved.assert_called_once_with(dict.fromkeys(("region", "test", "start", "stop"), ""))

    def test_dialog_cancel_keeps_the_keys(self):
        window, saved = self.dialog()
        window._clear_all()
        window._on_close()
        saved.assert_called_once_with(self.app.hotkeys)

    def test_icon_has_every_windows_size_and_is_used(self):
        from PIL import Image
        from src.config import get_icon_path
        from src.ui.components import set_icon
        with Image.open(get_icon_path()) as icon:
            self.assertLessEqual({(n, n) for n in (16, 24, 32, 48, 64, 256)}, set(icon.info["sizes"]))
        window = Mock()
        set_icon(window)
        window.iconbitmap.assert_called_once_with(get_icon_path())
        self.assertTrue(self.root._iconbitmap_method_called)

    def update_dialog(self, **info):
        from src.ui.dialogs import UpdateDialog
        accepted = Mock()
        notes = "## Novidades\n- Use **Ajustes** e a `pasta`.\n\nVeja a [1.2.8](https://exemplo.com/x).\n" + "- linha\n" * 60
        dialog = UpdateDialog(self.root, {"version": "9.9.9", "release_notes": notes, "html_url": "https://exemplo.com",
                                          "download_url": "https://exemplo.com/App.exe", **info}, accepted)
        self.addCleanup(lambda: dialog.window.winfo_exists() and dialog.window.destroy())
        self.root.update()
        return dialog, accepted

    def test_update_shows_full_notes_without_marks(self):
        dialog, accepted = self.update_dialog()
        texts = self.texts(dialog.window)
        for text in ("Versão 9.9.9 disponível", "Novidades", "Use Ajustes e a pasta.", "Veja a 1.2.8.",
                     "Atualizar agora", "Agora não"):
            self.assertIn(text, texts)
        self.assertEqual(60, texts.count("linha"))
        accepted.assert_not_called()
        dialog._accept()
        accepted.assert_called_once_with("https://exemplo.com/App.exe")

    def test_update_without_exe_opens_the_page(self):
        dialog, accepted = self.update_dialog(download_url=None, release_notes=None)
        self.assertIn("Abrir página", self.texts(dialog.window))
        with patch("src.ui.dialogs.webbrowser") as browser:
            dialog._accept()
        browser.open.assert_called_once_with("https://exemplo.com")
        accepted.assert_not_called()

    def test_update_progress_and_restart(self):
        from src.ui.dialogs import UpdateProgressDialog
        dialog = UpdateProgressDialog(self.root)
        self.addCleanup(dialog.destroy)
        dialog.update_progress(40)
        self.assertIn("Baixando: 40%", self.texts(dialog.window))
        self.config.save_config.reset_mock()
        with patch.object(self.root, "after") as after:
            self.app._finish_update(dialog)
        self.config.save_config.assert_called_once()
        self.assertIn(self.root.quit, after.call_args.args)
        dialog.destroy()
        dialog.update_progress(50)  # fechado: não falha

    def test_download_never_touches_the_window(self):
        import threading
        import time
        main, touched = threading.current_thread(), []
        for success, end in ((True, "_finish_update"), (False, "_update_failed")):
            updater = Mock()

            def download(url, progress):
                for percent in range(101):
                    progress(percent)
                return success
            updater.download_and_install.side_effect = download
            with self.subTest(success=success), patch.object(self.app, end) as finished, \
                    patch("src.app.UpdateProgressDialog") as dialog:
                dialog.return_value.update_progress.side_effect = (
                    lambda percent: touched.append(threading.current_thread()))
                self.app._perform_update(updater, "https://exemplo.com/App.exe")
                limit = time.monotonic() + 5
                while not finished.called and time.monotonic() < limit:
                    self.root.update()
                    time.sleep(0.01)
                finished.assert_called_once_with(dialog.return_value)
                self.assertLess(dialog.return_value.update_progress.call_count, 20)
        self.assertEqual({main}, set(touched))
