"""
Componentes de UI reutilizáveis.
Widgets customizados e helpers para construção da interface.
"""
import tkinter as tk
import customtkinter as ctk

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.attributes import name_key
from src.catalog import implicit_kind, search
from src.config import THEME, UI_CONFIG, get_icon_path
from src.ui.icons import kind_badge


CHECK, CROSS = "\ue73e", "\ue711"


def font(size=13, bold=False):
    return (UI_CONFIG['font_family'], size, "bold") if bold else (UI_CONFIG['font_family'], size)


def icon_font(size=14):
    return (UI_CONFIG['icon_family'], size)


def set_icon(window):
    """Põe o ícone do app na janela. Sem o arquivo, fica o padrão."""
    try:
        window.iconbitmap(get_icon_path())
    except tk.TclError:
        pass


def with_key(text, key):
    """Texto de um botão com o atalho, se houver."""
    return f"{text} ({key})" if key else text


def label(parent, text="", size=13, bold=False, color='text', **kwargs):
    return ctk.CTkLabel(parent, text=text, font=font(size, bold), text_color=THEME[color], **kwargs)


def button(parent, text, command, **kwargs):
    """Botão comum. O verde e o vermelho ficam só para iniciar e parar."""
    style = dict(height=34, font=font(), fg_color=THEME['button'], hover_color=THEME['button_hover'],
                 text_color=THEME['text'])
    return ctk.CTkButton(parent, text=text, command=command, **{**style, **kwargs})


def link(parent, text, command, **kwargs):
    return button(parent, text, command, **{"fg_color": "transparent", "text_color": THEME['accent'],
                                            "width": 10, "height": 28, **kwargs})


def entry(parent, **kwargs):
    return ctk.CTkEntry(parent, **{"height": 34, "font": font(), "fg_color": THEME['field'],
                                   "border_color": THEME['line'], "border_width": 1, **kwargs})


def option_menu(parent, **kwargs):
    return ctk.CTkOptionMenu(parent, **{"height": 34, "font": font(), "fg_color": THEME['button'],
                                        "button_color": THEME['button'], "button_hover_color": THEME['button_hover'],
                                        "text_color": THEME['text'], **kwargs})


def combo_box(parent, **kwargs):
    return ctk.CTkComboBox(parent, **{"height": 34, "font": font(), "fg_color": THEME['field'],
                                      "border_color": THEME['line'], "button_color": THEME['line'],
                                      "border_width": 1, **kwargs})


def segmented(parent, values, command):
    return ctk.CTkSegmentedButton(
        parent, values=values, command=command, height=34, font=font(), text_color=THEME['text'],
        fg_color=THEME['button'], unselected_color=THEME['button'], unselected_hover_color=THEME['button_hover'],
        selected_color=THEME['selected'], selected_hover_color=THEME['selected'])


def badge(parent, kind):
    return ctk.CTkLabel(parent, text="", image=kind_badge(kind), width=20)


