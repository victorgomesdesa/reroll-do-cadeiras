"""
Abas da interface principal.
"""
import tkinter as tk
import customtkinter as ctk
from tkinter import messagebox

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.attributes import name_key
from src.config import THEME, UI_CONFIG
from src.ui.components import (
    AttributeRow, PresetSelector, ReadingCard, entry, font, icon_font, label, link, segmented, with_key
)


ITEM_MODES = {"Valores": "values", "Atributos": "attributes", "T7": "t7"}


class BaseTab:
    """Tela com cabeçalho fixo (título e presets) e corpo rolável."""
    preset_type = ""
    mode = ""
    title = ""

    def __init__(self, parent, app):
        """
        Inicializa a tela.
        
        Args:
            parent: Widget pai.
            app: Referência para a aplicação principal.
        """
        self.parent = parent
        self.app = app
        self.entries = []
        self.page = ctk.CTkFrame(parent, fg_color="transparent")
        header = ctk.CTkFrame(self.page, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(18, 10))
        self.segment = None
        if self.mode in ITEM_MODES.values():
            self.segment = segmented(header, list(ITEM_MODES), lambda name: self.app.show_page(ITEM_MODES[name]))
            self.segment.pack(side="left")
        else:
            label(header, self.title, 18, bold=True).pack(side="left")
        self.preset_selector = PresetSelector(
            header,
            on_select=lambda name: self.app.on_preset_selected(self.preset_type, name),
            on_save=lambda: self.app.save_current_preset(self.preset_type),
            on_delete=lambda: self.app.delete_preset_dialog(self.preset_type)
        )
        self.body = ctk.CTkScrollableFrame(self.page, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=(14, 6), pady=(0, 6))
        self._build_ui()
        self.card = ReadingCard(self.body, lambda: self.app.test_capture_detailed(),
                                kinds=self.mode != "dungeon", selected_names=self.selected_names,
                                on_toggle=self.toggle_reading if self.mode in ITEM_MODES.values() else None)

    def selected_names(self):
        return {name_key(row.get_name()) for row in self.entries}

    def toggle_reading(self, name, value, tier):
        matches = [row for row in self.entries if name_key(row.get_name()) == name_key(name)]
        if matches:
            for row in matches:
                self.entries.remove(row)
                row.destroy()
            if not self.entries:
                self.add_row()
        else:
            blank = next((row for row in self.entries if not any(row.to_dict().values())), None)
            if blank:
                self.entries.remove(blank)
                blank.destroy()
            self.add_row(name_val=name, value_val=value.lstrip("+"), tier_val=tier.removeprefix("T"))
        self.card.refresh_actions()
        self.app.refresh_ready()
        self.app.save_config()

    def show(self):
        """Abre a tela."""
        if self.segment:
            self.segment.set(next(name for name, mode in ITEM_MODES.items() if mode == self.mode))
        self.page.pack(fill="both", expand=True)

    def get_entries_data(self):
        """Retorna dados de todas as entradas."""
        return [entry.to_dict() for entry in self.entries if entry.get_name()]

    def clear_entries(self):
        """Remove todas as entradas."""
        for entry in self.entries[:]:
            entry.destroy()
        self.entries.clear()

    def _on_delete_entry(self, entry):
        """Callback para exclusão de entrada."""
        if len(self.entries) <= 1:
            messagebox.showwarning("Aviso", "É necessário ter pelo menos um atributo")
            return
        
        self.entries.remove(entry)
        entry.destroy()
        self.app.log("✓ Atributo removido")
        self.app.save_config()

    def update_instructions(self, hotkeys):
        self.card.test_button.configure(text=with_key("Testar leitura", hotkeys['test']))


