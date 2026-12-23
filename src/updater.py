"""
Módulo de auto-atualização via GitHub Releases.
Gerencia verificação e instalação de atualizações.
"""
import ssl
import urllib.error
import urllib.request
import json
import os
import sys
import subprocess
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import APP_VERSION, GITHUB_REPO


CERTIFICATE_ERROR = ("O Windows não confirmou a segurança da conexão com o GitHub.\n\n"
                     "Confira a data e a hora do computador e tente de novo. Se continuar, "
                     "baixe a nova versão pelo navegador.")


def is_certificate_error(error):
    return isinstance(getattr(error, "reason", error), ssl.SSLCertVerificationError)


def open_url(request, timeout):
    """Abre o endereço com o certificado sempre verificado.

    O Python só conhece as raízes já guardadas no Windows, que baixa as demais quando um programa dele precisa.
    Se faltar uma, o curl do Windows faz o mesmo pedido para ela ser baixada, e a conexão é refeita.
    """
    try:
        return urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context())
    except urllib.error.URLError as error:
        if not is_certificate_error(error):
            raise
    curl = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "curl.exe")
    try:
        subprocess.run([curl, "-sIL", "-o", "NUL", "--max-time", "15", request.full_url], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        pass  # sem o curl, a nova tentativa mostra o erro original
    return urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context())


