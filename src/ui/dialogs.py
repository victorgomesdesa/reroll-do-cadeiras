"""
Diálogos e janelas modais.
"""
import tkinter as tk
import customtkinter as ctk
from tkinter import filedialog, messagebox

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src import folder
from src.config import APP_VERSION, DEFAULT_HOTKEYS, THEME, UI_CONFIG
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


class UpdateDialog:
    """Diálogo de atualização disponível."""
    
    def __init__(self, parent, update_info, on_update):
        """
        Cria o diálogo de atualização.
        
        Args:
            parent: Widget pai.
            update_info: Informações da atualização.
            on_update: Callback para iniciar atualização.
        """
        self.parent = parent
        self.update_info = update_info
        self.on_update = on_update
        
        # Limita o tamanho das notas
        notes = update_info.get('release_notes', 'Sem notas de atualização')
        if len(notes) > 500:
            notes = notes[:500] + "..."
        
        download_url = update_info.get('download_url', '')
        has_exe = download_url and download_url.endswith('.exe')
        
        if has_exe:
            msg = f"""🎉 Nova versão disponível!

📌 Versão atual: {APP_VERSION}
🆕 Nova versão: {update_info['version']}

📝 Notas da atualização:
{notes}

Deseja atualizar agora?"""
            
            if messagebox.askyesno("🔄 Atualização Disponível", msg):
                on_update(download_url)
        else:
            # Não tem .exe, mostra link para download manual
            import webbrowser
            html_url = update_info.get('html_url', f"https://github.com/wiguiri/reroll-do-cadeiras/releases")
            
            msg = f"""🎉 Nova versão disponível!

📌 Versão atual: {APP_VERSION}
🆕 Nova versão: {update_info['version']}

📝 Notas da atualização:
{notes}

⚠️ Atualização automática não disponível.
Deseja abrir a página de download no navegador?"""
            
            if messagebox.askyesno("🔄 Atualização Disponível", msg):
                webbrowser.open(html_url)


class UpdateProgressDialog:
    """Diálogo de progresso de atualização."""
    
    def __init__(self, parent):
        """
        Cria o diálogo de progresso.
        
        Args:
            parent: Widget pai.
        """
        self.window = ctk.CTkToplevel(parent)
        set_icon(self.window)
        self.window.title("🔄 Atualizando...")
        self.window.geometry("450x180")
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.grab_set()
        
        # Centraliza
        self.window.update_idletasks()
        x = (self.window.winfo_screenwidth() // 2) - 225
        y = (self.window.winfo_screenheight() // 2) - 90
        self.window.geometry(f"+{x}+{y}")
        
        # Conteúdo
        ctk.CTkLabel(
            self.window, text="📥 Baixando atualização...",
            font=(UI_CONFIG['font_family'], 16, "bold")
        ).pack(pady=(25, 15))
        
        self.progress_bar = ctk.CTkProgressBar(self.window, width=380, height=20)
        self.progress_bar.pack(pady=10)
        self.progress_bar.set(0)
        
        self.progress_label = ctk.CTkLabel(
            self.window, text="0%",
            font=(UI_CONFIG['font_family'], 12)
        )
        self.progress_label.pack(pady=5)
        
        self.status_label = ctk.CTkLabel(
            self.window, text="Conectando ao servidor...",
            font=(UI_CONFIG['font_family'], 10), text_color="gray60"
        )
        self.status_label.pack(pady=5)
    
    def update_progress(self, percent):
        """
        Atualiza o progresso.
        
        Args:
            percent: Porcentagem (0-100).
        """
        try:
            self.progress_bar.set(percent / 100)
            self.progress_label.configure(text=f"{percent}%")
            if percent < 100:
                self.status_label.configure(text="Baixando arquivo...")
            else:
                self.status_label.configure(text="Instalando atualização...")
            self.window.update()
        except:
            pass
    
    def destroy(self):
        """Fecha o diálogo."""
        try:
            self.window.destroy()
        except:
            pass