class ValuesTab(BaseTab):
    """Todos os atributos com o valor mínimo pedido."""
    preset_type = "values"
    mode = "values"

    def _build_ui(self):
        """Constrói a interface da tela."""
        label(self.body, "Parar quando o item tiver todos estes. O mínimo pode ser 800 ou 15%.",
              color='muted', anchor="w").pack(fill="x", padx=4, pady=(0, 8))
        AttributeRow.heading(self.body, kinds=True)
        self.inner_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        self.inner_frame.pack(fill="x")
        self.add_row()
        link(self.body, "+ Adicionar atributo", self.add_row).pack(anchor="w", pady=(6, 0))

    def add_row(self, name_val="", value_val="", tier_val="", tier_mode="min"):
        """Adiciona uma linha de atributo."""
        entry = AttributeRow(
            self.inner_frame,
            on_delete=self._on_delete_entry,
            name_val=name_val,
            value_val=value_val,
            tier_val=tier_val,
            tier_mode=tier_mode,
            names=self.app.names["item"],
            show_value=True,
            show_required=False,
            kinds=True
        )
        self.entries.append(entry)
        
        if name_val or value_val:
            self.app.root.after(100, self.app.save_config)

    def load_data(self, data):
        """Carrega dados de um preset."""
        self.clear_entries()
        
        for attr in data:
            self.add_row(attr.get('name', ''), attr.get('value', ''), attr.get('tier', ''),
                         attr.get('tier_mode', 'exact' if attr.get('tier') else 'min'))
        
        if not self.entries:
            self.add_row()


class SearchTab(BaseTab):
    """Busca por nome com restrições opcionais."""
    preset_type = "search"
    mode = "attributes"
    help_text = "Mínimo e tier são opcionais. Os obrigatórios contam para o total."
    add_text = "+ Adicionar atributo"
    COUNT_MODES = {"Todos": "ALL", "Pelo menos": "MIN"}

    def _build_ui(self):
        """Constrói a interface da tela."""
        full = self.preset_type == "search"
        count = ctk.CTkFrame(self.body, fg_color="transparent")
        count.pack(fill="x", padx=4, pady=(0, 6))
        label(count, "Parar com", color='muted').pack(side="left", padx=(0, 8))
        self.count_mode = segmented(count, list(self.COUNT_MODES), lambda _: self.app.refresh_ready())
        self.count_mode.set("Todos")
        self.count_mode.pack(side="left")
        self.min_count_entry = entry(count, width=48, justify="center")
        self.min_count_entry.insert(0, "3")
        self.min_count_entry.pack(side="left", padx=8)
        label(count, "destes", color='muted').pack(side="left")
        label(self.body, self.help_text, 12, color='muted', anchor="w").pack(fill="x", padx=4, pady=(0, 6))
        AttributeRow.heading(self.body, full, full, True, kinds=full)
        self.inner_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        self.inner_frame.pack(fill="x")
        self.add_row()
        link(self.body, self.add_text, self.add_row).pack(anchor="w", pady=(6, 0))

    def add_row(self, name_val="", required_val=False, value_val="", tier_val="", tier_mode="min"):
        """Adiciona uma linha de atributo."""
        entry = AttributeRow(
            self.inner_frame,
            on_delete=self._on_delete_entry,
            name_val=name_val,
            show_value=self.preset_type == "search",
            value_val=value_val,
            tier_val=tier_val if self.preset_type == "search" else None,
            tier_mode=tier_mode,
            names=self.app.names["item" if self.preset_type == "search" else "dungeon"],
            show_required=True,
            kinds=self.preset_type == "search"
        )
        if required_val:
            entry.set_required(required_val)
        self.entries.append(entry)
        
        if name_val:
            self.app.root.after(100, self.app.save_config)

    def load_data(self, data):
        """Carrega dados de um preset."""
        self.clear_entries()
        
        for attr in data.get('attributes', []):
            if isinstance(attr, str):
                attr = {"name": attr}
            self.add_row(attr.get('name', ''), attr.get('required', False),
                         attr.get('value', ''), attr.get('tier', ''),
                         attr.get('tier_mode', 'exact' if attr.get('tier') else 'min'))
        
        if not self.entries:
            self.add_row()
        
        self.count_mode.set("Pelo menos" if data.get('mode') == "MIN" else "Todos")
        self.min_count_entry.delete(0, 'end')
        self.min_count_entry.insert(0, data.get('min_count', '3'))

    def get_mode(self):
        """Retorna o modo selecionado."""
        return self.COUNT_MODES[self.count_mode.get()]

    def get_min_count(self):
        """Retorna a contagem mínima."""
        return self.min_count_entry.get()


class DungeonTab(SearchTab):
    """Reroll conjunto dos seis mods já adicionados no NPC."""
    preset_type = "dungeon"
    mode = "dungeon"
    title = "Dungeon"
    help_text = "Abra o Dungeon Master com os 6 mods visíveis. Escolha só os nomes, sem tier ou valor."
    add_text = "+ Adicionar modificador"