class ReadingCard:
    """Última leitura da tela, com o que atende ao alvo."""
    STATES = {"ok": (CHECK, "atende", 'ok'), "bad": (CROSS, "não atende", 'bad'), "": ("", "fora do alvo", 'muted'),
              None: ("", "não comparado", 'muted')}

    def __init__(self, parent, on_test, kinds=None, selected_names=None, on_toggle=None):
        """
        kinds: função que dá o tipo de cada nome, mostrado com selo e cor. Só serve para itens.
        on_toggle: põe a linha lida na lista de alvos ou a tira de lá, pelo botão + ou −.
        """
        self.kinds = kinds
        self.selected_names = selected_names
        self.on_toggle = on_toggle
        self.actions = []
        self.frame = ctk.CTkFrame(parent, fg_color=THEME['card'], corner_radius=9)
        self.frame.pack(fill="x", pady=(14, 4))
        head = ctk.CTkFrame(self.frame, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(10, 4))
        label(head, "Última leitura", bold=True).pack(side="left")
        self.test_button = link(head, "Testar leitura", on_test)
        self.test_button.pack(side="right")
        self.clear_button = link(head, "Limpar", self.clear)
        self.rows = ctk.CTkFrame(self.frame, fg_color="transparent")
        self.rows.pack(fill="x", padx=14, pady=(0, 12))
        self.clear()

    def clear(self):
        self.show([], "Nenhuma leitura ainda. Teste sem clicar antes de iniciar.")
        self.clear_button.pack_forget()

    def show(self, rows, note="", color='muted', implicits=()):
        """rows: (nome, valor, tier, estado), com estado "ok", "bad", "" (fora do alvo) ou None (não comparado).
        implicits: (nome, valor) dos que o item tem, só para mostrar na busca de modificadores."""
        for child in self.rows.winfo_children():
            child.destroy()
        self.actions.clear()
        self.clear_button.pack(side="right", padx=(0, 12))
        for name, value, tier, state in rows:
            self._row(self.kinds and self.kinds(name), name, value, tier, *self.STATES[state], bool(self.on_toggle))
        if note:
            label(self.rows, note, color=color, anchor="w", justify="left", wraplength=640).pack(fill="x")
        if implicits:
            title = ctk.CTkFrame(self.rows, fg_color="transparent")
            title.pack(fill="x", pady=(6, 0))
            label(title, "Implícitos", 12, bold=True, color='muted').pack(side="left")
            label(title, "fora desta busca", 12, color='muted', width=95, anchor="w").pack(side="right")
            for name, value in implicits:
                self._row(implicit_kind(name), name, value, "", "", "", 'muted')
        self.refresh_actions()

    def refresh_actions(self):
        if self.actions:
            selected = self.selected_names()
            for name, action in self.actions:
                symbol = "−" if name_key(name) in selected else "+"
                if action.cget("text") != symbol:
                    action.configure(text=symbol)

    def _row(self, kind, name, value, tier, mark, text, state_color, can_toggle=False):
        row = ctk.CTkFrame(self.rows, fg_color="transparent")
        row.pack(fill="x")
        if can_toggle:
            action = link(row, "+", lambda: self.on_toggle(name, value, tier), width=30)
            action.pack(side="right")
            self.actions.append((name, action))
        elif self.on_toggle:  # mantém as colunas alinhadas
            label(row, "", width=30).pack(side="right")
        if self.kinds:
            badge(row, kind).pack(side="left", padx=(0, 9))
        label(row, name, color=kind or 'text', anchor="w").pack(side="left")
        label(row, text, color=state_color, width=95, anchor="w").pack(side="right")
        ctk.CTkLabel(row, text=mark, width=22, font=icon_font(12), text_color=THEME[state_color]).pack(side="right")
        label(row, tier, color='muted', width=45, anchor="w").pack(side="right")
        label(row, value, width=80, anchor="w").pack(side="right")


