"""
Diálogos e janelas modais.
"""
import re
import tkinter as tk
import webbrowser
import customtkinter as ctk
from tkinter import filedialog, messagebox

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src import folder
from src.config import APP_VERSION, DEFAULT_HOTKEYS, GITHUB_REPO, THEME, UI_CONFIG
from src.ui.components import CROSS, button, entry, font, icon_font, label, link, set_icon


class FolderDialog:
    """Escolha da pasta do app. Em result: "moved", "stay" ou None, se fechado sem escolher."""
    
    def __init__(self, window, first_time, before_move=lambda: None):
        self.window, self.before_move, self.result = window, before_move, None
        self.path = folder.suggestion()
        if folder.same(self.path, folder.app_dir()):
            self.path = folder.app_dir()
        set_icon(window)
        window.title("Pasta do app")
        window.configure(fg_color=THEME['window'])
        window.resizable(False, False)
        
        label(window, "Onde o app deve ficar?", 18, bold=True, anchor="w").pack(fill="x", padx=26, pady=(20, 2))
        label(window, "O programa, os presets e as configurações ficam juntos nesta pasta.\n"
                      "O que você já tem é levado para lá, e o atalho passa a abrir o app novo.",
              12, color='muted', anchor="w", justify="left").pack(fill="x", padx=26, pady=(0, 12))
        row = ctk.CTkFrame(window, fg_color=THEME['card'], corner_radius=9)
        row.pack(fill="x", padx=26)
        self.path_label = label(row, self.path, anchor="w", justify="left", wraplength=300)
        self.path_label.pack(side="left", padx=14, pady=12)
        button(row, "Escolher outra", self._choose, width=120).pack(side="right", padx=10, pady=10)
        self.message = label(window, "", 12, color='warning', anchor="w", justify="left", wraplength=440)
        self.message.pack(fill="x", padx=26, pady=(8, 0))
        
        buttons = ctk.CTkFrame(window, fg_color="transparent")
        buttons.pack(fill="x", padx=26, pady=(10, 20))
        button(buttons, "Usar esta pasta", self._move, height=40, font=font(14, True), text_color="white",
               fg_color=THEME['start'], hover_color=THEME['start_hover']).pack(side="right")
        button(buttons, "Deixar onde está" if first_time else "Cancelar", self._stay,
               height=40).pack(side="right", padx=10)
        
        window.geometry("500x270")
        window.update_idletasks()
        x = (window.winfo_screenwidth() - window.winfo_width()) // 2
        y = (window.winfo_screenheight() - window.winfo_height()) // 2
        window.geometry(f"+{x}+{y}")
    
    def _choose(self):
        chosen = filedialog.askdirectory(parent=self.window, title="Escolha onde criar a pasta do app")
        if chosen:
            self.path = folder.target(chosen)
            self.path_label.configure(text=self.path)
            self.message.configure(text="")
    
    def _move(self):
        self.message.configure(text="Copiando...")
        self.window.update_idletasks()
        try:
            self.before_move()
            folder.move(self.path)
        except folder.FolderError as e:
            self.message.configure(text=str(e))
            return
        self._close("moved")
    
    def _stay(self):
        self._close("stay")
    
    def _close(self, result):
        self.result = result
        self.window.destroy()


class UninstallDialog:
    """Confirmação para desinstalar. Em result: None se cancelado, ou se é para apagar também os presets."""

    def __init__(self, parent, path):
        self.result = None
        self.window = window = ctk.CTkToplevel(parent)
        set_icon(window)
        window.title("Desinstalar")
        window.configure(fg_color=THEME['window'])
        window.resizable(False, False)
        window.transient(parent)

        label(window, "Desinstalar o Reroll do Cadeiras?", 18, bold=True, anchor="w").pack(
            fill="x", padx=26, pady=(20, 2))
        label(window, f"O app fecha, e o programa e os atalhos são apagados.\nPasta: {path}", 12, color='muted',
              anchor="w", justify="left", wraplength=440).pack(fill="x", padx=26, pady=(0, 14))
        card = ctk.CTkFrame(window, fg_color=THEME['card'], corner_radius=9)
        card.pack(fill="x", padx=26)
        self.delete_data = ctk.CTkCheckBox(card, text="Apagar também meus presets e configurações", font=font(),
                                           text_color=THEME['text'])
        self.delete_data.pack(anchor="w", padx=14, pady=(12, 2))
        label(card, "Desmarcado, eles ficam na pasta para quando você instalar de novo.\n"
                    "Marcado, vão para a Lixeira.", 12, color='muted', anchor="w", justify="left").pack(
            fill="x", padx=14, pady=(0, 12))

        buttons = ctk.CTkFrame(window, fg_color="transparent")
        buttons.pack(fill="x", padx=26, pady=20)
        button(buttons, "Desinstalar", self._confirm, height=40, font=font(14, True), text_color="white",
               fg_color=THEME['stop'], hover_color=THEME['stop_hover']).pack(side="right")
        button(buttons, "Cancelar", window.destroy, height=40).pack(side="right", padx=10)

        window.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - window.winfo_reqheight()) // 2
        window.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        window.grab_set()

    def _confirm(self):
        self.result = bool(self.delete_data.get())
        self.window.destroy()