class T7Tab(BaseTab):
    """Busca por atributos T7."""
    preset_type = "t7"
    mode = "t7"

    def selected_names(self):
        if self.get_mode() == "SPECIFIC":
            return {name_key(name) for name in self.get_specific_attributes()}
        return set()

    def toggle_reading(self, name, value, tier):
        names = self.get_specific_attributes() if self.get_mode() == "SPECIFIC" else []
        if name_key(name) in self.selected_names():
            names = [attr for attr in names if name_key(attr) != name_key(name)]
        else:
            names.append(name.lower())
        self.mode_var.set("SPECIFIC")
        self.specific_attr_entry.configure(state="normal")
        self.specific_attr_entry.delete(0, "end")
        self.specific_attr_entry.insert(0, ", ".join(names))
        self.card.refresh_actions()
        self.app.refresh_ready()
        self.app.save_config()

    def _build_ui(self):
        """Constrói a interface da tela."""
        self.mode_var = tk.StringVar(value="ANY")
        label(self.body, "Parar quando aparecer um T7. Para combinar tiers, use Atributos.",
              color='muted', anchor="w").pack(fill="x", padx=4, pady=(0, 10))
        for text, value in (("Qualquer atributo T7", "ANY"), ("Só nestes atributos", "SPECIFIC")):
            ctk.CTkRadioButton(self.body, text=text, variable=self.mode_var, value=value, font=font(),
                               text_color=THEME['text'], command=self._on_mode_change).pack(anchor="w", padx=4, pady=5)
        self.specific_attr_entry = entry(self.body, state="disabled")
        self.specific_attr_entry.pack(fill="x", padx=(34, 4), pady=(2, 2))
        label(self.body, "Separe por vírgula: Mana, Health, Strength", 12, color='muted', anchor="w").pack(
            fill="x", padx=34)

    def _on_mode_change(self):
        """Callback quando o modo muda."""
        self.specific_attr_entry.configure(state="normal" if self.mode_var.get() == "SPECIFIC" else "disabled")
        self.app.refresh_ready()

    def get_mode(self):
        """Retorna o modo selecionado."""
        return self.mode_var.get()

    def get_specific_attributes(self):
        """Retorna lista de atributos específicos."""
        text = self.specific_attr_entry.get().strip()
        if not text:
            return []
        # Separa por vírgula e limpa espaços
        return [attr.strip().lower() for attr in text.split(',') if attr.strip()]

    def load_data(self, data):
        """Carrega dados de um preset."""
        if isinstance(data, dict):
            self.mode_var.set(data.get('mode', 'ANY'))
            self.specific_attr_entry.configure(state="normal")
            self.specific_attr_entry.delete(0, 'end')
            attrs = data.get('specific_attributes', [])
            if attrs:
                self.specific_attr_entry.insert(0, ', '.join(attrs))
            self._on_mode_change()

    def get_entries_data(self):
        """Retorna dados da configuração."""
        return {
            'mode': self.get_mode(),
            'specific_attributes': self.get_specific_attributes()
        }


