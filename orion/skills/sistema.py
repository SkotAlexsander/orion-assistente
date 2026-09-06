"""Controle do Windows: volume, programas, hora, print da tela."""
from __future__ import annotations

import datetime as dt
import logging
import os
import subprocess
from pathlib import Path

log = logging.getLogger("orion.sistema")

DIAS = ["segunda-feira", "terca-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sabado", "domingo"]
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]

# O que voce fala -> o que o Windows executa.
PROGRAMAS: dict[str, str] = {
    "bloco de notas": "notepad.exe",
    "notepad": "notepad.exe",
    "calculadora": "calc.exe",
    "explorador": "explorer.exe",
    "arquivos": "explorer.exe",
    "pintura": "mspaint.exe",
    "paint": "mspaint.exe",
    "terminal": "wt.exe",
    "prompt": "cmd.exe",
    "powershell": "powershell.exe",
    "gerenciador de tarefas": "taskmgr.exe",
    "configuracoes": "ms-settings:",
    "spotify": "spotify:",
    "steam": "steam://open/main",
    "discord": "discord:",
    "vscode": "code",
    "code": "code",
}


# ------------------------------------------------------------------ volume
def _controle_volume():
    """Handle do volume mestre. Precisa de COM inicializado nesta thread."""
    from ctypes import POINTER, cast

    import comtypes
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    comtypes.CoInitialize()
    alto_falantes = AudioUtilities.GetSpeakers()
    interface = alto_falantes.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(interface, POINTER(IAudioEndpointVolume))


def volume_atual() -> int:
    return round(_controle_volume().GetMasterVolumeLevelScalar() * 100)


def definir_volume(porcento: int) -> int:
    alvo = max(0, min(100, int(porcento)))
    _controle_volume().SetMasterVolumeLevelScalar(alvo / 100.0, None)
    log.info("volume -> %d%%", alvo)
    return alvo


def ajustar_volume(delta: int) -> int:
    return definir_volume(volume_atual() + delta)


def mudo(ligado: bool | None = None) -> bool:
    ctrl = _controle_volume()
    estado = bool(ctrl.GetMute()) if ligado is None else not ligado
    ctrl.SetMute(0 if estado else 1, None)
    return not estado


# --------------------------------------------------------------- programas
def abrir_programa(nome: str) -> bool:
    chave = nome.strip().lower()
    comando = PROGRAMAS.get(chave)
    if comando is None:
        for apelido, alvo in PROGRAMAS.items():
            if apelido in chave:
                comando = alvo
                break
    if comando is None:
        return False
    log.info("abrindo programa: %s", comando)
    try:
        if comando.endswith(":") or "://" in comando:
            os.startfile(comando)  # noqa: S606 -- protocolo do Windows
        else:
            subprocess.Popen(comando, shell=True)  # noqa: S602
        return True
    except OSError as erro:
        log.warning("nao consegui abrir %s: %s", comando, erro)
        return False


def fechar_programa(nome: str) -> bool:
    import psutil

    alvo = nome.strip().lower()
    mortos = 0
    for proc in psutil.process_iter(["name"]):
        nome_proc = (proc.info["name"] or "").lower()
        if alvo in nome_proc or nome_proc.startswith(alvo):
            try:
                proc.terminate()
                mortos += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    log.info("encerrados %d processos parecidos com %r", mortos, nome)
    return mortos > 0


# ------------------------------------------------------------------- midia
# As teclas de midia do teclado. Funcionam em qualquer player que respeite o
# padrao do Windows -- Spotify, YouTube no navegador, VLC, Netflix.
def _tecla_midia(nome: str) -> bool:
    from pynput.keyboard import Controller, Key

    teclas = {
        "play": Key.media_play_pause,
        "proxima": Key.media_next,
        "anterior": Key.media_previous,
    }
    tecla = teclas.get(nome)
    if tecla is None:
        return False
    try:
        teclado = Controller()
        teclado.press(tecla)
        teclado.release(tecla)
        return True
    except Exception as erro:  # noqa: BLE001
        log.warning("tecla de midia %s falhou: %s", nome, erro)
        return False


def play_pause() -> bool:
    return _tecla_midia("play")


def proxima_faixa() -> bool:
    return _tecla_midia("proxima")


def faixa_anterior() -> bool:
    return _tecla_midia("anterior")


# ------------------------------------------------------------- hora e data
def que_horas() -> str:
    agora = dt.datetime.now()
    hora, minuto = agora.hour, agora.minute
    if minuto == 0:
        return f"{hora} em ponto"
    return f"{hora} e {minuto:02d}"


def que_dia() -> str:
    hoje = dt.date.today()
    return f"{DIAS[hoje.weekday()]}, {hoje.day} de {MESES[hoje.month - 1]} de {hoje.year}"


# -------------------------------------------------------------------- tela
def print_da_tela(destino: Path) -> Path:
    """Salva um print da tela inteira e devolve o caminho."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
        "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen; "
        "$i=New-Object System.Drawing.Bitmap($b.Width,$b.Height); "
        "$g=[System.Drawing.Graphics]::FromImage($i); "
        "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
        f"$i.Save('{destino}',[System.Drawing.Imaging.ImageFormat]::Png)"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script],
                   capture_output=True, timeout=30)
    return destino


def bloquear_tela() -> None:
    subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], timeout=10)