class HotkeySettingsDialog:
    """Diálogo para configuração de atalhos."""
    
    def __init__(self, parent, current_hotkeys, on_save):
        """
        Cria o diálogo de configuração de atalhos.
        
        Args:
            parent: Widget pai.
            current_hotkeys: Dicionário com atalhos atuais.
            on_save: Callback para salvar (recebe dict com novos atalhos).
        """
        self.parent = parent
        self.on_save = on_save
        self.hotkey_vars = {}
        
        self.window = ctk.CTkToplevel(parent)
        set_icon(self.window)
        self.window.title("Atalhos")
        self.window.geometry("470x385")
        self.window.configure(fg_color=THEME['window'])
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.grab_set()
        
        # Centraliza
        self.window.update_idletasks()
        x = (self.window.winfo_screenwidth() // 2) - 235
        y = (self.window.winfo_screenheight() // 2) - 192
        self.window.geometry(f"+{x}+{y}")
        
        # Inicializa variáveis
        self.original = dict(current_hotkeys)
        for key, value in current_hotkeys.items():
            self.hotkey_vars[key] = tk.StringVar(value=value)
        
        self._build_ui()
        
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)
    
    def _build_ui(self):
        """Constrói a interface do diálogo."""
        label(self.window, "Atalhos", 18, bold=True, anchor="w").pack(fill="x", padx=26, pady=(20, 2))
        label(self.window, "Clique no campo e aperte a tecla. Use o X para deixar em branco,\nsem nenhuma tecla.",
              12, color='muted', anchor="w", justify="left").pack(fill="x", padx=26, pady=(0, 10))
        
        self.entries = {}
        for key_name, text in (('region', "Marcar área manual"), ('test', "Testar leitura"),
                               ('start', "Iniciar"), ('stop', "Parar")):
            row = ctk.CTkFrame(self.window, fg_color="transparent")
            row.pack(fill="x", padx=26, pady=5)
            label(row, text, 14, anchor="w").pack(side="left")
            button(row, CROSS, lambda name=key_name: self.hotkey_vars[name].set(""), width=34,
                   font=icon_font(12), fg_color="transparent", text_color=THEME['muted']).pack(side="right", padx=(6, 0))
            field = entry(row, textvariable=self.hotkey_vars[key_name], width=130, font=font(14, True), justify="center")
            field.pack(side="right")
            field.bind('<KeyPress>', lambda e, kn=key_name, ent=field: self._capture_key(e, kn, ent))
            self.entries[key_name] = field
        
        quick = ctk.CTkFrame(self.window, fg_color="transparent")
        quick.pack(fill="x", padx=20, pady=(8, 0))
        link(quick, "Deixar todos em branco", self._clear_all).pack(side="left")
        link(quick, "Voltar ao padrão", self._reset_defaults).pack(side="right")
        
        buttons = ctk.CTkFrame(self.window, fg_color="transparent")
        buttons.pack(fill="x", padx=26, pady=(16, 20))
        button(buttons, "Salvar", self._save, height=40, font=font(14, True), text_color="white",
               fg_color=THEME['start'], hover_color=THEME['start_hover']).pack(side="right")
        button(buttons, "Cancelar", self._on_close, height=40, width=110).pack(side="right", padx=10)
    
    def _capture_key(self, event, key_name, entry):
        """Captura a tecla pressionada."""
        key = event.keysym
        if key in ['Escape', 'Return', 'Tab']:
            return "break"
        if key == 'BackSpace':
            self.hotkey_vars[key_name].set("")
            return "break"
        
        # Formata a tecla
        formatted_key = key.upper() if len(key) == 1 else key.capitalize()
        if key.lower().startswith('f') and key[1:].isdigit():
            formatted_key = key.upper()
        
        self.hotkey_vars[key_name].set(formatted_key)
        entry.configure(border_color=THEME['ok'])
        self.window.after(500, lambda: entry.configure(border_color=THEME['line']))
        return "break"
    
    def _save(self):
        """Salva os atalhos."""
        # Verifica duplicatas. Mais de um pode ficar em branco.
        values = [v.get().upper() for v in self.hotkey_vars.values() if v.get()]
        if len(values) != len(set(values)):
            messagebox.showwarning("Aviso", "Não pode haver atalhos duplicados!")
            return
        
        # Prepara resultado
        result = {key: var.get().upper() for key, var in self.hotkey_vars.items()}
        
        self.window.destroy()
        self.on_save(result)
        messagebox.showinfo("✓ Sucesso", "Atalhos atualizados com sucesso!")
    
    def _reset_defaults(self):
        """Restaura atalhos padrão."""
        for name, key in DEFAULT_HOTKEYS.items():
            self.hotkey_vars[name].set(key)
    
    def _clear_all(self):
        """Deixa o app sem atalhos."""
        for variable in self.hotkey_vars.values():
            variable.set("")
    
    def _on_close(self):
        """Fecha sem mudar nada. Os atalhos anteriores voltam a funcionar."""
        self.window.destroy()
        self.on_save(self.original)


class NewPresetDialog:
    """Diálogo para criar novo preset."""
    
    def __init__(self, parent, existing_names, on_create):
        """
        Cria o diálogo de novo preset.
        
        Args:
            parent: Widget pai.
            existing_names: Lista de nomes existentes.
            on_create: Callback para criar (recebe nome).
        """
        self.parent = parent
        self.existing_names = existing_names
        self.on_create = on_create
        
        self.dialog = ctk.CTkToplevel(parent)
        set_icon(self.dialog)
        self.dialog.title("Novo Preset")
        self.dialog.geometry("420x250")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        # Centraliza
        self.dialog.update_idletasks()
        x = (self.dialog.winfo_screenwidth() // 2) - 210
        y = (self.dialog.winfo_screenheight() // 2) - 125
        self.dialog.geometry(f"+{x}+{y}")
        
        self._build_ui()
    
    def _build_ui(self):
        """Constrói a interface do diálogo."""
        main_frame = ctk.CTkFrame(self.dialog, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=25, pady=25)
        
        # Título
        ctk.CTkLabel(
            main_frame, text="Criar Novo Preset",
            font=(UI_CONFIG['font_family'], 18, "bold")
        ).pack(pady=(0, 5))
        
        ctk.CTkLabel(
            main_frame, text="Digite um nome para o novo preset:",
            font=(UI_CONFIG['font_family'], 11), text_color="gray60"
        ).pack(pady=(0, 15))
        
        self.name_entry = ctk.CTkEntry(
            main_frame, width=320, height=42,
            placeholder_text="Ex: Build DPS, Tank Setup...",
            font=(UI_CONFIG['font_family'], 12)
        )
        self.name_entry.pack(pady=(0, 20))
        self.name_entry.focus()
        self.name_entry.bind('<Return>', lambda e: self._create())
        
        # Botões
        btn_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        btn_frame.pack(fill="x")
        
        btn_inner = ctk.CTkFrame(btn_frame, fg_color="transparent")
        btn_inner.pack()
        
        ctk.CTkButton(
            btn_inner, text="Criar", command=self._create,
            width=130, height=42, font=(UI_CONFIG['font_family'], 13, "bold"),
            fg_color="#047857", hover_color="#065f46",
            text_color="white"
        ).pack(side="left", padx=8)
        
        ctk.CTkButton(
            btn_inner, text="Cancelar", command=self.dialog.destroy,
            width=130, height=42, font=(UI_CONFIG['font_family'], 13),
            fg_color="#4b5563", hover_color="#374151",
            text_color="white"
        ).pack(side="left", padx=8)
    
    def _create(self):
        """Cria o preset."""
        name = self.name_entry.get().strip()
        
        if not name or name == "+ Novo Preset":
            messagebox.showwarning("Aviso", "Digite um nome válido para o preset")
            return
        
        if name in self.existing_names:
            messagebox.showwarning("Aviso", f"Já existe um preset com o nome '{name}'")
            return
        
        self.dialog.destroy()
        self.on_create(name)
        messagebox.showinfo("Sucesso", f"Preset '{name}' criado!")


def notes_lines(text):
    """Notas do release em linhas simples: ("title" | "item" | "text", texto)."""
    lines = []
    for line in (text or "").splitlines():
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line.strip())
        line = line.replace("**", "").replace("`", "")
        if not line:
            continue
        if line.startswith("#"):
            lines.append(("title", line.lstrip("# ")))
        elif line.startswith(("- ", "* ")):
            lines.append(("item", line[2:].strip()))
        else:
            lines.append(("text", line))
    return lines


def _dialog(parent, title, width, height):
    """Janela no visual do app, no centro da tela e na frente da principal."""
    window = ctk.CTkToplevel(parent)
    set_icon(window)
    window.title(title)
    window.configure(fg_color=THEME['window'])
    window.resizable(False, False)
    window.transient(parent)
    window.geometry(f"{width}x{height}")
    window.update_idletasks()
    x = (window.winfo_screenwidth() - window.winfo_width()) // 2
    y = (window.winfo_screenheight() - window.winfo_height()) // 2
    window.geometry(f"+{x}+{y}")
    window.grab_set()
    return window


class UpdateDialog:
    """Aviso de versão nova, com as novidades completas."""
    
    def __init__(self, parent, update_info, on_update):
        """
        Args:
            parent: Widget pai.
            update_info: Informações da atualização.
            on_update: Callback para iniciar atualização (recebe a URL do .exe).
        """
        self.on_update = on_update
        self.url = update_info.get('download_url') or ""
        self.page = update_info.get('html_url') or f"https://github.com/{GITHUB_REPO}/releases"
        self.has_exe = self.url.endswith('.exe')
        self.window = window = _dialog(parent, "Atualização", 520, 460)
        
        label(window, f"Versão {update_info['version']} disponível", 18, bold=True, anchor="w").pack(
            fill="x", padx=26, pady=(20, 2))
        label(window, f"Você está na {APP_VERSION}. Seus presets e configurações são mantidos.",
              12, color='muted', anchor="w").pack(fill="x", padx=26, pady=(0, 12))
        
        # Os botões vêm antes das novidades, para nunca saírem da janela.
        buttons = ctk.CTkFrame(window, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=26, pady=(14, 20))
        button(buttons, "Atualizar agora" if self.has_exe else "Abrir página", self._accept, height=40,
               font=font(14, True), text_color="white", fg_color=THEME['start'],
               hover_color=THEME['start_hover']).pack(side="right")
        button(buttons, "Agora não", window.destroy, height=40, width=110).pack(side="right", padx=10)
        if not self.has_exe:
            label(window, "Esta versão precisa ser baixada pela página.", 12, color='warning', anchor="w").pack(
                side="bottom", fill="x", padx=26, pady=(10, 0))
        
        self.notes = ctk.CTkScrollableFrame(window, fg_color=THEME['card'], corner_radius=9)
        self.notes.pack(fill="both", expand=True, padx=26)
        for kind, text in notes_lines(update_info.get('release_notes')) or [("text", "Sem notas desta versão.")]:
            if kind == "title":
                label(self.notes, text, 14, bold=True, anchor="w").pack(fill="x", padx=8, pady=(8, 2))
                continue
            row = ctk.CTkFrame(self.notes, fg_color="transparent")
            row.pack(fill="x", padx=8, pady=3)
            if kind == "item":
                label(row, "•", color='accent', width=16, height=18, anchor="w").pack(side="left", anchor="n")
            label(row, text, color='text' if kind == "item" else 'muted', height=18, anchor="w", justify="left",
                  wraplength=400).pack(side="left", fill="x")
    
    def _accept(self):
        self.window.destroy()
        if self.has_exe:
            self.on_update(self.url)
        else:
            webbrowser.open(self.page)


class UpdateProgressDialog:
    """Andamento da atualização. Não fecha no meio: o app reinicia sozinho no fim."""
    
    def __init__(self, parent):
        self.window = _dialog(parent, "Atualização", 460, 125)
        self.window.protocol("WM_DELETE_WINDOW", lambda: None)
        label(self.window, "Atualizando o app", 18, bold=True, anchor="w").pack(fill="x", padx=26, pady=(20, 10))
        self.progress_bar = ctk.CTkProgressBar(self.window, height=12, fg_color=THEME['button'],
                                               progress_color=THEME['start'])
        self.progress_bar.pack(fill="x", padx=26)
        self.progress_bar.set(0)
        self.status_label = label(self.window, "Conectando...", 12, color='muted', anchor="w")
        self.status_label.pack(fill="x", padx=26, pady=(8, 0))
    
    def update_progress(self, percent):
        """Mostra a porcentagem baixada (0-100)."""
        try:
            self.progress_bar.set(percent / 100)
            self.status_label.configure(
                text=f"Baixando: {percent}%" if percent < 100 else "Preparando a instalação...")
        except (tk.TclError, RuntimeError):
            pass
    
    def finish(self):
        self.progress_bar.set(1)
        self.status_label.configure(text="Pronto. O app vai fechar e abrir na versão nova.")
    
    def destroy(self):
        """Fecha o diálogo."""
        try:
            self.window.destroy()
        except tk.TclError:
            pass
