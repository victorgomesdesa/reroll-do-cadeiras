"""
Aplicação principal - Reroll do Cadeiras.
Classe principal que integra todos os módulos.
"""
import os
import tkinter as tk
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import ImageTk
import time
import threading
import keyboard
import win32api
import win32con
import win32gui
import winsound

from src import folder
from src.config import (
    APP_VERSION, AUTO, CUSTOM_SPEED, DEFAULT_HOTKEYS, DEFAULT_SETTINGS, MANUAL,
    SPEEDS, THEME, UI_CONFIG, capture_source, speed_name
)
from src.catalog import DUNGEON_NAMES, IMPLICIT_NAMES, ITEM_NAMES, new_names, unknown_names
from src.presets import PresetManager, ConfigManager
from src.ocr_engine import AutoReader, OCREngine, OCRReader
from src.readers import JsonReader
from src.attributes import Criteria, name_key
from src.automation import AutomationEngine
from src.updater import AutoUpdater
from src.window import find_game
from src.ui.tabs import ImplicitsTab, SearchTab, DungeonTab, T7Tab, SkillSpamTab
from src.ui.components import (
    LogWindow, button, entry, font, label, option_menu, segmented, set_icon, with_key
)
from src.ui.menu import Menu
from src.ui.panel import MAX_ROWS, Panel
from src.ui.dialogs import (
    FolderDialog, HotkeySettingsDialog, NewPresetDialog, UninstallDialog, UpdateDialog, UpdateProgressDialog
)


# Configurar CustomTkinter
ctk.set_appearance_mode(UI_CONFIG['appearance_mode'])
ctk.set_default_color_theme(UI_CONFIG['color_theme'])


PAGES = ("implicits", "attributes", "t7", "dungeon", "skill")  # a ordem é a do active_tab salvo
ITEM_PAGES = PAGES[:3]


def tier_text(attr):
    return "" if attr.tier is None else f"T{attr.tier}"


def value_text(attr):
    return "" if attr.value is None else f"{attr.value:+f}" + ("%" if attr.percent else "")