class SkillRow:
    """Linha de configuração de skill para spam."""
    
    def __init__(self, parent, on_delete, key_val="", interval_val="100"):
        """
        Cria uma linha de skill.
        
        Args:
            parent: Widget pai.
            on_delete: Callback para exclusão.
            key_val: Tecla inicial.
            interval_val: Intervalo em ms.
        """
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.frame.pack(fill="x", pady=5, padx=5)
        
        # Tecla
        ctk.CTkLabel(
            self.frame, text="Tecla:",
            font=(UI_CONFIG['font_family'], 11)
        ).pack(side="left", padx=(0, 5))
        
        self.key_entry = ctk.CTkEntry(
            self.frame, width=70, height=35,
            placeholder_text="F1, 1, Q",
            font=(UI_CONFIG['font_family'], 11)
        )
        self.key_entry.pack(side="left", padx=2)
        if key_val:
            self.key_entry.insert(0, key_val)
        
        # Botão capturar tecla
        self.capture_btn = ctk.CTkButton(
            self.frame, text="Capturar", width=80, height=35,
            command=self._capture_key,
            fg_color=THEME['button'], hover_color=THEME['button_hover'], text_color=THEME['text']
        )
        self.capture_btn.pack(side="left", padx=2)
        
        # Intervalo
        ctk.CTkLabel(
            self.frame, text="Intervalo (ms):",
            font=(UI_CONFIG['font_family'], 11)
        ).pack(side="left", padx=(10, 5))
        
        self.interval_entry = ctk.CTkEntry(
            self.frame, width=70, height=35,
            placeholder_text="100",
            font=(UI_CONFIG['font_family'], 11)
        )
        self.interval_entry.pack(side="left", padx=5)
        self.interval_entry.insert(0, interval_val)
        
        # Checkbox ativo
        self.active_var = tk.BooleanVar(value=True)
        self.active_check = ctk.CTkCheckBox(
            self.frame, text="Ativo",
            variable=self.active_var,
            font=(UI_CONFIG['font_family'], 10),
            width=60
        )
        self.active_check.pack(side="left", padx=10)
        
        # Botão remover
        self.delete_btn = ctk.CTkButton(
            self.frame, text="✕", width=35, height=35,
            fg_color="transparent", hover_color=THEME['button_hover'], text_color=THEME['muted'],
            command=lambda: on_delete(self)
        )
        self.delete_btn.pack(side="right", padx=5)
    
    def _capture_key(self):
        """Captura uma tecla pressionada."""
        self.capture_btn.configure(text="...")
        self.key_entry.delete(0, 'end')
        
        import keyboard
        
        def on_key(event):
            key = event.name
            self.key_entry.insert(0, key.upper())
            self.capture_btn.configure(text="Capturar")
            keyboard.unhook(hook)
        
        hook = keyboard.on_press(on_key)
    
    def get_key(self):
        """Retorna a tecla."""
        return self.key_entry.get().strip().lower()
    
    def get_interval(self):
        """Retorna o intervalo em ms."""
        try:
            return int(self.interval_entry.get())
        except:
            return 100
    
    def is_active(self):
        """Retorna se está ativo."""
        return self.active_var.get()
    
    def to_dict(self):
        """Retorna dados como dicionário."""
        return {
            'key': self.get_key(),
            'interval': self.get_interval(),
            'active': self.is_active()
        }
    
    def destroy(self):
        """Remove o widget."""
        self.frame.destroy()


