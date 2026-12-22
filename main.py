"""
Reroll do Cadeiras - Ponto de entrada principal.
por Victor Gomes de Sá

Este arquivo inicia a aplicação com splash screen e carrega a interface principal.
"""
import ctypes
import sys
import os

# Adiciona o diretório src ao path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Captura e clique precisam da mesma escala em todos os monitores. Vem antes da interface.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except (AttributeError, OSError):
    pass

import customtkinter as ctk

from src import folder
from src.presets import ConfigManager
from src.splash import SplashScreen
from src.app import GameAutomation
from src.ui.dialogs import FolderDialog


def choose_folder():
    """Na primeira vez, pergunta onde o app deve ficar. Devolve a resposta, se perguntou."""
    if not folder.needs_choice(ConfigManager().load_config()):
        return None
    window = ctk.CTk()
    dialog = FolderDialog(window, first_time=True)
    window.mainloop()
    return dialog.result


def main():
    """Função principal que inicia a aplicação."""
    print("🚀 Iniciando Reroll do Cadeiras...")
    
    try:
        folder.recover_from_cwd()
        folder.finish(sys.argv)
        choice = choose_folder()
        if choice == "moved":
            return  # o app já foi aberto na pasta nova
        
        # Mostra splash screen
        splash = SplashScreen()
        splash.run_animation()
        splash.destroy()
        
        # Cria janela principal
        print("✓ Carregando interface...")
        root = ctk.CTk()
        app = GameAutomation(root)
        if choice == "stay":
            app.folder_chosen = True
            app.save_config()
        
        print("✓ Pronto!")
        root.mainloop()
        
    except Exception as e:
        print(f"❌ ERRO: {e}")
        import traceback
        traceback.print_exc()
        # Mostra erro em messagebox para usuários do .exe
        try:
            from tkinter import messagebox
            messagebox.showerror("Erro", f"Erro ao iniciar:\n{e}\n\nVerifique o console para mais detalhes.")
        except:
            pass
        input("Pressione Enter para fechar...")


if __name__ == "__main__":
    main()
