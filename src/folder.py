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
import threading
import time

from src.config import CONFIG_NAME, PRESETS_NAME

FOLDER = "Reroll do Cadeiras"
EXE = "RerollDoCadeiras.exe"
MOVED = "--vim-de"
DATA = (CONFIG_NAME, PRESETS_NAME)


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


def fix_shortcuts(old_exe, new_exe, shell=None, places=None):
    """Atalhos do app antigo passam a abrir o novo. Sem atalho na área de trabalho, cria um."""
    if shell is None:
        from win32com.client import Dispatch
        shell = Dispatch("WScript.Shell")
    if places is None:
        roaming = os.environ["APPDATA"]
        places = [shell.SpecialFolders("Desktop"), shell.SpecialFolders("Programs"),
                  os.path.join(roaming, r"Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar")]

    def point(link):
        link.TargetPath = new_exe
        link.WorkingDirectory = os.path.dirname(new_exe)
        link.Save()

    on_desktop = False
    for place in places:
        for path in glob.glob(os.path.join(glob.escape(place), "*.lnk")):
            try:
                link = shell.CreateShortcut(path)
                if link.TargetPath and same(link.TargetPath, old_exe):
                    point(link)
                on_desktop |= place == places[0] and same(link.TargetPath or ".", new_exe)
            except Exception as e:
                print(f"Erro no atalho {path}: {e}")
    path = os.path.join(places[0], FOLDER + ".lnk")
    if not on_desktop and not os.path.exists(path):
        point(shell.CreateShortcut(path))