class AutoUpdater:
    """Sistema de auto-atualização via GitHub Releases."""
    
    def __init__(self, current_version=None, github_repo=None):
        self.current_version = current_version or APP_VERSION
        self.github_repo = github_repo or GITHUB_REPO
        self.update_url = f"https://api.github.com/repos/{self.github_repo}/releases/latest"
    
    def check_for_updates(self):
        """
        Verifica se há atualizações disponíveis.
        
        Returns:
            dict: Informações sobre a atualização disponível ou erro.
        """
        try:
            req = urllib.request.Request(
                self.update_url,
                headers={'User-Agent': 'RerollDoCadeiras-Updater'}
            )
            with open_url(req, 10) as response:
                data = json.loads(response.read().decode())
            
            latest_version = data.get('tag_name', '').lstrip('v')
            download_url = None
            
            # Procura o .exe nos assets (APENAS .exe é válido para atualização)
            for asset in data.get('assets', []):
                if asset['name'].endswith('.exe'):
                    download_url = asset['browser_download_url']
                    break
            
            if self._is_newer_version(latest_version):
                return {
                    'available': True,
                    'version': latest_version,
                    'download_url': download_url,
                    'release_notes': data.get('body', 'Sem notas de atualização'),
                    'html_url': data.get('html_url', '')
                }
            
            return {'available': False}
            
        except Exception as e:
            print(f"Erro ao verificar atualizações: {e}")
            return {'available': False, 'error': CERTIFICATE_ERROR if is_certificate_error(e) else str(e)}
    
    def _is_newer_version(self, remote_version):
        """
        Compara versões no formato X.Y.Z.
        
        Args:
            remote_version: Versão remota para comparar.
            
        Returns:
            bool: True se a versão remota é mais nova.
        """
        try:
            local_parts = [int(x) for x in self.current_version.split('.')]
            remote_parts = [int(x) for x in remote_version.split('.')]
            return remote_parts > local_parts
        except (ValueError, AttributeError):
            return False
    
    def download_and_install(self, download_url, progress_callback=None):
        """
        Baixa e instala a atualização.
        
        Args:
            download_url: URL do arquivo para download.
            progress_callback: Função callback para reportar progresso (0-100).
            
        Returns:
            bool: True se a instalação foi iniciada com sucesso.
        """
        try:
            # Cria arquivo temporário
            temp_dir = tempfile.gettempdir()
            new_exe_path = os.path.join(temp_dir, "RerollDoCadeiras_new.exe")
            
            # Baixa o arquivo com chunks para melhor performance
            req = urllib.request.Request(
                download_url,
                headers={'User-Agent': 'RerollDoCadeiras-Updater'}
            )
            
            with open_url(req, 60) as response:
                total_size = int(response.headers.get('Content-Length', 0))
                downloaded = 0
                chunk_size = 65536  # 64KB chunks para download mais rápido
                
                with open(new_exe_path, 'wb') as f:
                    while True:
                        chunk = response.read(chunk_size)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        if progress_callback and total_size > 0:
                            percent = min(100, (downloaded * 100) // total_size)
                            progress_callback(percent)
            
            # Verifica se o arquivo foi baixado
            if not os.path.exists(new_exe_path) or os.path.getsize(new_exe_path) < 1000:
                print("Erro: Arquivo baixado está vazio ou muito pequeno")
                return False
            
            # Cria script batch para substituir o executável
            current_exe = sys.executable if getattr(sys, 'frozen', False) else None
            
            if current_exe:
                batch_path = os.path.join(temp_dir, "update_reroll.bat")
                batch_content = self._create_update_batch(new_exe_path, current_exe)
                
                with open(batch_path, 'w', encoding='utf-8') as f:
                    f.write(batch_content)
                
                # Executa o batch em processo separado
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                
                subprocess.Popen(
                    ['cmd', '/c', batch_path],
                    creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP,
                    startupinfo=startupinfo,
                    close_fds=True
                )
                return True
            else:
                # Modo desenvolvimento - apenas notifica
                print(f"Modo dev: Novo exe baixado em {new_exe_path}")
                return False
            
        except Exception as e:
            print(f"Erro ao instalar atualização: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _create_update_batch(self, new_exe_path, current_exe):
        """
        Cria o conteúdo do script batch de atualização.
        
        Args:
            new_exe_path: Caminho do novo executável.
            current_exe: Caminho do executável atual.
            
        Returns:
            str: Conteúdo do script batch.
        """
        # Escapa caminhos para batch
        new_exe = new_exe_path.replace('/', '\\')
        cur_exe = current_exe.replace('/', '\\')
        cur_dir = os.path.dirname(current_exe).replace('/', '\\')
        exe_name = cur_exe.rsplit('\\', 1)[-1]
        
        return f'''@echo off
chcp 65001 >nul
echo ========================================
echo    Atualizando Reroll do Cadeiras...
echo ========================================
echo.
echo Aguardando programa fechar...

:WAIT_LOOP
timeout /t 1 /nobreak >nul
tasklist /FI "IMAGENAME eq {exe_name}" /FO CSV /NH 2>NUL | find /I "{exe_name}">NUL
if "%ERRORLEVEL%"=="0" (
    echo    Ainda em execucao, aguardando...
    goto WAIT_LOOP
)

echo Programa fechado.
echo Aguardando liberacao de arquivos...
timeout /t 3 /nobreak >nul

echo Copiando nova versao...
copy /Y "{new_exe}" "{cur_exe}"
if errorlevel 1 (
    echo.
    echo ERRO: Falha ao copiar arquivo!
    echo Tentando novamente em 3 segundos...
    timeout /t 3 /nobreak >nul
    copy /Y "{new_exe}" "{cur_exe}"
    if errorlevel 1 (
        echo.
        echo ERRO FATAL: Nao foi possivel copiar o arquivo.
        echo Copie manualmente de: "{new_exe}"
        echo Para: "{cur_exe}"
        pause
        exit /b 1
    )
)

echo.
echo Limpando arquivos temporarios...
del /f /q "{new_exe}" 2>nul

echo.
echo ========================================
echo    Atualizacao concluida com sucesso!
echo ========================================
echo.
echo Iniciando nova versao em 3 segundos...
timeout /t 3 /nobreak >nul

cd /d "{cur_dir}"
set PYINSTALLER_RESET_ENVIRONMENT=1
start "" "{cur_exe}"

echo.
echo Fechando instalador...
timeout /t 2 /nobreak >nul
del /f /q "%~f0" 2>nul
exit
'''
