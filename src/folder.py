"""
Pasta própria do app: o programa, os presets e as configurações ficam juntos.

A mudança copia tudo, confere e abre o app na pasta nova. Só depois de aberto lá,
o app novo corrige os atalhos e apaga os originais.
"""
import ctypes
import filecmp
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes

from src.config import CONFIG_NAME, PRESETS_NAME

FOLDER = "Reroll do Cadeiras"
EXE = "RerollDoCadeiras.exe"
MOVED = "--vim-de"
DATA = (CONFIG_NAME, PRESETS_NAME)
# Os caminhos vão por variáveis de ambiente, para valer com qualquer nome de pasta. O rmdir só tira pasta vazia.
UNINSTALL_SCRIPT = r"""@echo off
for /l %%i in (1,1,60) do (
    if exist "%REROLL_EXE%" del /f /q "%REROLL_EXE%" >nul 2>nul
    if not exist "%REROLL_EXE%" goto done
    ping -n 2 127.0.0.1 >nul
)
:done
if defined REROLL_FOLDER rmdir "%REROLL_FOLDER%" >nul 2>nul
del /f /q "%~f0" >nul 2>nul
"""


class FolderError(Exception):
    """Motivo, em texto para a pessoa, de a mudança não ter acontecido."""


def is_app():
    return getattr(sys, "frozen", False)


def app_dir():
    return os.path.dirname(os.path.abspath(sys.executable))


def suggestion():
    return os.path.join(os.environ.get("SystemDrive", "C:") + os.sep, FOLDER)


def target(chosen):
    """Nunca espalha arquivos em uma pasta geral: cria a do app dentro da escolhida."""
    chosen = os.path.abspath(chosen)
    if os.path.basename(chosen).lower() == FOLDER.lower():
        return chosen
    return os.path.join(chosen, FOLDER)


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def needs_choice(config):
    return (is_app() and not config.get("folder_chosen")
            and os.path.basename(app_dir()).lower() != FOLDER.lower())


def recover_from_cwd():
    """Até a 1.2.9, os arquivos ficavam na pasta de onde o app era aberto."""
    if not is_app():
        return
    for name in DATA:
        old, new = os.path.abspath(name), os.path.join(app_dir(), name)
        if os.path.exists(old) and not os.path.exists(new):
            try:
                shutil.copy2(old, new)
            except OSError as e:
                print(f"Erro ao recuperar {name}: {e}")


def _copy(source, destination):
    """Copia e confere antes de colocar o arquivo no lugar."""
    part = destination + ".parte"
    try:
        shutil.copy2(source, part)
        if not filecmp.cmp(source, part, shallow=False):
            raise OSError("a cópia ficou diferente do original")
        os.replace(part, destination)
    finally:
        if os.path.exists(part):
            os.remove(part)


def move(folder, exe=None, start=None):
    """
    Copia o app e os arquivos dele para a pasta e abre o app lá.
    Se algo falhar, desfaz o que fez e levanta FolderError. Os originais não são tocados.
    """
    exe = os.path.abspath(exe or sys.executable)
    source, new_exe = os.path.dirname(exe), os.path.join(folder, EXE)
    if same(source, folder):
        raise FolderError("O app já está nesta pasta.")
    created, undo = not os.path.isdir(folder), []
    try:
        os.makedirs(folder, exist_ok=True)
        for old, name in [(exe, EXE)] + [(os.path.join(source, n), n) for n in DATA]:
            new = os.path.join(folder, name)
            if not os.path.exists(old):
                continue
            if os.path.exists(new):
                # O que já estava na pasta fica guardado: vale o que a pessoa está usando agora.
                root, ext = os.path.splitext(new)
                kept = f"{root}-anterior-{time.strftime('%Y%m%d-%H%M%S')}{ext}"
                os.replace(new, kept)
                undo.append(lambda kept=kept, new=new: os.replace(kept, new))
            undo.append(lambda new=new: os.path.exists(new) and os.remove(new))
            _copy(old, new)
        (start or _start)(new_exe, exe)
    except OSError as e:
        for step in reversed(undo):
            try:
                step()
            except OSError as error:
                print(f"Erro ao desfazer a mudança: {error}")
        if created:
            try:
                os.rmdir(folder)
            except OSError:
                pass
        raise FolderError(_reason(e)) from e
    for old in glob.glob(os.path.join(glob.escape(folder), "RerollDoCadeiras-anterior-*.exe")):
        try:
            os.remove(old)
        except OSError:
            pass


def _reason(error):
    code = getattr(error, "winerror", None)
    if code == 4551:
        return "O Windows bloqueou o app na pasta nova."
    if code == 32:
        return "Há um Reroll do Cadeiras aberto nesta pasta. Feche-o e tente de novo."
    if isinstance(error, PermissionError):
        return "O Windows não deixa gravar nesta pasta. Escolha outra."
    if code == 112:
        return "Não há espaço nesse disco."
    return f"Não foi possível usar esta pasta: {error}"