class AttributeRow:
    """Linha de entrada para atributo com valor."""
    TIER_MODES = {"ou melhor": "min", "exato": "exact"}
    WIDTHS = {"value": 95, "tier": 80, "mode": 120, "required": 120, "delete": 34}

    @classmethod
    def heading(cls, parent, show_value=True, show_tier=True, show_required=False, kinds=None):
        """Títulos das colunas, na mesma ordem e largura dos campos."""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(0, 2))
        label(row, "Nome", 12, color='muted', anchor="w").pack(side="left", padx=(33 if kinds else 4, 4))
        label(row, "", width=cls.WIDTHS["delete"]).pack(side="right", padx=(6, 0))
        if show_required:
            label(row, "", width=cls.WIDTHS["required"]).pack(side="right", padx=(6, 0))
        if show_tier:
            label(row, "", width=cls.WIDTHS["mode"]).pack(side="right", padx=(6, 0))
            label(row, "Tier", 12, color='muted', width=cls.WIDTHS["tier"], anchor="w").pack(side="right", padx=(6, 0))
        if show_value:
            label(row, "Mínimo", 12, color='muted', width=cls.WIDTHS["value"], anchor="w").pack(side="right", padx=(6, 0))

    def __init__(self, parent, on_delete, name_val="", value_val="", show_value=True, show_required=False, tier_val=None,
                 names=(), tier_mode="min", kinds=None):
        """
        Cria uma linha de atributo.
        
        Args:
            parent: Widget pai.
            on_delete: Callback para exclusão.
            name_val: Valor inicial do nome.
            value_val: Valor inicial do valor.
            show_value: Se deve mostrar campo de valor.
            show_required: Se deve mostrar checkbox de obrigatório.
            names: Nomes oferecidos na lista.
            tier_mode: "min" (este tier ou melhor) ou "exact".
            kinds: Função que dá o tipo de um nome, mostrado com selo e cor.
        """
        self.names, self.kinds = names, kinds
        self.outer = ctk.CTkFrame(parent, fg_color="transparent")
        self.outer.pack(fill="x", pady=3)
        self.frame = ctk.CTkFrame(self.outer, fg_color="transparent")
        self.frame.pack(fill="x")
        self.suggestions = None

        # Da direita para a esquerda: o nome ocupa o espaço que sobra.
        self.delete_btn = button(self.frame, CROSS, lambda: on_delete(self), width=self.WIDTHS["delete"],
                                 font=icon_font(12), fg_color="transparent", text_color=THEME['muted'])
        self.delete_btn.pack(side="right", padx=(6, 0))

        self.required_var = None
        if show_required:
            self.required_var = tk.BooleanVar(value=False)
            ctk.CTkCheckBox(self.frame, text="Obrigatório", variable=self.required_var, font=font(),
                            text_color=THEME['text'], width=self.WIDTHS["required"], checkbox_width=20,
                            checkbox_height=20, border_width=2).pack(side="right", padx=(6, 0))

        self.tier_entry = None
        if tier_val is not None:
            self.tier_mode = option_menu(self.frame, width=self.WIDTHS["mode"], values=list(self.TIER_MODES))
            self.tier_mode.set("exato" if tier_mode == "exact" else "ou melhor")
            self.tier_mode.pack(side="right", padx=(6, 0))
            self.tier_entry = entry(self.frame, width=self.WIDTHS["tier"], placeholder_text="Qualquer")
            self.tier_entry.pack(side="right", padx=(6, 0))
            if tier_val != "":
                self.tier_entry.insert(0, str(tier_val))

        self.value_entry = None
        if show_value:
            self.value_entry = entry(self.frame, width=self.WIDTHS["value"], placeholder_text="Ex: 15%")
            self.value_entry.pack(side="right", padx=(6, 0))
            if value_val != "":
                self.value_entry.insert(0, value_val)

        self.badge = None
        if kinds:
            self.badge = badge(self.frame, None)
            self.badge.pack(side="left", padx=(4, 9))
        self.name_entry = combo_box(self.frame, values=sorted(names) or [""], command=self.choose)
        self.name_entry.pack(side="left", fill="x", expand=True)
        self.set_name(name_val)
        self.name_entry.bind("<KeyRelease>", lambda _: self.show_suggestions())

    def show_kind(self):
        """Selo e cor do tipo do modificador escrito."""
        if self.badge:
            kind = self.kinds(self.get_name())
            self.badge.configure(image=kind_badge(kind))
            self.name_entry.configure(text_color=THEME[kind or 'text'])

    def show_suggestions(self):
        """Mostra abaixo da linha os nomes que combinam com o texto digitado."""
        self.show_kind()
        if self.suggestions:
            self.suggestions.destroy()
            self.suggestions = None
        text = self.get_name()
        found = search(text, self.names) if text else []
        self.name_entry.configure(values=found or sorted(self.names) or [""])
        found = [] if found == [text] else found[:6]
        if found:
            self.suggestions = ctk.CTkFrame(self.outer, fg_color="transparent")
            self.suggestions.pack(fill="x", pady=(3, 0))
            for name in found:
                button(self.suggestions, name, lambda name=name: self.choose(name), width=10, height=26,
                       font=font(12), text_color=THEME[self.badge and self.kinds(name) or 'text']).pack(
                    side="left", padx=(0, 5))
        return found
    
    def choose(self, name):
        """Preenche o nome e fecha as sugestões."""
        self.set_name(name)
        if self.suggestions:
            self.suggestions.destroy()
            self.suggestions = None
    
    def set_name(self, name):
        """Define o nome do atributo."""
        self.name_entry.set(name)
        self.show_kind()
    
    def get_name(self):
        """Retorna o nome do atributo."""
        return self.name_entry.get().strip()
    
    def get_value(self):
        """Retorna o valor do atributo."""
        if self.value_entry:
            return self.value_entry.get().strip()
        return ""
    
    def is_required(self):
        """Retorna se o atributo é obrigatório."""
        if self.required_var:
            return self.required_var.get()
        return False
    
    def set_required(self, value):
        """Define se o atributo é obrigatório."""
        if self.required_var:
            self.required_var.set(value)
    
    def destroy(self):
        """Remove o widget."""
        self.outer.destroy()
    
    def to_dict(self):
        """Converte para dicionário."""
        data = {'name': self.get_name()}
        if self.tier_entry and self.tier_entry.get().strip():
            data["tier"] = self.tier_entry.get().strip()
            data["tier_mode"] = self.TIER_MODES[self.tier_mode.get()]
        if self.value_entry:
            data['value'] = self.get_value()
        if self.required_var:
            data['required'] = self.is_required()
        return data


class PresetSelector:
    """Lista de presets. Criar e excluir ficam dentro da própria lista."""
    NEW, DELETE = "+ Novo Preset", "Excluir este preset"

    def __init__(self, parent, on_select, on_save, on_delete):
        self.on_select, self.on_delete = on_select, on_delete
        self.selected = "Preset 1"
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.frame.pack(side="right")
        self.combo = combo_box(self.frame, width=170, command=self._choose)
        self.combo.pack(side="left", padx=(0, 6))
        self.update_values([self.selected])
        self.combo.set(self.selected)
        button(self.frame, "Salvar", on_save, width=70).pack(side="left")

    def _choose(self, value):
        if value in (self.NEW, self.DELETE):
            self.combo.set(self.selected)  # as ações não são nomes de preset
        if value == self.DELETE:
            self.on_delete()
        else:
            self.on_select(value)

    def get_selected(self):
        """Retorna o preset selecionado."""
        return self.combo.get()

    def set_selected(self, name):
        """Define o preset selecionado."""
        self.selected = name
        self.combo.set(name)

    def update_values(self, names):
        """Atualiza a lista de presets."""
        self.combo.configure(values=[*names, self.NEW, self.DELETE])


