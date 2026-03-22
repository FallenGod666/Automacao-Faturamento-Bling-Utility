import urllib.request
import json
import os
import sys
import subprocess
import time
from version import __version__

# Configurações do seu Repositório (Altere se mudar o dono ou o repositório)
REPO_OWNER = "FallenGod666"
REPO_NAME = "Automacao-Faturamento-Bling-Utility"
API_URL = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/latest"

def parse_version(ver_str):
    """Remove letras (como o 'v' inicial) e converte para tupla de inteiros para comparação"""
    clean_ver = ''.join([c for c in ver_str if c.isdigit() or c == '.'])
    if not clean_ver:
        return (0,0,0)
    try:
        return tuple(map(int, clean_ver.split('.')))
    except:
        return (0,0,0)

def check_for_updates():
    """
    Verifica se existe uma nova releae no GitHub.
    Retorna (True, versao_nova, url_download) caso exista uma atualização.
    Retorna (False, None, None) caso contrário ou falha.
    """
    try:
        req = urllib.request.Request(API_URL, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())
            
            latest_version_tag = data.get("tag_name", "")
            latest_version_tuple = parse_version(latest_version_tag)
            current_version_tuple = parse_version(__version__)
            
            # Compara as versões (ex: (1,0,1) > (1,0,0))
            if latest_version_tuple > current_version_tuple:
                # Procura pelo asset chamado OmniBling.exe ou qualquer arquivo .exe
                assets = data.get("assets", [])
                download_url = None
                for asset in assets:
                    if asset.get("name", "").endswith(".exe"):
                        download_url = asset.get("browser_download_url")
                        break
                
                if download_url:
                    return True, latest_version_tag, download_url
                
            return False, latest_version_tag, None
    except Exception as e:
        print(f"Erro ao verificar atualizações: {e}")
        return False, None, None

def download_and_install_update(download_url, progress_callback=None):
    """
    Baixa o novo executável em chunks, exibindo progresso.
    No final, programa a reinicialização.
    """
    update_filename = "update_OmniBling.exe"
    current_executable = sys.executable 
    
    # Se estivemos num script Python solto (dev), não substitui python.exe
    if not getattr(sys, 'frozen', False):
        print("Ambiente de desenvolvimento detectado. Abortando auto-replace do executável.")
        return False

    original_filename = os.path.basename(current_executable)
    
    try:
        req = urllib.request.Request(download_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as response:
            total_size_str = response.getheader('Content-Length')
            total_size = int(total_size_str) if total_size_str else 0
            
            downloaded_size = 0
            chunk_size = 1024 * 64 # 64KB
            
            with open(update_filename, 'wb') as f:
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded_size += len(chunk)
                    
                    if total_size > 0 and progress_callback:
                        percent = (downloaded_size / total_size) * 100
                        progress_callback(percent)
                        
        # Prepara o script Batch de instalação
        bat_content = f"""@echo off
echo Atualizando o OmniBling... Aguarde um instante!
timeout /t 3 /nobreak > NUL
del "{original_filename}"
ren "{update_filename}" "{original_filename}"
start "" "{original_filename}"
del "%~f0"
"""
        with open("update.bat", "w", encoding="utf-8") as bat:
            bat.write(bat_content)
            
        # Executa o BAT e retorna True para que a aplicação principal saiba que deve encerrar
        subprocess.Popen("update.bat", shell=True)
        return True

    except Exception as e:
        print(f"Erro ao baixar/instalar atualização: {e}")
        if os.path.exists(update_filename):
            try:
                os.remove(update_filename)
            except:
                pass
        return False
