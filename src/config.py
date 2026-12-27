"""
Módulo de configurações e constantes do aplicativo.
Centraliza todas as configurações globais para fácil manutenção.
"""
import os
import sys
import json

# ============================================
# VERSÃO E ATUALIZAÇÃO
# ============================================
APP_VERSION = "1.8.0"
GITHUB_REPO = "victorgomesdesa/reroll-do-cadeiras"

# ============================================
# ARQUIVOS DE CONFIGURAÇÃO
# ============================================
CONFIG_NAME = 'game_automation_config.json'
PRESETS_NAME = 'game_automation_presets.json'


def data_path(name):
    """No .exe, os arquivos ficam ao lado dele, seja qual for o atalho usado para abrir."""
    if getattr(sys, 'frozen', False):
        return os.path.join(os.path.dirname(os.path.abspath(sys.executable)), name)
    return name


CONFIG_FILE = data_path(CONFIG_NAME)
PRESETS_FILE = data_path(PRESETS_NAME)

# ============================================
# FONTE DE LEITURA
# ============================================
AUTO = "Automático"
MANUAL = "Área manual"


def capture_source(config):
    """Configurações sem capture_mode vêm de versões que exigiam F1 e passam ao automático."""
    if config.get("source") == "JSON" and config.get("json_path"):
        return "JSON"
    return MANUAL if config.get("capture_mode") == "manual" else AUTO


# ============================================
# CAMINHOS DO SISTEMA
# ============================================
def get_application_path():
    """Retorna o caminho base da aplicação."""
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_tesseract_path():
    """Retorna o caminho do executável do Tesseract."""
    app_path = get_application_path()
    portable_path = os.path.join(app_path, 'tesseract_portable', 'tesseract.exe')
    
    if os.path.exists(portable_path):
        return portable_path
    
    # Fallback para instalação padrão
    default_path = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
    if os.path.exists(default_path):
        return default_path
    
    return portable_path  # Retorna o caminho esperado mesmo se não existir

def get_icon_path():
    """Retorna o caminho do ícone da aplicação."""
    app_path = get_application_path()
    if getattr(sys, 'frozen', False):
        return os.path.join(sys._MEIPASS, 'icone.ico')
    return os.path.join(app_path, 'icone.ico')

# ============================================
# CORES DO TEMA
# ============================================
COLORS = {
    'primary': ('#3B8ED0', '#1F6AA5'),
    'success': '#10b981',
    'warning': '#f59e0b',
    'danger': '#ef4444',
    'dark': '#64748b',
    'accent': '#3B8ED0',
}

# Cada cor é um par (tema claro, tema escuro).
THEME = {
    'window': ("#f3f5f8", "#16191f"),
    'side': ("#e7eaf0", "#111419"),
    'card': ("#ffffff", "#1f242c"),
    'field': ("#ffffff", "#0f1216"),
    'line': ("#cfd5df", "#333a45"),
    'text': ("#1b1f26", "#e8eaed"),
    'muted': ("#5b6472", "#9aa3af"),
    'accent': ("#1d5fb8", "#6cb0ff"),
    'selected': ("#cfe0f7", "#1e3a5f"),
    'button': ("#dde2ea", "#2b323d"),
    'button_hover': ("#cbd2dd", "#3a4350"),
    'ok': ("#15803d", "#4ade80"),
    'bad': ("#b42318", "#ff8a80"),
    'attack': ("#a10a18", "#ff4a55"),
    'defense': ("#176b2c", "#66cc4f"),
    'support': ("#6438b0", "#c3a2ff"),
    'attributes': ("#0b5cad", "#38c0ff"),
    'unique': ("#a34700", "#ff9a2e"),
    'warning': ("#8a5a00", "#fbbf24"),
    'start': "#15803d",
    'start_hover': "#166534",
    'stop': "#b91c1c",
    'stop_hover': "#991b1b",
}

# ============================================
# ATALHOS PADRÃO
# ============================================
DEFAULT_HOTKEYS = {
    'region': 'F1',
    'test': 'F3',
    'start': 'F5',
    'stop': 'F6'
}

# ============================================
# CONFIGURAÇÕES PADRÃO
# ============================================
DEFAULT_SETTINGS = {
    'delay': '0.4',
    'click_delay': '20',
    'max_attempts': '1000',
}

# Espera depois de cada roll (s), duração do clique (ms) e explicação.
SPEEDS = {
    'Segura': ('0.4', '20', "Espera mais antes de ler. Use se o jogo ou a internet estiver lento."),
    'Rápida': ('0.2', '20', "Indicada para o uso normal."),
    'Máxima': ('0.05', '20', "Lê assim que o item muda. Exige jogo e internet sem travar."),
}
CUSTOM_SPEED = "Personalizada"


def speed_name(delay, click_delay):
    """Velocidade que corresponde aos tempos salvos."""
    def numbers(*texts):
        return [float(str(text).replace(",", ".")) for text in texts]

    try:
        return next((name for name, (wait, click, _) in SPEEDS.items()
                     if numbers(wait, click) == numbers(delay, click_delay)), CUSTOM_SPEED)
    except ValueError:
        return CUSTOM_SPEED


# ============================================
# ATRIBUTOS ESPECIAIS (sem valor numérico)
# ============================================
DUNGEON_NAME_ONLY = frozenset({
    'golden realm', 'abyss realm', 'iced realm', 'tar realm', 'thunder realm',
    'boss clone',
})

SPECIAL_ATTRIBUTES = dict.fromkeys(DUNGEON_NAME_ONLY, 1)

# ============================================
# CORREÇÕES DE OCR
# ============================================
OCR_CORRECTIONS = {
    'abyss reaim': 'abyss realm',
    'golden reaim': 'golden realm',
    'goiden realm': 'golden realm',
    'thunder reaim': 'thunder realm',
    'tar reaim': 'tar realm',
    'iced reaim': 'iced realm',
}

# Fragmentos do OCR antigo são ambíguos e não confirmam um slot de dungeon.
LEGACY_ITEM_CORRECTIONS = {
    'boss done': 'boss clone',
    'boss dlone': 'boss clone',
    'boss cione': 'boss clone',
    'boss clone ea': 'boss clone',
    'realm le': 'tar realm',
    'ig rer': 'tar realm',
    'i rr rer': 'tar realm',
    'i rer': 'tar realm'
}

# ============================================
# CONFIGURAÇÃO DE UI
# ============================================
UI_CONFIG = {
    'window_title': "Reroll do Cadeiras",
    'window_size': (1000, 680),
    'window_min_size': (900, 560),
    'font_family': "Segoe UI",
    'icon_family': "Segoe MDL2 Assets",  # presente no Windows 10 e no 11
    'appearance_mode': "dark",
    'color_theme': "blue",
}

# ============================================
# SPLASH SCREEN
# ============================================
SPLASH_CONFIG = {
    'width': 500,
    'height': 400,
    'bg_color': "#0f0f1a",
    'accent_color': "#6366f1",
    'animation_fps': 30,
    'duration_seconds': 2,
}