def uninstall(delete_data, exe=None, start=None, recycle=None, shell=None, places=None):
    """
    Remove o programa e os atalhos dele. Presets e configurações só saem com delete_data, e vão para a Lixeira.
    O programa aberto não pode se apagar: um script espera ele fechar. Quem chama deve fechar o app em seguida.
    Devolve o que não foi possível remover. Outros arquivos da pasta não são tocados.
    """
    exe = os.path.abspath(exe or sys.executable)
    source = os.path.dirname(exe)
    try:
        (start or _start_uninstall)(exe, source if os.path.basename(source).lower() == FOLDER.lower() else "")
    except OSError as e:
        raise FolderError(f"Não foi possível desinstalar: {e}") from e
    failed = []
    try:
        for path, _ in list(_shortcuts(exe, shell, places)):
            try:
                os.remove(path)
            except OSError:
                failed.append(path)
    except Exception as e:
        print(f"Erro ao procurar atalhos: {e}")
        failed.append("atalhos")
    if delete_data:
        files = [os.path.join(source, name) for name in DATA]
        for name in DATA:
            root, ext = os.path.splitext(os.path.join(glob.escape(source), name))
            files += glob.glob(f"{root}-anterior-*{ext}")
        files = [path for path in files if os.path.isfile(path)]
        if files:
            (recycle or _recycle)(files)
        failed += [path for path in files if os.path.exists(path)]
    return failed


def _start_uninstall(exe, folder):
    fd, script = tempfile.mkstemp(".bat", "desinstalar_reroll_")
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(UNINSTALL_SCRIPT)
    env = {**os.environ, "REROLL_EXE": exe, "REROLL_FOLDER": folder}
    return subprocess.Popen(["cmd", "/c", script], cwd=os.path.dirname(script), env=env, close_fds=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)


def _recycle(paths):
    """Manda para a Lixeira, sem perguntas do Windows."""
    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    names = ctypes.create_unicode_buffer("\0".join(paths) + "\0")
    delete, silent_to_bin = 3, 0x4 | 0x10 | 0x40 | 0x400
    operation = Operation(wFunc=delete, pFrom=ctypes.cast(names, wintypes.LPCWSTR), fFlags=silent_to_bin)
    ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))


def _start(new_exe, old_exe):
    # O app novo não pode herdar a pasta temporária deste, que será apagada ao fechar.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEIPASS", "_PYI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    ctypes.windll.kernel32.SetDllDirectoryW(None)
    subprocess.Popen([new_exe, MOVED, old_exe], cwd=os.path.dirname(new_exe), env=env, close_fds=True)


def finish(argv):
    """No app já aberto na pasta nova: corrige os atalhos e apaga os originais."""
    if not is_app() or len(argv) != 3 or argv[1] != MOVED:
        return
    old, new = os.path.abspath(argv[2]), os.path.abspath(sys.executable)
    if same(old, new):
        return
    try:
        fix_shortcuts(old, new)
    except Exception as e:
        print(f"Erro ao corrigir atalhos: {e}")
    threading.Thread(target=remove_originals, args=(originals(old, new),), daemon=True).start()


def originals(old_exe, new_exe):
    """Só entram arquivos idênticos aos que já estão na pasta nova."""
    pairs = [(old_exe, new_exe)] + [
        (os.path.join(os.path.dirname(old_exe), n), os.path.join(os.path.dirname(new_exe), n)) for n in DATA]
    return [a for a, b in pairs
            if os.path.isfile(a) and os.path.isfile(b) and filecmp.cmp(a, b, shallow=False)]


def remove_originals(paths, seconds=30):
    """O app antigo ainda pode estar fechando: insiste por um tempo."""
    limit = time.monotonic() + seconds
    for path in paths:
        while os.path.exists(path):
            try:
                os.remove(path)
            except OSError as e:
                if time.monotonic() > limit:
                    print(f"Não foi possível apagar {path}: {e}")
                    break
                time.sleep(0.5)


def _shell():
    from win32com.client import Dispatch
    return Dispatch("WScript.Shell")


def _places(shell):
    """Área de trabalho, menu Iniciar e barra de tarefas."""
    return [shell.SpecialFolders("Desktop"), shell.SpecialFolders("Programs"),
            os.path.join(os.environ["APPDATA"], r"Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar")]


def _shortcuts(exe, shell=None, places=None):
    """Atalhos (caminho, atalho) que abrem este programa."""
    shell = shell or _shell()
    for place in places or _places(shell):
        for path in glob.glob(os.path.join(glob.escape(place), "*.lnk")):
            try:
                link = shell.CreateShortcut(path)
                if link.TargetPath and same(link.TargetPath, exe):
                    yield path, link
            except Exception as e:
                print(f"Erro no atalho {path}: {e}")


def fix_shortcuts(old_exe, new_exe, shell=None, places=None):
    """Atalhos do app antigo passam a abrir o novo. Sem atalho na área de trabalho, cria um."""
    shell = shell or _shell()
    places = places or _places(shell)

    def point(link):
        link.TargetPath = new_exe
        link.WorkingDirectory = os.path.dirname(new_exe)
        link.Save()

    for path, link in _shortcuts(old_exe, shell, places):
        try:
            point(link)
        except Exception as e:
            print(f"Erro no atalho {path}: {e}")
    path = os.path.join(places[0], FOLDER + ".lnk")
    if not any(_shortcuts(new_exe, shell, places[:1])) and not os.path.exists(path):
        point(shell.CreateShortcut(path))