class LogWindow:
    """Janela de log detalhado."""
    
    def __init__(self, parent):
        """
        Cria uma janela de log.
        
        Args:
            parent: Widget pai.
        """
        self.parent = parent
        self.window = None
        self.text_widget = None
    
    def open(self):
        """Abre a janela de log."""
        if self.window and tk.Toplevel.winfo_exists(self.window):
            self.window.lift()
            self.window.focus_force()
            return
        
        self.window = ctk.CTkToplevel(self.parent)
        set_icon(self.window)
        self.window.title("📊 Log Detalhado")
        self.window.geometry("750x500")
        self.window.attributes('-topmost', True)
        
        # Frame principal
        frame = ctk.CTkFrame(self.window, fg_color="#1a1a1a")
        frame.pack(fill="both", expand=True, padx=0, pady=0)
        
        # Header
        header = ctk.CTkFrame(frame, fg_color="#2d2d2d", height=50)
        header.pack(fill="x", padx=10, pady=10)
        header.pack_propagate(False)
        
        ctk.CTkLabel(
            header, text="📊 Valores Capturados em Tempo Real",
            font=('Segoe UI', 16, 'bold'),
            text_color="white"
        ).pack(side="left", padx=15, pady=10)
        
        # Botão toggle topmost
        ctk.CTkButton(
            header, text="📌", width=40, height=30,
            font=("Segoe UI", 14),
            fg_color="#4b5563", hover_color="#374151",
            text_color="white",
            command=self._toggle_topmost
        ).pack(side="right", padx=5, pady=10)
        
        # Botão limpar
        ctk.CTkButton(
            header, text="🗑 Limpar", width=80, height=30,
            font=("Segoe UI", 11),
            fg_color="#7f1d1d", hover_color="#991b1b",
            text_color="white",
            command=self.clear
        ).pack(side="right", padx=5, pady=10)
        
        # Área de texto
        text_frame = ctk.CTkFrame(frame, fg_color="#1a1a1a")
        text_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        self.text_widget = tk.Text(
            text_frame, wrap=tk.WORD,
            font=('Consolas', 12),
            bg="#1e1e1e", fg="#e0e0e0",
            insertbackground="white",
            selectbackground="#3d5a80",
            relief="flat", padx=10, pady=10
        )
        
        scrollbar = ctk.CTkScrollbar(text_frame, command=self.text_widget.yview)
        self.text_widget.configure(yscrollcommand=scrollbar.set)
        
        self.text_widget.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Configurar tags de cores
        self.text_widget.tag_config('success', foreground='#4ade80', font=('Consolas', 12, 'bold'))
        self.text_widget.tag_config('warning', foreground='#fbbf24', font=('Consolas', 12, 'bold'))
        self.text_widget.tag_config('error', foreground='#f87171', font=('Consolas', 12, 'bold'))
        self.text_widget.tag_config('info', foreground='#60a5fa', font=('Consolas', 12))
        self.text_widget.tag_config('header', foreground='#c084fc', font=('Consolas', 13, 'bold'))
        
        self.log("Log detalhado iniciado.", 'info')
        self.log("Os valores capturados aparecerão aqui em tempo real.", 'info')
    
    def _toggle_topmost(self):
        """Alterna se a janela fica sempre no topo."""
        if self.window:
            current = self.window.attributes('-topmost')
            self.window.attributes('-topmost', not current)
    
    def log(self, message, tag='info'):
        """
        Adiciona mensagem ao log.
        
        Args:
            message: Mensagem para adicionar.
            tag: Tag de formatação.
        """
        try:
            if self.window and tk.Toplevel.winfo_exists(self.window) and self.text_widget:
                import time
                timestamp = time.strftime("%H:%M:%S")
                self.text_widget.insert(tk.END, f"[{timestamp}] {message}\n", tag)
                self.text_widget.see(tk.END)
                self.window.update_idletasks()
        except:
            pass
    
    def clear(self):
        """Limpa o log."""
        if self.text_widget:
            self.text_widget.delete(1.0, tk.END)
    
    def is_open(self):
        """Verifica se a janela está aberta."""
        return self.window and tk.Toplevel.winfo_exists(self.window)
