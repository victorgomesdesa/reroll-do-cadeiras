"""
Aplicação principal - Reroll do Cadeiras.
Classe principal que integra todos os módulos.
"""
import tkinter as tk
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import ImageTk
import time
import threading
import keyboard
import os
import sys

from src.config import (
    APP_VERSION, AUTO, COLORS, DEFAULT_HOTKEYS, DEFAULT_SETTINGS, MANUAL,
    UI_CONFIG, capture_source, get_icon_path
)
from src.catalog import DUNGEON_NAMES, ITEM_NAMES, new_names, unknown_names
from src.presets import PresetManager, ConfigManager
from src.ocr_engine import AutoReader, OCREngine, OCRReader
from src.readers import JsonReader
from src.attributes import Criteria, name_key
from src.automation import AutomationEngine
from src.updater import AutoUpdater
from src.window import find_game
from src.ui.tabs import ValuesTab, SearchTab, DungeonTab, T7Tab, SkillSpamTab
from src.ui.components import LogWindow, StatusBar
from src.ui.dialogs import HotkeySettingsDialog, NewPresetDialog, UpdateDialog, UpdateProgressDialog


# Configurar CustomTkinter
ctk.set_appearance_mode(UI_CONFIG['appearance_mode'])
ctk.set_default_color_theme(UI_CONFIG['color_theme'])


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
        self.colors = COLORS
        
        self.regions = {}
        self.json_path = ""
        self.names = {"item": list(ITEM_NAMES), "dungeon": list(DUNGEON_NAMES)}
        self.learned = {"item": [], "dungeon": []}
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
        
        # Carregar configurações
        self.load_config()
        self._show_region()
        
        # Configurar hotkeys APÓS carregar config (para usar hotkeys salvos)
        self.setup_global_hotkeys()
        
        # Verificar atualizações automaticamente ao iniciar
        self.root.after(2000, self._check_updates_auto)
        
        # Eventos
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
    
    def _setup_window(self):
        """Configura a janela principal."""
        self.root.title(UI_CONFIG['window_title'])
        self.root.geometry(UI_CONFIG['window_size'])
        self.root.minsize(*UI_CONFIG['window_min_size'])
        
        # Ícone
        try:
            icon_path = get_icon_path()
            if os.path.exists(icon_path):
                self.root.iconphoto(True, tk.PhotoImage(file=icon_path))
        except:
            pass
    
    def _setup_ui(self):
        """Constrói a interface do usuário."""
        # Grid responsivo
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(0, weight=1)
        
        # Container principal scrollável
        main_container = ctk.CTkScrollableFrame(self.root, fg_color="transparent")
        main_container.grid(row=0, column=0, sticky="nsew", padx=20, pady=20)
        main_container.grid_columnconfigure(0, weight=1)
        
        self._build_header(main_container)
        self._build_tabs(main_container)
        self._build_controls(main_container)
        self._build_footer(main_container)
        
        # Hotkeys serão configurados após load_config()
    
    def _build_header(self, parent):
        """Constrói o cabeçalho."""
        header_frame = ctk.CTkFrame(parent, fg_color="transparent")
        header_frame.grid(row=0, column=0, sticky="ew", pady=(0, 15))
        header_frame.grid_columnconfigure(1, weight=1)
        
        # Título
        ctk.CTkLabel(
            header_frame, text="⚡ Reroll do Cadeiras",
            font=(UI_CONFIG['font_family'], 24, "bold")
        ).grid(row=0, column=0, sticky="w")
        
        # Créditos
        ctk.CTkLabel(
            header_frame, text="por Victor Gomes de Sá",
            font=(UI_CONFIG['font_family'], 10),
            text_color="gray60"
        ).grid(row=1, column=0, sticky="w", pady=(0, 5))
        
        # Botão de configurações
        self.settings_btn = ctk.CTkButton(
            header_frame, text="⚙",
            command=self._open_hotkeys_settings,
            width=45, height=45,
            font=(UI_CONFIG['font_family'], 24),
            fg_color="transparent", hover_color="gray30",
            corner_radius=10
        )
        self.settings_btn.grid(row=0, column=2, rowspan=2, sticky="ne", padx=(10, 0))
    
    def _build_tabs(self, parent):
        """Constrói as abas."""
        self.tabview = ctk.CTkTabview(
            parent, command=self._show_region,
            corner_radius=10,
            segmented_button_fg_color=("gray85", "gray25"),
            segmented_button_selected_color=("#3b82f6", "#2563eb"),
            segmented_button_selected_hover_color=("#2563eb", "#1d4ed8"),
            segmented_button_unselected_color=("gray85", "gray25"),
            segmented_button_unselected_hover_color=("gray75", "gray35")
        )
        self.tabview.grid(row=1, column=0, sticky="nsew", pady=(0, 15))
        
        # Aumentar tamanho das abas
        self.tabview._segmented_button.configure(font=(UI_CONFIG['font_family'], 12, "bold"))
        
        # Criar abas
        self.tabview.add("🎯 Valores Específicos")
        self.tabview.add("🔍 Busca de Atributos")
        self.tabview.add("⭐ Buscar T7")
        self.tabview.add("🏰 Dungeons")
        self.tabview.add("⚡ Skill Spam")
        
        # Instanciar abas
        self.tab_values = ValuesTab(self.tabview.tab("🎯 Valores Específicos"), self)
        self.tab_search = SearchTab(self.tabview.tab("🔍 Busca de Atributos"), self)
        self.tab_t7 = T7Tab(self.tabview.tab("⭐ Buscar T7"), self)
        self.tab_dungeon = DungeonTab(self.tabview.tab("🏰 Dungeons"), self)
        self.tab_skill_spam = SkillSpamTab(self.tabview.tab("⚡ Skill Spam"), self)
    
    def _build_controls(self, parent):
        """Constrói os controles inferiores."""
        controls_card = ctk.CTkFrame(parent, corner_radius=15, border_width=2)
        controls_card.grid(row=2, column=0, sticky="ew", pady=(20, 0))
        controls_card.grid_columnconfigure(0, weight=1)
        
        self._build_region_section(controls_card)
        self._build_settings_section(controls_card)
        self._build_buttons_section(controls_card)
        
        self.controls_card = controls_card
    
    def _build_region_section(self, parent):
        """Constrói a seção de região de captura."""
        region_container = ctk.CTkFrame(parent, fg_color="transparent")
        region_container.grid(row=0, column=0, sticky="ew", padx=20, pady=15)
        region_container.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(
            region_container, text="📍 Leitura",
            font=(UI_CONFIG['font_family'], 14, "bold")
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))
        
        buttons_row = ctk.CTkFrame(region_container, fg_color="transparent")
        buttons_row.grid(row=1, column=0, sticky="ew")
        
        self.btn_region = ctk.CTkButton(
            buttons_row, text=f"🎯 Marcar Área Manual ({self.hotkeys['region']})",
            command=self.select_region_visual, height=35
        )
        self.btn_region.pack(side="left", padx=(0, 10))
        
        self.btn_test = ctk.CTkButton(
            buttons_row, text=f"🔍 Testar Captura ({self.hotkeys['test']})",
            command=self.test_capture_detailed, height=35,
            fg_color="gray40"
        )
        self.btn_test.pack(side="left")
        self.source = ctk.CTkOptionMenu(
            buttons_row, values=[AUTO, MANUAL, "JSON"], command=self._change_source, width=130
        )
        self.source.pack(side="left", padx=12)
        
        self.region_label = ctk.CTkLabel(
            region_container, text="● Região não configurada",
            text_color="#f59e0b"
        )
        self.region_label.grid(row=2, column=0, sticky="w", pady=(10, 0))
        
        # Separador
        ctk.CTkFrame(parent, height=2, fg_color="gray30").grid(
            row=1, column=0, sticky="ew", padx=20, pady=10
        )
    
    def _build_settings_section(self, parent):
        """Constrói a seção de configurações."""
        config_container = ctk.CTkFrame(parent, fg_color="transparent")
        config_container.grid(row=2, column=0, sticky="ew", padx=20, pady=15)
        
        ctk.CTkLabel(
            config_container, text="⚙️ Configurações",
            font=(UI_CONFIG['font_family'], 14, "bold")
        ).grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, 10))
        
        settings_row = ctk.CTkFrame(config_container, fg_color="transparent")
        settings_row.grid(row=1, column=0, sticky="w")
        
        # Delay
        ctk.CTkLabel(settings_row, text="Delay (s):").pack(side="left", padx=(0, 5))
        ctk.CTkEntry(
            settings_row, textvariable=self.delay_var,
            width=70, placeholder_text="0.1"
        ).pack(side="left", padx=(0, 20))
        
        # Click delay
        ctk.CTkLabel(settings_row, text="Click (ms):").pack(side="left", padx=(0, 5))
        ctk.CTkEntry(
            settings_row, textvariable=self.click_delay_var,
            width=70, placeholder_text="20"
        ).pack(side="left", padx=(0, 20))
        
        # Max tentativas
        ctk.CTkLabel(settings_row, text="Max:").pack(side="left", padx=(0, 5))
        ctk.CTkEntry(
            settings_row, textvariable=self.max_attempts_var,
            width=80, placeholder_text="1000"
        ).pack(side="left")
        
        # Separador
        ctk.CTkFrame(parent, height=2, fg_color="gray30").grid(
            row=3, column=0, sticky="ew", padx=20, pady=10
        )
    
    def _build_buttons_section(self, parent):
        """Constrói a seção de botões de controle."""
        control_container = ctk.CTkFrame(parent, fg_color="transparent")
        control_container.grid(row=4, column=0, sticky="ew", padx=20, pady=15)
        control_container.grid_columnconfigure(0, weight=1)
        
        buttons_control = ctk.CTkFrame(control_container, fg_color="transparent")
        buttons_control.grid(row=0, column=0)
        
        self.start_button = ctk.CTkButton(
            buttons_control, text=f"▶ INICIAR ({self.hotkeys['start']})",
            command=self.start_automation,
            width=180, height=45,
            font=(UI_CONFIG['font_family'], 13, "bold"),
            fg_color="#047857", hover_color="#065f46",
            text_color="white"
        )
        self.start_button.pack(side="left", padx=5)
        
        self.stop_button = ctk.CTkButton(
            buttons_control, text=f"⬛ PARAR ({self.hotkeys['stop']})",
            command=self.stop_automation,
            width=180, height=45,
            font=(UI_CONFIG['font_family'], 13, "bold"),
            fg_color="#b91c1c", hover_color="#991b1b",
            text_color="white",
            state="disabled"
        )
        self.stop_button.pack(side="left", padx=5)
        
        ctk.CTkButton(
            buttons_control, text="📊 Log Detalhado",
            command=self.log_window.open,
            width=150, height=45,
            font=(UI_CONFIG['font_family'], 13, "bold"),
            fg_color="#4b5563", hover_color="#374151",
            text_color="white"
        ).pack(side="left", padx=5)
        
        # Status
        self.status_label = ctk.CTkLabel(
            control_container, text="● Aguardando configuração...",
            font=(UI_CONFIG['font_family'], 10),
            text_color="gray60"
        )
        self.status_label.grid(row=1, column=0, pady=(10, 0))
    
    def _build_footer(self, parent):
        """Constrói o rodapé."""
        footer_frame = ctk.CTkFrame(parent, fg_color="transparent")
        footer_frame.grid(row=3, column=0, sticky="ew", pady=(15, 0))
        footer_frame.grid_columnconfigure(1, weight=1)
        
        # Toggle de tema
        theme_switch = ctk.CTkSwitch(
            footer_frame, text="🌙 Modo Dark",
            command=self._toggle_theme,
            font=(UI_CONFIG['font_family'], 11)
        )
        theme_switch.grid(row=0, column=0, sticky="w")
        theme_switch.select()
        
        # Versão e atualização
        version_frame = ctk.CTkFrame(footer_frame, fg_color="transparent")
        version_frame.grid(row=0, column=2, sticky="e")
        
        ctk.CTkLabel(
            version_frame, text=f"v{APP_VERSION}",
            font=(UI_CONFIG['font_family'], 10), text_color="gray50"
        ).pack(side="left", padx=(0, 10))
        
        ctk.CTkButton(
            version_frame, text="🔄 Verificar Atualizações",
            command=self._check_updates_manual,
            width=160, height=28,
            font=(UI_CONFIG['font_family'], 10),
            fg_color="gray30", hover_color="gray40"
        ).pack(side="left")
    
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
        self.root.bind(f'<{self.hotkeys["region"]}>', lambda e: self.select_region_visual())
        self.root.bind(f'<{self.hotkeys["test"]}>', lambda e: self.test_capture_detailed())
        self.root.bind(f'<{self.hotkeys["start"]}>', lambda e: self.start_automation())
        self.root.bind(f'<{self.hotkeys["stop"]}>', lambda e: self.stop_automation())
    
    def setup_global_hotkeys(self):
        """Configura atalhos globais."""
        try:
            keyboard.unhook_all_hotkeys()
        except:
            pass
        
        try:
            self._setup_local_hotkeys(False)
            for action, callback in (("region", self.select_region_visual),
                                     ("test", self.test_capture_detailed),
                                     ("start", self.start_automation)):
                keyboard.add_hotkey(self.hotkeys[action].lower(), self.root.after, args=(0, callback))

            def cancel():
                self.automation.stop()
                self.root.after(0, self.stop_automation)

            keyboard.add_hotkey(self.hotkeys['stop'].lower(), cancel)
            
            # Hotkey do Skill Spam
            skill_spam_hotkey = self.tab_skill_spam.get_hotkey()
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
                self.region_label.configure(
                    text=f"✓ Região: {left},{top} → {right},{bottom} ({width}x{height}px)",
                    text_color="#10b981"
                )
                
                self.log(f"✓ Região selecionada: {width}x{height}px")
                self.save_config()
        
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
        return {
            "🎯 Valores Específicos": ("values", self.tab_values),
            "🔍 Busca de Atributos": ("attributes", self.tab_search),
            "⭐ Buscar T7": ("t7", self.tab_t7),
            "🏰 Dungeons": ("dungeon", self.tab_dungeon),
        }.get(self.tabview.get(), (None, None))

    def _change_source(self, value):
        if value == "JSON":
            path = filedialog.askopenfilename(title="Exportação autorizada", filetypes=[("JSON", "*.json")])
            if path:
                self.json_path = path
            else:
                self.source.set(AUTO)
        self._show_region()

    def _show_region(self):
        mode, _ = self._mode()
        self.region = self.regions.get("dungeon" if mode == "dungeon" else "item")
        if self.source.get() == "JSON":
            label = f"JSON • {self.json_path}"
        elif self.source.get() == AUTO:
            label = ("Automático • abra o Dungeon Master com os seis mods visíveis" if mode == "dungeon"
                     else "Automático • deixe o mouse sobre o item, em qualquer monitor")
        elif self.region:
            x, y, right, bottom = self.region
            label = f"Região de {'dungeon' if mode == 'dungeon' else 'item'} • {right-x}×{bottom-y} px"
        else:
            label = "Marque a área com " + self.hotkeys["region"]
        self.region_label.configure(text=label)

    def _reader(self, mode):
        dungeon = mode == "dungeon"
        if self.source.get() == "JSON":
            return JsonReader(self.json_path, dungeon)
        if self.source.get() == AUTO:
            return AutoReader(dungeon)
        region = self.regions.get("dungeon" if dungeon else "item")
        if not region:
            raise ValueError("Marque a área desta aba primeiro ou use Automático.")
        return OCRReader(region, dungeon)

    def test_capture_detailed(self):
        """Prévia e automação usam a mesma fonte e as mesmas regras."""
        if self.is_running:
            return
        mode, tab = self._mode()
        if not mode:
            return
        try:
            reading = self._reader(mode).read()
            lines = []
            if reading.implicits:
                lines.extend(["Implicits (fora da busca)", *map(str, reading.implicits), ""])
            lines.extend(["Modifiers", *map(str, reading.modifiers)])
            if reading.button:
                lines.append(f"Reroll Mods em {reading.button}")
            if reading.text:
                self.log_to_detail(reading.text)
            try:
                reading.validate(mode == "dungeon", mode == "t7")
                criteria = Criteria.from_tab(mode, tab)
                if any(rule.tier is not None for rule in criteria.rules):
                    reading.validate(False, True)
                found, reason = criteria.check(reading.modifiers)
                lines.extend(["", ("Alvo atingido" if found else "Alvo pendente") + " • " + reason])
            except ValueError as exc:
                lines.extend(["", str(exc)])
                if not reading.modifiers:
                    lines.append(reading.text[:300])
            if mode == "t7":
                n = sum(a.tier == 7 for a in reading.modifiers)
                self.tab_t7.test_result_label.configure(text=f"{n} atributo(s) T7")
            summary = "\n".join(lines)
            self.log_to_detail(summary)
            messagebox.showinfo("Teste sem cliques", summary)
        except Exception as exc:
            messagebox.showerror("Erro de leitura", str(exc))

    def learn(self, mode, modifiers):
        """Acrescenta à lista os nomes novos de uma leitura válida."""
        self.add_names("dungeon" if mode == "dungeon" else "item", [a.key for a in modifiers])

    def add_names(self, kind, names):
        found = new_names(names, self.names[kind])
        self.names[kind].extend(found)
        self.learned[kind].extend(found)

    def _names_confirmed(self, mode, tab):
        """Evita gastar recursos por um nome digitado errado."""
        rows = tab.get_entries_data()
        if mode == "t7":
            rows = rows["specific_attributes"] if rows["mode"] == "SPECIFIC" else []
        unknown = unknown_names(rows, self.names["dungeon" if mode == "dungeon" else "item"], self.confirmed_names)
        if not unknown:
            return True
        lines = [f"{name} não está na lista." + (f" Você quis dizer {near}?" if near else "")
                 for name, near in unknown]
        if messagebox.askyesno("Confira os nomes", "\n".join(lines) + "\n\nUsar assim mesmo?"):
            self.confirmed_names.update(name_key(name) for name, _ in unknown)
            self.update_status(f"Nomes confirmados. Volte ao jogo e aperte {self.hotkeys['start']}.", "warning")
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
            messagebox.showwarning("Verifique a configuração", str(exc))
            return
        if not self._names_confirmed(mode, tab):
            return
        if not self.automation.start(mode, reader, criteria, delay, click_delay, limit):
            self.update_status("Aguarde o fim da leitura anterior antes de iniciar novamente.", "warning")
            return
        self.is_running = True
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.update_status("▶️ Iniciando...", "info")
        self.log(f"▶️ Automação iniciada ({mode})")

    def stop_automation(self):
        """Para a automação."""
        self.is_running = False
        self.automation.stop()
        
        try:
            self.start_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self.update_status("⬛ Pronto para iniciar", 'info')
            self.log("⬛ Automação PARADA")
            self.log_to_detail("\n⬛ AUTOMAÇÃO INTERROMPIDA", 'warning')
        except Exception as e:
            print(f"Erro ao parar: {e}")
    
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
        if tab_type == 'values':
            return self.tab_values.preset_selector
        elif tab_type == 'search':
            return self.tab_search.preset_selector
        elif tab_type == 't7':
            return self.tab_t7.preset_selector
        else:
            return self.tab_dungeon.preset_selector
    
    def _create_new_preset_dialog(self, tab_type):
        """Abre diálogo para criar novo preset."""
        combo = self._get_preset_combo(tab_type)
        preset_names = self.preset_manager.get_preset_names(tab_type)
        if preset_names:
            combo.set_selected(preset_names[0])
        
        def on_create(name):
            self._save_preset(tab_type, name)
            combo.set_selected(name)
        
        NewPresetDialog(self.root, preset_names, on_create)
    
    def _save_preset(self, tab_type, name):
        """Salva um preset."""
        if tab_type == 'values':
            data = self.tab_values.get_entries_data()
        elif tab_type == 'search':
            data = {
                'attributes': self.tab_search.get_entries_data(),
                'mode': self.tab_search.get_mode(),
                'min_count': self.tab_search.get_min_count()
            }
        elif tab_type == 't7':
            data = self.tab_t7.get_entries_data()
        else:
            data = {
                'attributes': self.tab_dungeon.get_entries_data(),
                'mode': self.tab_dungeon.get_mode(),
                'min_count': self.tab_dungeon.get_min_count()
            }
        
        self.preset_manager.save_preset(tab_type, name, data)
        self._update_preset_combos()
        self.log(f"💾 Preset '{name}' salvo")
    
    def _load_preset(self, tab_type, name):
        """Carrega um preset."""
        if name == "+ Novo Preset" or not name:
            return
        
        data = self.preset_manager.get_preset(tab_type, name)
        if data is None:
            return
        
        if tab_type == 'values':
            self.tab_values.load_data(data)
            self.tab_values.preset_selector.set_selected(name)
        elif tab_type == 'search':
            self.tab_search.load_data(data)
            self.tab_search.preset_selector.set_selected(name)
        elif tab_type == 't7':
            self.tab_t7.load_data(data)
            self.tab_t7.preset_selector.set_selected(name)
        else:
            self.tab_dungeon.load_data(data)
            self.tab_dungeon.preset_selector.set_selected(name)
        
        self.log(f"📂 Preset '{name}' carregado")
    
    def _update_preset_combos(self):
        """Atualiza os combos de presets."""
        self.preset_manager.ensure_default_presets()
        
        for tab_type in ['values', 'search', 't7', 'dungeon']:
            names = self.preset_manager.get_preset_names(tab_type) + ["+ Novo Preset"]
            combo = self._get_preset_combo(tab_type)
            combo.update_values(names)
    
    # ============================================
    # MÉTODOS DE CONFIGURAÇÃO
    # ============================================
    
    def save_config(self):
        """Salva configurações."""
        try:
            active_tab_name = self.tabview.get()
            tab_map = {
                "🎯 Valores Específicos": 0,
                "🔍 Busca de Atributos": 1,
                "⭐ Buscar T7": 2,
                "🏰 Dungeons": 3,
                "⚡ Skill Spam": 4
            }
            active_tab = tab_map.get(active_tab_name, 0)
            
            config = {
                'regions': self.regions,
                'source': "JSON" if self.source.get() == "JSON" else "OCR",
                'capture_mode': "manual" if self.source.get() == MANUAL else "auto",
                'learned_names': self.learned,
                'json_path': self.json_path,
                'attributes': self.tab_values.get_entries_data(),
                'search_attributes': self.tab_search.get_entries_data(),
                'dungeon_attributes': self.tab_dungeon.get_entries_data(),
                't7_config': self.tab_t7.get_entries_data(),
                'skill_spam_config': self.tab_skill_spam.get_entries_data(),
                'delay': self.delay_var.get(),
                'click_delay': self.click_delay_var.get(),
                'max_attempts': self.max_attempts_var.get(),
                'active_tab': active_tab,
                'min_attributes_mode': self.tab_search.get_mode(),
                'min_attributes_count': self.tab_search.get_min_count(),
                'dungeon_min_mode': self.tab_dungeon.get_mode(),
                'dungeon_min_count': self.tab_dungeon.get_min_count(),
                'hotkeys': self.hotkeys
            }
            
            self.config_manager.save_config(config)
            
        except Exception as e:
            self.log(f"⚠️ Erro ao salvar: {e}")
    
    def load_config(self):
        """Carrega configurações."""
        try:
            config = self.config_manager.load_config()
            if not config:
                self._update_preset_combos()
                return

            self.regions = config.get("regions", {"item": config.get("region")})
            self.json_path = config.get("json_path", "")
            self.source.set(capture_source(config))
            for kind, names in config.get("learned_names", {}).items():
                self.add_names(kind, names)
            # Delays
            if config.get('delay'):
                self.delay_var.set(config['delay'])
            if config.get('click_delay'):
                self.click_delay_var.set(config['click_delay'])
            if config.get('max_attempts'):
                self.max_attempts_var.set(config['max_attempts'])
            
            self.tab_values.load_data(config.get("attributes", []))
            self.tab_search.load_data({
                "attributes": config.get("search_attributes", []),
                "mode": config.get("min_attributes_mode", "ALL"),
                "min_count": config.get("min_attributes_count", "3"),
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
            if config.get('active_tab') is not None:
                try:
                    tab_names = ["🎯 Valores Específicos", "🔍 Busca de Atributos", "⭐ Buscar T7", "🏰 Dungeons", "⚡ Skill Spam"]
                    idx = config['active_tab']
                    if 0 <= idx < len(tab_names):
                        self.tabview.set(tab_names[idx])
                except:
                    pass
            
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
    
    def update_status(self, text, status_type='info'):
        """Atualiza o status."""
        color_map = {
            'success': self.colors['success'],
            'warning': self.colors['warning'],
            'danger': self.colors['danger'],
            'info': self.colors['dark'],
            'running': self.colors['accent']
        }
        
        icon_map = {
            'success': '✓',
            'warning': '⚠',
            'danger': '✗',
            'info': '●',
            'running': '▶'
        }
        
        color = color_map.get(status_type, self.colors['success'])
        icon = icon_map.get(status_type, '●')
        
        self.status_label.configure(text=f"{icon} {text}", text_color=color)
        self.root.update_idletasks()
    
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
        self.btn_region.configure(text=f"🎯 Marcar Área Manual ({self.hotkeys['region']})")
        self.btn_test.configure(text=f"🔍 Testar Captura ({self.hotkeys['test']})")
        self.start_button.configure(text=f"▶ INICIAR ({self.hotkeys['start']})")
        self.stop_button.configure(text=f"⬛ PARAR ({self.hotkeys['stop']})")
        self.tab_dungeon.update_instructions(self.hotkeys)
        self.tab_t7.update_instructions(self.hotkeys)
    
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
                    "Erro", f"Erro: {result['error']}"
                ))
            else:
                self.root.after(0, lambda: messagebox.showinfo(
                    "✓ Atualizado", f"Versão {APP_VERSION} é a mais recente"
                ))
        
        threading.Thread(target=check, daemon=True).start()
    
    def _perform_update(self, updater, download_url):
        """Executa atualização."""
        progress_dialog = UpdateProgressDialog(self.root)
        
        def do_update():
            success = updater.download_and_install(
                download_url,
                progress_dialog.update_progress
            )
            if success:
                self.root.after(100, lambda: self._finish_update(progress_dialog))
            else:
                self.root.after(0, lambda: self._update_failed(progress_dialog))
        
        threading.Thread(target=do_update, daemon=True).start()
    
    def _finish_update(self, progress_dialog):
        """Finaliza atualização."""
        progress_dialog.destroy()
        messagebox.showinfo("✓ Atualização", "Atualização baixada! Reiniciando...")
        self.root.quit()
    
    def _update_failed(self, progress_dialog):
        """Trata falha na atualização."""
        progress_dialog.destroy()
        messagebox.showerror("Erro", "Falha ao instalar atualização")
    
    def _on_closing(self):
        """Callback ao fechar."""
        self.automation.stop()
        self.save_config()
        self.log("💾 Configurações salvas")
        self.root.destroy()