class SkillSpamTab:
    """Aba de spam de skills."""
    
    def __init__(self, parent, app):
        self.page = ctk.CTkFrame(parent, fg_color="transparent")
        self.parent = ctk.CTkScrollableFrame(self.page, fg_color="transparent")
        self.parent.pack(fill="both", expand=True, padx=6, pady=6)
        self.app = app
        self.skill_rows = []
        self.target_window = None
        self._build_ui()
    
    def show(self):
        """Abre a tela."""
        self.page.pack(fill="both", expand=True)
    
    def _build_ui(self):
        """Constrói a interface da aba."""
        # Header
        header_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        header_frame.pack(fill="x", padx=15, pady=(15, 10))
        
        ctk.CTkLabel(
            header_frame, text="Skill Spam",
            font=(UI_CONFIG['font_family'], 18, "bold"), text_color=THEME['text']
        ).pack(side="left")
        
        # Explicação
        info_frame = ctk.CTkFrame(self.parent, corner_radius=10, fg_color=THEME['card'])
        info_frame.pack(fill="x", padx=15, pady=(0, 15))
        
        ctk.CTkLabel(
            info_frame,
            text="Envia teclas automaticamente para o programa selecionado.\n"
                 "Configure as teclas e intervalos, depois inicie o spam.",
            font=(UI_CONFIG['font_family'], 11),
            text_color=THEME['muted'],
            justify="left"
        ).pack(padx=15, pady=15, anchor="w")
        
        # Seleção de programa
        program_frame = ctk.CTkFrame(self.parent, corner_radius=10, fg_color=THEME['card'])
        program_frame.pack(fill="x", pady=10, padx=15)
        
        ctk.CTkLabel(
            program_frame, text="Programa Alvo:",
            font=(UI_CONFIG['font_family'], 12, "bold")
        ).pack(side="left", padx=15, pady=15)
        
        self.program_combo = ctk.CTkComboBox(
            program_frame, width=300, height=35,
            values=["Clique para atualizar..."],
            font=(UI_CONFIG['font_family'], 11),
            state="readonly"
        )
        self.program_combo.pack(side="left", padx=10, pady=15)
        self.program_combo.set("Selecione um programa")
        
        self.refresh_btn = ctk.CTkButton(
            program_frame, text="\ue72c", font=icon_font(), width=40, height=35,
            command=self._refresh_programs,
            fg_color=THEME['button'], hover_color=THEME['button_hover'], text_color=THEME['text']
        )
        self.refresh_btn.pack(side="left", padx=5, pady=15)
        
        # Hotkey para iniciar/parar
        hotkey_frame = ctk.CTkFrame(self.parent, corner_radius=10, fg_color=THEME['card'])
        hotkey_frame.pack(fill="x", pady=10, padx=15)
        
        ctk.CTkLabel(
            hotkey_frame, text="Tecla Iniciar/Parar:",
            font=(UI_CONFIG['font_family'], 12, "bold")
        ).pack(side="left", padx=15, pady=15)
        
        self.hotkey_entry = ctk.CTkEntry(
            hotkey_frame, width=100, height=35,
            placeholder_text="Nenhuma",
            font=(UI_CONFIG['font_family'], 11)
        )
        self.hotkey_entry.pack(side="left", padx=10, pady=15)
        self.hotkey_entry.insert(0, "F8")
        # Atualiza hotkeys quando o usuário sair do campo
        self.hotkey_entry.bind('<FocusOut>', lambda e: self.app.setup_global_hotkeys())
        # Campo apagado desliga a tecla na hora
        self.hotkey_entry.bind('<KeyRelease>', lambda e: self.get_hotkey() or self.app.setup_global_hotkeys())
        
        self.hotkey_btn = ctk.CTkButton(
            hotkey_frame, text="Capturar",
            command=self._capture_hotkey,
            width=100, height=35,
            fg_color=THEME['button'], hover_color=THEME['button_hover'], text_color=THEME['text']
        )
        self.hotkey_btn.pack(side="left", padx=5, pady=15)
        
        # Status
        self.status_label = ctk.CTkLabel(
            hotkey_frame, text="Parado",
            font=(UI_CONFIG['font_family'], 11, "bold"),
            text_color=THEME['muted']
        )
        self.status_label.pack(side="right", padx=15, pady=15)
        
        # Frame de skills
        skills_header = ctk.CTkFrame(self.parent, fg_color="transparent")
        skills_header.pack(fill="x", padx=15, pady=(10, 5))
        
        ctk.CTkLabel(
            skills_header, text="Skills para Spam:",
            font=(UI_CONFIG['font_family'], 12, "bold")
        ).pack(side="left")
        
        # Frame scrollável para skills
        self.skills_frame = ctk.CTkScrollableFrame(self.parent, corner_radius=10, height=150, fg_color=THEME['card'])
        self.skills_frame.pack(fill="x", padx=15, pady=(0, 10))
        
        # Adicionar primeira skill
        self.add_skill_row()
        
        # Botões
        buttons_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        buttons_frame.pack(fill="x", padx=15, pady=10)
        
        ctk.CTkButton(
            buttons_frame, text="Adicionar Skill",
            command=self.add_skill_row,
            height=40, width=150,
            font=(UI_CONFIG['font_family'], 12, "bold"),
            fg_color=THEME['button'], hover_color=THEME['button_hover'], text_color=THEME['text']
        ).pack(side="left", padx=5)
        
        self.start_btn = ctk.CTkButton(
            buttons_frame, text="Iniciar",
            command=lambda: self.app.toggle_skill_spam(),
            height=40, width=180,
            font=(UI_CONFIG['font_family'], 12, "bold"),
            fg_color=THEME['start'], hover_color=THEME['start_hover']
        )
        self.start_btn.pack(side="right", padx=5)
        
        # Instruções
        ctk.CTkLabel(
            self.parent,
            text="Teclas: a-z, 0-9, F1-F12, Insert, Delete, Home, End, PageUp/Down, Setas, Numpad | Mín: 50ms",
            text_color=THEME['muted'], wraplength=600,
            font=(UI_CONFIG['font_family'], 10)
        ).pack(pady=(5, 15), padx=15)
        
        # Atualiza lista de programas
        self.app.root.after(500, self._refresh_programs)
    
    def add_skill_row(self, key_val="", interval_val="100"):
        """Adiciona uma linha de skill."""
        row = SkillRow(
            self.skills_frame,
            on_delete=self._on_delete_skill,
            key_val=key_val,
            interval_val=str(interval_val)
        )
        self.skill_rows.append(row)
    
    def _on_delete_skill(self, row):
        """Remove uma skill."""
        if len(self.skill_rows) <= 1:
            messagebox.showwarning("Aviso", "É necessário ter pelo menos uma skill")
            return
        
        self.skill_rows.remove(row)
        row.destroy()
    
    def _refresh_programs(self):
        """Atualiza lista de programas abertos."""
        try:
            import win32gui
            
            windows = []
            
            def enum_handler(hwnd, results):
                if win32gui.IsWindowVisible(hwnd):
                    title = win32gui.GetWindowText(hwnd)
                    if title and len(title) > 1:
                        results.append(title)
            
            win32gui.EnumWindows(enum_handler, windows)
            
            # Remove duplicatas e ordena
            windows = sorted(list(set(windows)))
            
            if windows:
                self.program_combo.configure(values=windows)
                self.app.log(f"✓ {len(windows)} programas encontrados")
            else:
                self.program_combo.configure(values=["Nenhum programa encontrado"])
                
        except ImportError:
            # Fallback se win32gui não estiver disponível
            self.program_combo.configure(values=["Instale pywin32: pip install pywin32"])
            self.app.log("⚠️ pywin32 não instalado")
        except Exception as e:
            self.app.log(f"Erro ao listar programas: {e}")
    
    def _capture_hotkey(self):
        """Captura uma tecla para hotkey."""
        self.hotkey_btn.configure(text="Pressione...")
        self.hotkey_entry.delete(0, 'end')
        
        import keyboard
        
        def on_key(event):
            key = event.name
            self.hotkey_entry.insert(0, key.upper())
            self.hotkey_btn.configure(text="Capturar")
            keyboard.unhook(hook)
            # Atualiza os hotkeys globais imediatamente
            self.app.root.after(100, self.app.setup_global_hotkeys)
        
        hook = keyboard.on_press(on_key)
    
    def get_selected_program(self):
        """Retorna o programa selecionado."""
        return self.program_combo.get()
    
    def get_hotkey(self):
        """Retorna a hotkey configurada."""
        return self.hotkey_entry.get().strip().lower()
    
    def get_skills_data(self):
        """Retorna dados de todas as skills ativas."""
        return [row.to_dict() for row in self.skill_rows if row.is_active() and row.get_key()]
    
    def set_running(self, is_running):
        """Atualiza o estado visual."""
        if is_running:
            self.start_btn.configure(
                text="Parar",
                fg_color=THEME['stop'],
                hover_color=THEME['stop_hover']
            )
            self.status_label.configure(
                text="Rodando...",
                text_color=THEME['ok']
            )
        else:
            self.start_btn.configure(
                text="Iniciar",
                fg_color=THEME['start'],
                hover_color=THEME['start_hover']
            )
            self.status_label.configure(
                text="Parado",
                text_color=THEME['muted']
            )
    
    def load_data(self, data):
        """Carrega dados salvos."""
        if not isinstance(data, dict):
            return
        
        # Limpa skills existentes
        for row in self.skill_rows[:]:
            row.destroy()
        self.skill_rows.clear()
        
        # Carrega skills
        skills = data.get('skills', [])
        for skill in skills:
            self.add_skill_row(
                key_val=skill.get('key', ''),
                interval_val=skill.get('interval', 100)
            )
        
        if not self.skill_rows:
            self.add_skill_row()
        
        # Carrega hotkey
        if data.get('hotkey') is not None:  # vazio é uma escolha: sem tecla
            self.hotkey_entry.delete(0, 'end')
            if data['hotkey']:
                self.hotkey_entry.insert(0, data['hotkey'])
        
        # Carrega programa
        if data.get('program'):
            self.program_combo.set(data['program'])
    
    def get_entries_data(self):
        """Retorna dados para salvar."""
        return {
            'skills': self.get_skills_data(),
            'hotkey': self.get_hotkey(),
            'program': self.get_selected_program()
        }