class GameAutomation:
    """Aplicação principal de automação."""
    
    def __init__(self, root):
        """
        Inicializa a aplicação.
        
        Args:
            root: Janela principal CTk.
        """
        self.root = root
        self._setup_window()
        
        # Gerenciadores
        self.preset_manager = PresetManager()
        self.config_manager = ConfigManager()
        self.ocr = OCREngine()
        self.automation = AutomationEngine(self)
        
        # Estado
        self.is_running = False
        self.region = None
        self.hotkeys = DEFAULT_HOTKEYS.copy()
        self.folder_chosen = False
        
        self.regions = {}
        self.json_path = ""
        self.names = {"item": list(ITEM_NAMES), "dungeon": list(DUNGEON_NAMES),
                      "implicit": list(IMPLICIT_NAMES)}
        self.learned = {"item": [], "dungeon": [], "implicit": []}
        self.confirmed_names = set()
        
        # Skill spam
        self.skill_spam_running = False
        self.skill_spam_threads = []
        
        # UI
        self.log_window = LogWindow(self.root)
        self.log_text = None  # Para compatibilidade
        
        # Variáveis de configuração
        self.delay_var = tk.StringVar(value=DEFAULT_SETTINGS['delay'])
        self.click_delay_var = tk.StringVar(value=DEFAULT_SETTINGS['click_delay'])
        self.max_attempts_var = tk.StringVar(value=DEFAULT_SETTINGS['max_attempts'])
        
        # Construir UI
        self._setup_ui()
        self.panel = Panel(self.root, self._panel_area, self.stop_automation, self.open_window, self.save_config)
        
        # Carregar configurações
        self.load_config()
        self._show_region()
        self._show_speed(speed_name(self.delay_var.get(), self.click_delay_var.get()))
        
        # Configurar hotkeys APÓS carregar config (para usar hotkeys salvos)
        self.setup_global_hotkeys()
        
        # Verificar atualizações automaticamente ao iniciar
        self.root.after(2000, self._check_updates_auto)
        
        # Eventos
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
    
    def _setup_window(self):
        """Configura a janela principal."""
        self.root.title(UI_CONFIG['window_title'])
        self.root.configure(fg_color=THEME['window'])
        scale = self.root._get_window_scaling()
        width, height = UI_CONFIG['window_size']
        # Cabe também em telas menores ou com escala maior do Windows.
        width = min(width, int(self.root.winfo_screenwidth() / scale) - 40)
        height = min(height, int(self.root.winfo_screenheight() / scale) - 90)
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(*UI_CONFIG['window_min_size'])
        
        # Ícone
        set_icon(self.root)
    
    def _setup_ui(self):
        """Constrói a interface: menu lateral, telas e barra de baixo."""
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)
        self._build_menu()
        self.content = ctk.CTkFrame(self.root, fg_color="transparent", corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self._build_bar()
        
        self.tab_implicits = ImplicitsTab(self.content, self)
        self.tab_search = SearchTab(self.content, self)
        self.tab_t7 = T7Tab(self.content, self)
        self.tab_dungeon = DungeonTab(self.content, self)
        self.tab_skill_spam = SkillSpamTab(self.content, self)
        self.tabs = dict(zip(PAGES, (self.tab_implicits, self.tab_search, self.tab_t7,
                                     self.tab_dungeon, self.tab_skill_spam)))
        self.preset_tabs = {tab.preset_type: tab for tab in (self.tab_implicits, self.tab_search, self.tab_t7,
                                                             self.tab_dungeon)}
        self._build_settings()
        self.mode = self.item_mode = "attributes"
        self.show_page(self.mode)
        self._update_hotkey_labels()
        for event in ("<KeyRelease>", "<ButtonRelease-1>"):
            self.root.bind(event, lambda _: self.root.after_idle(self.refresh_ready), add="+")
    
    def _build_menu(self):
        """Constrói o menu lateral."""
        menu = ctk.CTkFrame(self.root, width=190, fg_color=THEME['side'], corner_radius=0)
        menu.grid(row=0, column=0, rowspan=2, sticky="ns")
        menu.pack_propagate(False)
        label(menu, "Reroll do Cadeiras", 15, bold=True, anchor="w").pack(fill="x", padx=18, pady=(18, 0))
        label(menu, "por Victor Gomes de Sá", 11, color='muted', anchor="w").pack(fill="x", padx=18, pady=(0, 14))
        def choose(name):
            self.show_page(self.item_mode if name == "item" else name)

        self.menus = (Menu(menu, (("item", "Item"), ("dungeon", "Dungeon"), ("skill", "Skill Spam")), choose),
                      Menu(menu, (("settings", "Ajustes"),), choose))
        self.menus[0].pack()
        label(menu, f"v{APP_VERSION}", 12, color='muted', anchor="w").pack(side="bottom", fill="x", padx=24, pady=(0, 12))
        self.menus[1].pack(side="bottom")
    
    def _build_bar(self):
        """Constrói a barra de baixo, sempre visível em Item e Dungeon."""
        self.bar = ctk.CTkFrame(self.root, fg_color=THEME['side'], corner_radius=0)
        self.bar.grid(row=1, column=1, sticky="ew")
        self.start_button = button(self.bar, "Iniciar", self._start_or_stop, width=150, height=44,
                                   font=font(14, True), text_color="white",
                                   fg_color=THEME['start'], hover_color=THEME['start_hover'])
        self.start_button.pack(side="right", padx=(12, 22), pady=12)
        entry(self.bar, textvariable=self.max_attempts_var, width=76, justify="center").pack(side="right")
        label(self.bar, "Máximo de rolls", color='muted').pack(side="right", padx=8)
        texts = ctk.CTkFrame(self.bar, fg_color="transparent")
        texts.pack(side="left", fill="x", expand=True, padx=(22, 0), pady=8)
        self.status_label = label(texts, "", 14, bold=True, anchor="w")
        self.status_label.pack(fill="x")
        self.hint_label = label(texts, "", 12, color='muted', anchor="w")
        self.hint_label.pack(fill="x")
    
    def _build_settings(self):
        """Constrói a tela de Ajustes."""
        self.settings_page = ctk.CTkFrame(self.content, fg_color="transparent")
        label(self.settings_page, "Ajustes", 18, bold=True, anchor="w").pack(fill="x", padx=22, pady=(18, 10))
        body = ctk.CTkScrollableFrame(self.settings_page, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=(14, 6), pady=(0, 6))
        
        def section(title, help_text=""):
            card = ctk.CTkFrame(body, fg_color=THEME['card'], corner_radius=9)
            card.pack(fill="x", pady=(0, 10), padx=4)
            label(card, title, 14, bold=True, anchor="w").pack(fill="x", padx=16, pady=(10, 0))
            if help_text:
                label(card, help_text, 12, color='muted', anchor="w", justify="left").pack(fill="x", padx=16)
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=(6, 12))
            return row
        
        row = section("Leitura", "Use a área manual só se o item não for encontrado no Automático.")
        self.source = option_menu(row, values=[AUTO, MANUAL, "JSON"], command=self._change_source, width=140)
        self.source.pack(side="left", padx=(0, 8))
        self.btn_region = button(row, "", self.select_region_visual)
        self.btn_region.pack(side="left")
        self.region_label = label(row, "", 12, color='muted')
        self.region_label.pack(side="left", padx=12)
        
        row = section("Velocidade")
        self.speed = segmented(row, [*SPEEDS, CUSTOM_SPEED], self._change_speed)
        self.speed.pack(anchor="w")
        self.speed_help = label(row, "", 12, color='muted', anchor="w")
        self.speed_help.pack(fill="x", pady=(6, 0))
        self.speed_fields = row = ctk.CTkFrame(row, fg_color="transparent")
        for text, variable, unit in (("Espera", self.delay_var, "s"), ("Clique", self.click_delay_var, "ms")):
            label(row, text).pack(side="left", padx=(0, 8))
            entry(row, textvariable=variable, width=70, justify="center").pack(side="left")
            label(row, unit, color='muted').pack(side="left", padx=(6, 24))
        
        row = section("Atalhos", "Para deixar o app aberto sem atrapalhar outros programas, deixe as teclas em branco.")
        self.hotkeys_label = label(row, "", color='muted')
        self.hotkeys_label.pack(side="left")
        button(row, "Mudar atalhos", self._open_hotkeys_settings).pack(side="right")
        
        row = section("Log detalhado", "Mostra tudo o que foi lido. Abra antes de iniciar os rolls.")
        button(row, "Abrir log", self.log_window.open).pack(side="left")
        
        row = section("Pasta do app", folder.app_dir() if folder.is_app() else os.getcwd())
        button(row, "Abrir pasta", self._open_folder).pack(side="left")
        button(row, "Mudar pasta", self._change_folder).pack(side="left", padx=8)
        
        row = section("Aparência")
        theme_switch = ctk.CTkSwitch(row, text="Tema escuro", command=self._toggle_theme, font=font(),
                                     text_color=THEME['text'])
        theme_switch.pack(side="left")
        theme_switch.select()
        
        row = section(f"Versão {APP_VERSION}")
        button(row, "Verificar atualizações", self._check_updates_manual).pack(side="left")
        
        row = section("Desinstalar", "Remove o programa e os atalhos. Você escolhe se quer manter os presets.")
        button(row, "Desinstalar", self._uninstall, text_color=THEME['bad']).pack(side="left")
    
    def show_page(self, name):
        """Troca de tela. Em Ajustes, os atalhos continuam valendo para a última tela usada."""
        for tab in self.tabs.values():
            tab.page.pack_forget()
        self.settings_page.pack_forget()
        if name == "settings":
            self.settings_page.pack(fill="both", expand=True)
        else:
            self.mode = name
            self.tabs[name].show()
        if name in ITEM_PAGES:
            self.item_mode = name
        chosen = "item" if name in ITEM_PAGES else name
        for menu in self.menus:
            menu.select(chosen)
        if name in ("skill", "settings"):
            self.bar.grid_remove()
        else:
            self.bar.grid()
        self._show_region()
    
    def _setup_local_hotkeys(self, enabled):
        """Configura atalhos locais da janela."""
        # Remove TODOS os bindings de teclas de função e teclas comuns
        keys_to_unbind = [
            'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12',
            'Escape', 'Return', 'space'
        ]
        
        # Também remove os hotkeys atuais configurados
        for hotkey in self.hotkeys.values():
            if hotkey not in keys_to_unbind:
                keys_to_unbind.append(hotkey)
        
        for key in keys_to_unbind:
            try:
                self.root.unbind(f'<{key}>')
            except:
                pass
        
        if not enabled:
            return
        # Configura os novos bindings
        for action, callback in (("region", self.select_region_visual), ("test", self.test_capture_detailed),
                                 ("start", self.start_automation), ("stop", self.stop_automation)):
            if self.hotkeys[action]:
                self.root.bind(f'<{self.hotkeys[action]}>', lambda e, callback=callback: callback())
    
    def setup_global_hotkeys(self):
        """Configura atalhos globais. Atalho em branco não é registrado."""
        try:
            keyboard.unhook_all_hotkeys()
        except:
            pass
        
        try:
            self._setup_local_hotkeys(False)
            for action, callback in (("region", self.select_region_visual),
                                     ("test", self.test_capture_detailed),
                                     ("start", self.start_automation)):
                if self.hotkeys[action]:
                    keyboard.add_hotkey(self.hotkeys[action].lower(), self.root.after, args=(0, callback))

            def cancel():
                self.automation.stop()
                self.root.after(0, self.stop_automation)

            if self.hotkeys['stop']:
                keyboard.add_hotkey(self.hotkeys['stop'].lower(), cancel)
            
            # Hotkey do Skill Spam
            skill_spam_hotkey = self.tab_skill_spam.get_hotkey()
            if skill_spam_hotkey:
                keyboard.add_hotkey(skill_spam_hotkey.lower(), self.toggle_skill_spam)
            
            self.log(f"⌨️ Atalhos: {self.hotkeys['region']}/{self.hotkeys['test']}/{self.hotkeys['start']}/{self.hotkeys['stop']}")
        except Exception as e:
            keyboard.unhook_all_hotkeys()
            self._setup_local_hotkeys(True)
            self.log(f"⚠️ Erro ao configurar atalhos: {e}")
    
    # ============================================
    # MÉTODOS DE REGIÃO E CAPTURA
    # ============================================
    
    def select_region_visual(self):
        """Captura tela e permite selecionar região visualmente."""
        if self.is_running:
            return
        try:
            left0, top0, right0, bottom0 = find_game()
        except ValueError as exc:
            messagebox.showwarning("Área manual", str(exc))
            return
        self.log("📸 Capturando tela...")
        self.panel.hide()
        
        self.root.iconify()
        self.root.update()
        time.sleep(0.2)
        
        screenshot = self.ocr.capture_region((left0, top0, right0, bottom0))
        screen_width, screen_height = screenshot.size
        
        self.log("🎯 Clique e arraste para selecionar a região")
        
        # Cria overlay
        overlay = tk.Toplevel()
        overlay.overrideredirect(True)
        overlay.geometry(f"{screen_width}x{screen_height}+{left0}+{top0}")
        overlay.attributes('-topmost', True)
        overlay.configure(background='black')
        
        photo = ImageTk.PhotoImage(screenshot)
        
        self.selection_start = None
        self.selection_rect = None
        
        canvas = tk.Canvas(overlay, highlightthickness=0, background='black')
        canvas.pack(fill="both", expand=True)
        canvas.create_image(0, 0, image=photo, anchor='nw')
        
        # Instruções
        canvas.create_rectangle(
            screen_width // 2 - 300, 20,
            screen_width // 2 + 300, 70,
            fill='black', outline='white', width=2
        )
        canvas.create_text(
            screen_width // 2, 45,
            text="Clique e arraste para selecionar | ESC para cancelar",
            font=('Arial', 14, 'bold'), fill='yellow'
        )
        
        def on_mouse_down(event):
            self.selection_start = (event.x, event.y)
        
        def on_mouse_move(event):
            if self.selection_start:
                if self.selection_rect:
                    canvas.delete(self.selection_rect)
                    canvas.delete('coords_text')
                    canvas.delete('coords_bg')
                
                x1, y1 = self.selection_start
                x2, y2 = event.x, event.y
                self.selection_rect = canvas.create_rectangle(
                    x1, y1, x2, y2, outline='red', width=3
                )
                
                w = abs(x2 - x1)
                h = abs(y2 - y1)
                text_x = (x1 + x2) // 2
                text_y = min(y1, y2) - 25
                
                canvas.create_rectangle(
                    text_x - 80, text_y - 15,
                    text_x + 80, text_y + 15,
                    fill='black', outline='yellow', width=1, tags='coords_bg'
                )
                canvas.create_text(
                    text_x, text_y,
                    text=f"{w} x {h} pixels",
                    font=('Arial', 12, 'bold'), fill='yellow', tags='coords_text'
                )
        
        def on_mouse_up(event):
            if self.selection_start:
                x1, y1 = self.selection_start
                x2, y2 = event.x, event.y
                
                left = min(x1, x2)
                top = min(y1, y2)
                right = max(x1, x2)
                bottom = max(y1, y2)
                
                if (right - left) < 10 or (bottom - top) < 10:
                    canvas.delete(self.selection_rect)
                    canvas.delete('coords_text')
                    canvas.delete('coords_bg')
                    self.selection_start = None
                    return
                
                left, top, right, bottom = left + left0, top + top0, right + left0, bottom + top0
                self.region = (left, top, right, bottom)
                self.regions["dungeon" if self._mode()[0] == "dungeon" else "item"] = self.region
                self.source.set(MANUAL)
                overlay.destroy()
                self.root.deiconify()
                
                width = right - left
                height = bottom - top
                self._show_region()
                
                self.log(f"✓ Região selecionada: {width}x{height}px")
                self.save_config()
                self._read_marked(screenshot, (left0, top0))
        
        def on_escape(event):
            overlay.destroy()
            self.root.deiconify()
            self.log("❌ Seleção cancelada")
        
        canvas.bind('<ButtonPress-1>', on_mouse_down)
        canvas.bind('<B1-Motion>', on_mouse_move)
        canvas.bind('<ButtonRelease-1>', on_mouse_up)
        overlay.bind('<Escape>', on_escape)
        
        overlay.photo = photo
        overlay.focus_force()
    
    def _mode(self):
        return (None, None) if self.mode == "skill" else (self.mode, self.tabs[self.mode])

    def _change_source(self, value):
        if value == "JSON":
            path = filedialog.askopenfilename(title="Exportação autorizada", filetypes=[("JSON", "*.json")])
            if path:
                self.json_path = path
            else:
                self.source.set(AUTO)
        self._show_region()

    def _show_region(self):
        kind = "dungeon" if self.mode == "dungeon" else "item"
        self.region = self.regions.get(kind)
        if self.source.get() == "JSON":
            text = f"JSON • {self.json_path}"
        elif self.source.get() == AUTO:
            text = "Encontra a caixa sozinho, em qualquer monitor"
        elif self.region:
            x, y, right, bottom = self.region
            text = f"Área de {kind} • {right-x}×{bottom-y} px"
        else:
            text = f"Falta marcar a área de {kind}"
        self.region_label.configure(text=text)
        self.refresh_ready()

    def refresh_ready(self):
        """Diz na barra de baixo se já dá para iniciar."""
        mode, tab = self._mode()
        if not mode or self.is_running:
            return
        tab.card.refresh_actions()
        place = "Abra o Dungeon Master" if mode == "dungeon" else "Deixe o mouse sobre o item"
        try:
            Criteria.from_tab(mode, tab)
            self._reader(mode)
        except ValueError as exc:
            self.update_status("Falta configurar", "warning", str(exc))
        else:
            if not self.hotkeys['start']:
                self.update_status("Atalho Iniciar desligado", "info", "Para usar no jogo, escolha uma tecla em Ajustes.")
                return
            self.update_status("Pronto para iniciar", "success", f"{place} e aperte {self.hotkeys['start']} no jogo.")

    def _reader(self, mode, implicits=False):
        """implicits: na busca de modificadores, lê também os implícitos, só para mostrar."""
        dungeon, only_implicits = mode == "dungeon", mode == "implicits"
        if self.source.get() == "JSON":
            return JsonReader(self.json_path, dungeon, only_implicits)
        if self.source.get() == AUTO:
            return AutoReader(dungeon, implicits, only_implicits)
        region = self.regions.get("dungeon" if dungeon else "item")
        if not region:
            raise ValueError("Marque a área desta aba primeiro ou use Automático.")
        return OCRReader(region, dungeon, implicits, only_implicits)

    def test_capture_detailed(self):
        """Prévia e automação usam a mesma fonte e as mesmas regras."""
        if self.is_running:
            return
        mode, tab = self._mode()
        if not mode:
            return
        self.panel.hide()  # não pode aparecer na captura
        self.root.update_idletasks()
        time.sleep(0.05)
        self._show_test(mode, tab, lambda: self._reader(mode, implicits=True).read())

    def _read_marked(self, screenshot, origin):
        """Depois do F1, mostra a leitura do item marcado, e não a do teste anterior."""
        mode, tab = self._mode()
        if mode:
            reader = OCRReader(self.region, mode == "dungeon", True, mode == "implicits")
            self._show_test(mode, tab, lambda: reader.read_marked(screenshot, origin))

    def _show_test(self, mode, tab, read):
        rows, implicits, note, kind = [], [], "", "warning"
        try:
            reading = read()
            if reading.text:
                self.log_to_detail(reading.text)
            if not reading.implicit:
                implicits = [row[:2] for row in self._card_rows(reading.implicits, None)]
            rows = self._card_rows(reading.rows, None)
            reading.validate(mode == "dungeon", mode == "t7")
            if mode == "implicits" and reading.implicit:
                self.learn(mode, reading.implicits)
                tab.include_reading(rows)
                self.refresh_ready()
                self.save_config()
            criteria = Criteria.from_tab(mode, tab)
            if any(rule.tier is not None for rule in criteria.rules):
                reading.validate(False, True)
            rows = self._card_rows(reading.rows, criteria)
            found, reason = criteria.check(reading.rows)
            note, kind = ("Este já atende ao alvo.", "ok") if found else ("Ainda não atende ao alvo.", "")
            self.log_to_detail(reason)
        except Exception as exc:
            note = str(exc)
        self.log_to_detail(" • ".join(" ".join(row[:3]) for row in rows) or note)
        tab.card.show(rows, note, {"ok": 'ok', "warning": 'warning', "": 'muted'}[kind], implicits)
        if not self._has_focus():
            self.panel.message("Teste sem cliques", kind,
                               [(name, f"{value} {tier}".strip(), state) for name, value, tier, state in rows], note)

    @staticmethod
    def _card_rows(modifiers, criteria):
        """Linhas da última leitura. Sem critérios válidos ou com leitura incompleta, nenhuma é julgada."""
        states = {near: "ok" if ok else "bad" for _, near, ok in criteria.compare(modifiers)} if criteria else {}
        return [(attr.key.title(), value_text(attr), tier_text(attr), states.get(index, "" if criteria else None))
                for index, attr in enumerate(modifiers)]

    def show_progress(self, mode, modifiers, criteria, attempts, limit):
        """Atualiza a última leitura e o painel durante os rolls."""
        self.tabs[mode].card.show(self._card_rows(modifiers, criteria))
        rows = []
        for rule, near, ok in criteria.compare(modifiers):
            attr = None if near is None else modifiers[near]
            value = "não saiu" if attr is None else f"{value_text(attr)} {tier_text(attr)}".strip()
            rows.append((rule.name.title() or "Qualquer T7", value, "ok" if ok else "bad"))
        met = sum(state == "ok" for *_, state in rows)
        note = f"{met} de {criteria.count} necessários" if criteria.count < len(rows) else ""
        if len(rows) > MAX_ROWS:  # os que saíram não podem ficar escondidos
            rows.sort(key=lambda row: row[2] != "ok")
        self.panel.progress(attempts, limit, rows, note)

    def finish(self, success, message):
        """Fim dos rolls sem o jogador ter pedido."""
        self.stop_automation()
        self.log(message)
        self.log_to_detail(message, "success" if success else "warning")
        if success:
            self.panel.finish("Encontrado", "ok", message)
        else:
            again = "abra o Dungeon Master" if self.mode == "dungeon" else "deixe o mouse sobre o item"
            key = self.hotkeys['start']
            self.panel.finish("Parou", "warning",
                              message + (f"\n\nPara recomeçar, {again} e aperte {key}." if key else ""))
        winsound.MessageBeep(winsound.MB_ICONASTERISK if success else winsound.MB_ICONEXCLAMATION)

    def _has_focus(self):
        return win32gui.GetForegroundWindow() == win32gui.GetAncestor(self.root.winfo_id(), win32con.GA_ROOT)

    def _panel_area(self):
        """Janela do jogo ou, sem ela, o monitor onde está o mouse."""
        try:
            return find_game()
        except ValueError:
            monitor = win32api.MonitorFromPoint(win32api.GetCursorPos(), win32con.MONITOR_DEFAULTTONEAREST)
            return win32api.GetMonitorInfo(monitor)["Work"]

    def _alert(self, title, message):
        """Aviso na janela do app ou, se o jogador está no jogo, no painel."""
        self.update_status("Verifique antes de iniciar", "warning", message.splitlines()[0])
        if self._has_focus():
            messagebox.showwarning(title, message)
        else:
            self.panel.message(title, "warning", [], message)

    def open_window(self):
        """Traz de volta a janela principal."""
        if not self.is_running:
            self.panel.hide()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    @staticmethod
    def _names_kind(mode):
        """Lista de nomes usada pela tela."""
        return {"dungeon": "dungeon", "implicits": "implicit"}.get(mode, "item")

    def learn(self, mode, modifiers):
        """Acrescenta à lista os nomes novos de uma leitura válida."""
        self.add_names(self._names_kind(mode), [a.key for a in modifiers])

    def add_names(self, kind, names):
        if kind == "implicit":
            known = {name_key(name) for name in self.names[kind]}
            found = []
            for name in names:
                key = name_key(name)
                if key and key not in known:
                    found.append(name.title())
                    known.add(key)
        else:
            found = new_names(names, self.names[kind])
        self.names[kind].extend(found)
        self.learned[kind].extend(found)

    def _names_confirmed(self, mode, tab):
        """Evita gastar recursos por um nome digitado errado."""
        rows = tab.get_entries_data()
        if mode == "t7":
            rows = rows["specific_attributes"] if rows["mode"] == "SPECIFIC" else []
        unknown = unknown_names(rows, self.names[self._names_kind(mode)], self.confirmed_names)
        if not unknown:
            return True
        lines = [f"{name} não está na lista." + (f" Você quis dizer {near}?" if near else "")
                 for name, near in unknown]
        if self.root.state() == "iconic":
            self.open_window()
        if messagebox.askyesno("Confira os nomes", "\n".join(lines) + "\n\nUsar assim mesmo?"):
            self.confirmed_names.update(name_key(name) for name, _ in unknown)
            self.update_status("Nomes confirmados", "success", f"Volte ao jogo e aperte {self.hotkeys['start']}." if self.hotkeys['start'] else "Inicie de novo.")
        return False

    def start_automation(self):
        if self.is_running:
            return
        mode, tab = self._mode()
        if not mode:
            return
        try:
            criteria = Criteria.from_tab(mode, tab)
            reader = self._reader(mode)
            if mode == "dungeon" and isinstance(reader, JsonReader):
                raise ValueError("Use OCR em Dungeons para confirmar a posição de Reroll Mods.")
            delay = float(self.delay_var.get().replace(",", "."))
            click_delay = float(self.click_delay_var.get().replace(",", ".")) / 1000
            limit = int(self.max_attempts_var.get())
            if not (0 < delay < float("inf") and 0 <= click_delay < float("inf") and limit > 0):
                raise ValueError("Verifique os intervalos e o limite de tentativas.")
        except ValueError as exc:
            self._alert("Verifique a configuração", str(exc))
            return
        if not self._names_confirmed(mode, tab):
            return
        # O painel sai de cima do item e a janela libera o jogo antes da primeira leitura.
        self.panel.start(limit, self.hotkeys['stop'])
        hwnd = win32gui.GetAncestor(self.root.winfo_id(), win32con.GA_ROOT)
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE if self._has_focus() else win32con.SW_SHOWMINNOACTIVE)
        self.root.update_idletasks()
        if not self.automation.start(mode, reader, criteria, delay, click_delay, limit):
            self._alert("Aguarde", "A leitura anterior ainda não terminou. Tente de novo em instantes.")
            return
        self.is_running = True
        self._show_start_button()
        self.update_status("Rolando", "running", f"{self.hotkeys['stop'] or 'Use o botão'} para parar.")
        self.log(f"▶️ Automação iniciada ({mode})")

    def _start_or_stop(self):
        self.stop_automation() if self.is_running else self.start_automation()

    def _show_start_button(self):
        action = "stop" if self.is_running else "start"
        self.start_button.configure(
            text=with_key("Parar" if self.is_running else "Iniciar", self.hotkeys[action]),
            fg_color=THEME[action], hover_color=THEME[action + "_hover"])

    def stop_automation(self):
        """Para a automação."""
        was_running, self.is_running = self.is_running, False
        self.automation.stop()
        self._show_start_button()
        self.refresh_ready()
        if was_running:
            self.log("⬛ Automação PARADA")
            self.log_to_detail("\n⬛ AUTOMAÇÃO INTERROMPIDA", 'warning')
            self.panel.finish("Parado", "", "Você parou os rolls.")
    
    # ============================================
    # MÉTODOS DE SKILL SPAM
    # ============================================
    
    def toggle_skill_spam(self):
        """Alterna o estado do skill spam."""
        if self.skill_spam_running:
            self.stop_skill_spam()
        else:
            self.start_skill_spam()
    
    def start_skill_spam(self):
        """Inicia o spam de skills."""
        program = self.tab_skill_spam.get_selected_program()
        skills = self.tab_skill_spam.get_skills_data()
        
        if program == "Selecione um programa" or not program:
            messagebox.showwarning("Aviso", "Selecione um programa alvo")
            return
        
        if not skills:
            messagebox.showwarning("Aviso", "Configure pelo menos uma skill")
            return
        
        # Encontra a janela do programa
        try:
            import win32gui
            import win32con
            import win32api
            
            hwnd = win32gui.FindWindow(None, program)
            if not hwnd:
                messagebox.showerror("Erro", f"Programa não encontrado: {program}")
                return
            
            self.skill_spam_running = True
            self.tab_skill_spam.set_running(True)
            self.log(f"⚡ Skill Spam INICIADO para: {program}")
            self.log_to_detail("\n" + "="*60, 'header')
            self.log_to_detail(f"⚡ SKILL SPAM INICIADO", 'header')
            self.log_to_detail(f"🖥️ Programa: {program}", 'info')
            
            hotkey = self.tab_skill_spam.get_hotkey()
            if hotkey:
                self.log(f"⌨️ Pressione {hotkey.upper()} para parar")
            
            # Inicia threads para cada skill
            self.skill_spam_threads = []
            for skill in skills:
                key = skill['key']
                interval = max(50, skill['interval']) / 1000.0  # Converte para segundos
                
                self.log_to_detail(f"  • Tecla '{key}' a cada {skill['interval']}ms", 'info')
                
                thread = threading.Thread(
                    target=self._skill_spam_loop,
                    args=(hwnd, key, interval),
                    daemon=True
                )
                self.skill_spam_threads.append(thread)
                thread.start()
            
        except ImportError:
            messagebox.showerror("Erro", "Instale pywin32: pip install pywin32")
        except Exception as e:
            self.log(f"Erro: {e}")
            messagebox.showerror("Erro", f"Erro ao iniciar spam: {e}")
    
    def stop_skill_spam(self):
        """Para o spam de skills."""
        self.skill_spam_running = False
        self.tab_skill_spam.set_running(False)
        
        # NÃO remove o hotkey - ele deve continuar funcionando para toggle
        
        self.log("⏹️ Skill Spam PARADO")
        self.log_to_detail("\n⏹️ SKILL SPAM PARADO", 'warning')
    
    def _skill_spam_loop(self, hwnd, key, interval):
        """Loop de spam para uma skill específica."""
        import win32gui
        import win32con
        import win32api
        
        # Mapeamento de teclas especiais
        vk_codes = {
            # Teclas de função
            'f1': 0x70, 'f2': 0x71, 'f3': 0x72, 'f4': 0x73,
            'f5': 0x74, 'f6': 0x75, 'f7': 0x76, 'f8': 0x77,
            'f9': 0x78, 'f10': 0x79, 'f11': 0x7A, 'f12': 0x7B,
            # Teclas de controle
            'space': 0x20, 'enter': 0x0D, 'tab': 0x09,
            'shift': 0x10, 'ctrl': 0x11, 'alt': 0x12,
            'esc': 0x1B, 'backspace': 0x08, 'escape': 0x1B,
            # Teclas de edição
            'insert': 0x2D, 'delete': 0x2E, 'del': 0x2E,
            'home': 0x24, 'end': 0x23,
            'pageup': 0x21, 'page up': 0x21, 'pgup': 0x21,
            'pagedown': 0x22, 'page down': 0x22, 'pgdn': 0x22,
            # Setas
            'up': 0x26, 'down': 0x28, 'left': 0x25, 'right': 0x27,
            'arrow up': 0x26, 'arrow down': 0x28, 'arrow left': 0x25, 'arrow right': 0x27,
            # Numpad
            'num0': 0x60, 'num1': 0x61, 'num2': 0x62, 'num3': 0x63, 'num4': 0x64,
            'num5': 0x65, 'num6': 0x66, 'num7': 0x67, 'num8': 0x68, 'num9': 0x69,
            'numpad0': 0x60, 'numpad1': 0x61, 'numpad2': 0x62, 'numpad3': 0x63, 'numpad4': 0x64,
            'numpad5': 0x65, 'numpad6': 0x66, 'numpad7': 0x67, 'numpad8': 0x68, 'numpad9': 0x69,
            'multiply': 0x6A, 'add': 0x6B, 'subtract': 0x6D, 'decimal': 0x6E, 'divide': 0x6F,
            'num*': 0x6A, 'num+': 0x6B, 'num-': 0x6D, 'num.': 0x6E, 'num/': 0x6F,
            # Números
            '0': 0x30, '1': 0x31, '2': 0x32, '3': 0x33, '4': 0x34,
            '5': 0x35, '6': 0x36, '7': 0x37, '8': 0x38, '9': 0x39,
            # Símbolos
            '-': 0xBD, '=': 0xBB, '[': 0xDB, ']': 0xDD, '\\': 0xDC,
            ';': 0xBA, "'": 0xDE, ',': 0xBC, '.': 0xBE, '/': 0xBF, '`': 0xC0,
            # Caps/Num/Scroll Lock
            'capslock': 0x14, 'caps': 0x14, 'numlock': 0x90, 'scrolllock': 0x91,
            # Print Screen, Pause
            'printscreen': 0x2C, 'print': 0x2C, 'pause': 0x13,
        }
        
        # Obtém o código da tecla
        key_lower = key.lower()
        if key_lower in vk_codes:
            vk = vk_codes[key_lower]
        elif len(key_lower) == 1 and key_lower.isalpha():
            vk = ord(key_lower.upper())
        else:
            self.log(f"⚠️ Tecla não reconhecida: {key}")
            return
        
        while self.skill_spam_running:
            try:
                # Verifica se a janela ainda existe
                if not win32gui.IsWindow(hwnd):
                    self.log(f"⚠️ Janela fechada")
                    break
                
                # Envia a tecla para a janela
                win32api.PostMessage(hwnd, win32con.WM_KEYDOWN, vk, 0)
                time.sleep(0.01)
                win32api.PostMessage(hwnd, win32con.WM_KEYUP, vk, 0)
                
                time.sleep(interval)
                
            except Exception as e:
                self.log(f"Erro no spam: {e}")
                break
    
    # ============================================
    # PRESETS
    # ============================================
    

    def on_preset_selected(self, tab_type, name):
        """Callback quando um preset é selecionado."""
        if name == "+ Novo Preset":
            self._create_new_preset_dialog(tab_type)
        else:
            self._load_preset(tab_type, name)
    
    def save_current_preset(self, tab_type):
        """Salva o preset atual."""
        combo = self._get_preset_combo(tab_type)
        current_name = combo.get_selected()
        
        if current_name == "+ Novo Preset":
            self._create_new_preset_dialog(tab_type)
            return
        
        self._save_preset(tab_type, current_name)
        messagebox.showinfo("✓ Salvo", f"Preset '{current_name}' salvo!")
    
    def delete_preset_dialog(self, tab_type):
        """Exclui o preset selecionado."""
        combo = self._get_preset_combo(tab_type)
        current_preset = combo.get_selected()
        
        preset_list = self.preset_manager.get_preset_names(tab_type)
        
        if len(preset_list) <= 1:
            messagebox.showinfo("Info", "Deve haver pelo menos 1 preset")
            return
        
        if current_preset == "+ Novo Preset":
            messagebox.showinfo("Info", "Selecione um preset válido")
            return
        
        if messagebox.askyesno("Confirmar", f"Excluir '{current_preset}'?"):
            self.preset_manager.delete_preset(tab_type, current_preset)
            self._update_preset_combos()
            
            remaining = self.preset_manager.get_preset_names(tab_type)
            if remaining:
                combo.set_selected(remaining[0])
                self._load_preset(tab_type, remaining[0])
            
            self.log(f"Preset '{current_preset}' excluído")
    
    def _get_preset_combo(self, tab_type):
        """Retorna o combo de presets para o tipo."""
        return self.preset_tabs[tab_type].preset_selector
    
    def _create_new_preset_dialog(self, tab_type):
        """Abre diálogo para criar novo preset."""
        combo = self._get_preset_combo(tab_type)
        preset_names = self.preset_manager.get_preset_names(tab_type)
        
        def on_create(name):
            self._save_preset(tab_type, name)
            combo.set_selected(name)
        
        NewPresetDialog(self.root, preset_names, on_create)
    
    def _save_preset(self, tab_type, name):
        """Salva um preset."""
        data = self.preset_tabs[tab_type].get_preset()
        self.preset_manager.save_preset(tab_type, name, data)
        self._get_preset_combo(tab_type).set_selected(name)
        self._update_preset_combos()
        self.log(f"💾 Preset '{name}' salvo")
    
    def _load_preset(self, tab_type, name):
        """Carrega um preset."""
        if name == "+ Novo Preset" or not name:
            return
        
        data = self.preset_manager.get_preset(tab_type, name)
        if data is None:
            return
        
        self.preset_tabs[tab_type].load_data(data)
        self.preset_tabs[tab_type].preset_selector.set_selected(name)
        
        self.log(f"📂 Preset '{name}' carregado")
    
    def _update_preset_combos(self):
        """Atualiza os combos de presets."""
        self.preset_manager.ensure_default_presets()
        
        for tab_type in self.preset_tabs:
            names = self.preset_manager.get_preset_names(tab_type)
            combo = self._get_preset_combo(tab_type)
            combo.update_values(names)
    
    # ============================================
    # MÉTODOS DE CONFIGURAÇÃO
    # ============================================
    
    def _change_speed(self, name):
        """Aplica os tempos da velocidade. A personalizada parte dos que estão em uso."""
        if name in SPEEDS:
            delay, click_delay, _ = SPEEDS[name]
            self.delay_var.set(delay)
            self.click_delay_var.set(click_delay)
        self._show_speed(name)

    def _show_speed(self, name):
        self.speed.set(name)
        if name in SPEEDS:
            self.speed_fields.pack_forget()
            self.speed_help.configure(text=SPEEDS[name][2])
        else:
            self.speed_help.configure(text="Escolha a espera depois de cada roll e a duração do clique.")
            self.speed_fields.pack(fill="x", pady=(8, 0))

    def save_config(self):
        """Salva configurações."""
        try:
            config = {
                'regions': self.regions,
                'source': "JSON" if self.source.get() == "JSON" else "OCR",
                'capture_mode': "manual" if self.source.get() == MANUAL else "auto",
                # As versões antigas não abrem com um tipo de nome que não conhecem.
                'learned_names': {kind: self.learned[kind] for kind in ("item", "dungeon")},
                'learned_implicits': self.learned["implicit"],
                'json_path': self.json_path,
                'implicit_attributes': self.tab_implicits.get_entries_data(),
                'implicit_min_mode': self.tab_implicits.get_mode(),
                'implicit_min_count': self.tab_implicits.get_min_count(),
                'search_attributes': self.tab_search.get_entries_data(),
                'dungeon_attributes': self.tab_dungeon.get_entries_data(),
                't7_config': self.tab_t7.get_entries_data(),
                'skill_spam_config': self.tab_skill_spam.get_entries_data(),
                'delay': self.delay_var.get(),
                'click_delay': self.click_delay_var.get(),
                'max_attempts': self.max_attempts_var.get(),
                'active_tab': PAGES.index(self.mode),
                'panel_position': self.panel.saved,
                'min_attributes_mode': self.tab_search.get_mode(),
                'min_attributes_count': self.tab_search.get_min_count(),
                'dungeon_min_mode': self.tab_dungeon.get_mode(),
                'dungeon_min_count': self.tab_dungeon.get_min_count(),
                'hotkeys': self.hotkeys,
                'folder_chosen': self.folder_chosen
            }
            
            self.config_manager.save_config(config)
            
        except Exception as e:
            self.log(f"⚠️ Erro ao salvar: {e}")
    
    def _merge_values_tab(self, config, search):
        """Junta a antiga aba Valores com Atributos. Abre a que estava em uso e guarda a outra em um preset."""
        values = {"attributes": config.get("attributes") or [], "mode": "ALL", "min_count": "3"}
        if not values["attributes"]:
            return search
        if not search["attributes"]:
            return values
        shown, kept, name = search, values, "Valores (anterior)"
        if config.get("active_tab") == 0:
            shown, kept, name = values, search, "Atributos (anterior)"
        self.preset_manager.keep_preset("search", name, kept)
        return shown

    def load_config(self):
        """Carrega configurações."""
        try:
            self.preset_manager.move_values_presets()
            config = self.config_manager.load_config()
            if not config:
                self._update_preset_combos()
                return

            self.folder_chosen = config.get("folder_chosen", False)
            self.regions = config.get("regions", {"item": config.get("region")})
            self.json_path = config.get("json_path", "")
            self.source.set(capture_source(config))
            for kind, names in config.get("learned_names", {}).items():
                self.add_names(kind, names)
            self.add_names("implicit", config.get("learned_implicits", []))
            # Delays
            if config.get('delay'):
                self.delay_var.set(config['delay'])
            if config.get('click_delay'):
                self.click_delay_var.set(config['click_delay'])
            if config.get('max_attempts'):
                self.max_attempts_var.set(config['max_attempts'])
            
            old = "implicit_attributes" not in config
            search = {
                "attributes": config.get("search_attributes", []),
                "mode": config.get("min_attributes_mode", "ALL"),
                "min_count": config.get("min_attributes_count", "3"),
            }
            if old:
                search = self._merge_values_tab(config, search)
            self.tab_search.load_data(search)
            self.tab_implicits.load_data({
                "attributes": config.get("implicit_attributes", []),
                "mode": config.get("implicit_min_mode", "ALL"),
                "min_count": config.get("implicit_min_count", "1"),
            })
            self.tab_dungeon.load_data({
                "attributes": config.get("dungeon_attributes", []),
                "mode": config.get("dungeon_min_mode", "ALL"),
                "min_count": config.get("dungeon_min_count", "2"),
            })

            # Configuração T7
            if config.get('t7_config'):
                self.tab_t7.load_data(config['t7_config'])
            
            # Configuração Skill Spam
            if config.get('skill_spam_config'):
                self.tab_skill_spam.load_data(config['skill_spam_config'])
            
            # Aba ativa
            if config.get('active_tab') in range(len(PAGES)):
                page = PAGES[config['active_tab']]
                # O lugar da aba Implícitos era da aba Valores.
                self.show_page("attributes" if old and page == "implicits" else page)
            
            # Lugar do painel, se o monitor ainda existir
            place = config.get('panel_position')
            if place and win32api.MonitorFromPoint(tuple(place), win32con.MONITOR_DEFAULTTONULL):
                self.panel.saved = tuple(place)
            
            # Atalhos
            if config.get('hotkeys'):
                self.hotkeys = config['hotkeys']
                self._update_hotkey_labels()
            
            self._update_preset_combos()
            self.log("✓ Configurações carregadas")
            
        except Exception as e:
            self.log(f"⚠️ Erro ao carregar: {e}")
    
    # ============================================
    # MÉTODOS DE UI
    # ============================================
    
    def update_status(self, text, status_type='info', hint=""):
        """Atualiza a situação na barra de baixo."""
        color = {'success': 'ok', 'warning': 'warning', 'running': 'accent'}.get(status_type, 'text')
        self.status_label.configure(text=text, text_color=THEME[color])
        self.hint_label.configure(text=hint)
    
    def log(self, message):
        """Log mensagem."""
        try:
            if self.log_text:
                timestamp = time.strftime("%H:%M:%S")
                self.log_text.insert("end", f"[{timestamp}] {message}\n")
                self.log_text.see("end")
                self.root.update_idletasks()
        except:
            pass
    
    def log_to_detail(self, message, tag='info'):
        """Log na janela detalhada."""
        self.log_window.log(message, tag)
    
    def _toggle_theme(self):
        """Alterna tema."""
        current = ctk.get_appearance_mode()
        ctk.set_appearance_mode("light" if current == "Dark" else "dark")
    
    def _open_folder(self):
        """Mostra a pasta do app no Windows."""
        os.startfile(folder.app_dir() if folder.is_app() else os.getcwd())
    
    def _change_folder(self):
        """Leva o app para outra pasta e fecha este, que já foi aberto lá."""
        if self.is_running or self.skill_spam_running:
            messagebox.showwarning("Aviso", "Pare o app antes de mudar a pasta.")
            return
        if not folder.is_app():
            messagebox.showinfo("Pasta do app", "Disponível só no programa instalado (.exe).")
            return
        window = ctk.CTkToplevel(self.root)
        window.transient(self.root)
        window.grab_set()
        dialog = FolderDialog(window, first_time=False, before_move=self.save_config)
        self.root.wait_window(window)
        if dialog.result == "moved":
            self.root.destroy()
    
    def _uninstall(self):
        """Remove o app, depois de confirmar, e fecha."""
        if self.is_running or self.skill_spam_running:
            messagebox.showwarning("Aviso", "Pare o app antes de desinstalar.")
            return
        if not folder.is_app():
            messagebox.showinfo("Desinstalar", "Disponível só no programa instalado (.exe).")
            return
        dialog = UninstallDialog(self.root, folder.app_dir())
        self.root.wait_window(dialog.window)
        if dialog.result is None:
            return
        self.save_config()
        try:
            failed = folder.uninstall(dialog.result)
        except folder.FolderError as e:
            messagebox.showerror("Desinstalar", str(e))
            return
        if failed:
            messagebox.showwarning("Desinstalar", "O programa será removido, mas isto precisa ser apagado à mão:\n"
                                   + "\n".join(failed))
        self.root.destroy()  # sem _on_closing, que gravaria as configurações de novo
    
    def _open_hotkeys_settings(self):
        """Abre configurações de atalhos."""
        try:
            keyboard.unhook_all_hotkeys()
        except:
            pass
        
        def on_save(new_hotkeys):
            self.hotkeys = new_hotkeys
            self._update_hotkey_labels()
            self.setup_global_hotkeys()
            self.save_config()
        
        HotkeySettingsDialog(self.root, self.hotkeys, on_save)
    
    def _update_hotkey_labels(self):
        """Atualiza labels com atalhos."""
        self.btn_region.configure(text=with_key("Marcar área manual", self.hotkeys['region']))
        self.hotkeys_label.configure(text="   ".join(
            f"{name} {self.hotkeys[action] or 'sem tecla'}" for action, name in
            (("region", "Área"), ("test", "Testar"), ("start", "Iniciar"), ("stop", "Parar"))))
        for name in PAGES[:4]:
            self.tabs[name].update_instructions(self.hotkeys)
        self._show_start_button()
        self.refresh_ready()
    
    def _check_updates_auto(self):
        """Verifica atualizações automaticamente ao iniciar."""
        def check():
            try:
                updater = AutoUpdater()
                result = updater.check_for_updates()
                
                if result.get('available'):
                    self.root.after(0, lambda: self._show_update_available(result, updater))
            except Exception as e:
                print(f"Erro ao verificar atualizações: {e}")
        
        threading.Thread(target=check, daemon=True).start()
    
    def _show_update_available(self, result, updater):
        """Mostra notificação de atualização disponível."""
        self.log(f"🆕 Nova versão disponível: v{result['version']}")
        UpdateDialog(
            self.root, result,
            lambda url: self._perform_update(updater, url)
        )
    
    def _check_updates_manual(self):
        """Verifica atualizações manualmente."""
        self.log("🔍 Verificando atualizações...")
        
        def check():
            updater = AutoUpdater()
            result = updater.check_for_updates()
            
            if result.get('available'):
                self.root.after(0, lambda: UpdateDialog(
                    self.root, result,
                    lambda url: self._perform_update(updater, url)
                ))
            elif result.get('error'):
                self.root.after(0, lambda: messagebox.showerror(
                    "Atualização", result['error']
                ))
            else:
                self.root.after(0, lambda: messagebox.showinfo(
                    "✓ Atualizado", f"Versão {APP_VERSION} é a mais recente"
                ))
        
        threading.Thread(target=check, daemon=True).start()
    
    def _perform_update(self, updater, download_url):
        """Executa atualização."""
        progress_dialog = UpdateProgressDialog(self.root)
        state = {"percent": 0, "success": None}
        
        def do_update():
            # Só anota o andamento: mexer na janela a cada parte baixada atrasa o download.
            success = updater.download_and_install(
                download_url, lambda percent: state.update(percent=percent))
            state["success"] = bool(success)
        
        def follow():
            progress_dialog.update_progress(state["percent"])
            if state["success"] is None:
                self.root.after(100, follow)
            elif state["success"]:
                self._finish_update(progress_dialog)
            else:
                self._update_failed(progress_dialog)
        
        threading.Thread(target=do_update, daemon=True).start()
        follow()
    
    def _finish_update(self, progress_dialog):
        """Finaliza atualização."""
        self.save_config()
        progress_dialog.finish()
        self.root.after(1500, self.root.quit)
    
    def _update_failed(self, progress_dialog):
        """Trata falha na atualização."""
        progress_dialog.destroy()
        messagebox.showerror("Atualização", "Não foi possível baixar a atualização. Tente de novo mais tarde.")
    
    def _on_closing(self):
        """Callback ao fechar."""
        self.automation.stop()
        self.save_config()
        self.log("💾 Configurações salvas")
        self.root.destroy()
