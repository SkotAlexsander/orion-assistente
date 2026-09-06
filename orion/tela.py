"""Deixa ele olhar a sua tela quando voce pergunta sobre ela.

Muda o que da para pedir. Sem isto, "que erro e esse?" exige que voce leia a
mensagem em voz alta para ele; com isto, ele le. O mesmo vale para "o que
esta escrito ai", "resume essa pagina", "o que tem de errado nesse codigo".

Nada fica ligado: a captura acontece no instante da pergunta, o arquivo vai
para .cache/ e e sobrescrito na proxima -- nao ha album de tudo o que passou
pela sua tela.
"""
from __future__ import annotations

import logging
import re
import subprocess
import time
from pathlib import Path

from . import config

log = logging.getLogger("orion.tela")

CAPTURA = config.PASTA_TEMP / "tela.png"

# O que significa "olhe para a tela". Perguntas com demonstrativo -- esse,
# isso, aqui, ai -- quase sempre apontam para algo que esta na frente de voce
# e que ele nao tem como saber de outro jeito.
_OLHAR = re.compile(
    r"\b(na|da|a)\s+tela\b|"
    r"\bo que (esta|ta)\s+(escrito|aparecendo|na tela)\b|"
    r"\b(que|qual)\s+erro\s+(e\s+)?(esse|esta|e este)\b|"
    r"\ble\s+(isso|isto|essa|esse)\b|"
    r"\bolha\s+(isso|isto|essa|esse|aqui|a tela)\b|"
    r"\banalisa\s+(isso|isto|essa|esse|essa imagem)\b|"
    r"\bo que (e|significa)\s+(isso|isto|esse|essa)\b|"
    r"\bresume\s+(isso|isto|essa pagina|esse texto)\b|"
    r"\bconsegue ver\b|\besta vendo\b|\bta vendo\b"
)


def pergunta_sobre_a_tela(chave: str) -> bool:
    return bool(_OLHAR.search(chave))


def capturar(destino: Path | None = None) -> Path | None:
    """Tira um print da tela inteira. None se nao der."""
    destino = destino or CAPTURA
    destino.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
        "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen; "
        "$i=New-Object System.Drawing.Bitmap($b.Width,$b.Height); "
        "$g=[System.Drawing.Graphics]::FromImage($i); "
        "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
        f"$i.Save('{destino}',[System.Drawing.Imaging.ImageFormat]::Png); "
        "$g.Dispose(); $i.Dispose()"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", script],
                       capture_output=True, timeout=25,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as erro:  # noqa: BLE001
        log.warning("nao consegui capturar a tela: %s", erro)
        return None
    if not destino.exists() or destino.stat().st_size < 5000:
        return None
    log.info("tela capturada (%d KB)", destino.stat().st_size // 1024)
    return destino


def montar_pedido(pergunta: str, caminho: Path) -> str:
    """O pedido que vai para o Claude, ja com o caminho da imagem.

    Falar do tamanho da tela nao e detalhe: numa tela ultrawide o texto que
    interessa costuma ocupar um terco da largura, e sem o aviso o modelo
    descreve o conjunto em vez de ler o que voce apontou.
    """
    return (
        f"Esta e a tela do {config.DONO} neste momento: {caminho}\n"
        f"Leia a imagem e responda: {pergunta}\n\n"
        "A tela pode ser larga e ter varias janelas. Se a pergunta apontar "
        "para algo especifico (um erro, um texto, uma janela), encontre esse "
        "trecho e responda sobre ele, em vez de descrever a tela inteira. "
        "Responda em duas ou tres frases, para ser lido em voz alta."
    )


def limpar_antigas(idade_maxima: float = 3600) -> None:
    """Apaga capturas velhas. Nao ha por que guardar a sua tela de uma hora atras."""
    try:
        if CAPTURA.exists() and time.time() - CAPTURA.stat().st_mtime > idade_maxima:
            CAPTURA.unlink()
    except OSError:
        pass
