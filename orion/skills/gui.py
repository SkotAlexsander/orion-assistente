"""As maos dele na sua tela: mouse, teclado e janelas.

Ha tres jeitos de mexer num programa, e eles NAO sao equivalentes. Em ordem
de confiabilidade:

  1. ATALHO DO PROPRIO APP  (Ctrl+Shift+M muta o Discord)
     Instantaneo, funciona com a janela em segundo plano, e nao erra nunca.
     Sempre que existir um atalho, e ele que deve ser usado.

  2. FOCAR A JANELA e mandar teclas
     Confiavel, mas rouba o foco do que voce estava fazendo.

  3. CLICAR NUMA COORDENADA
     O ultimo recurso. Depende de o botao estar onde se espera, e um clique
     errado numa tela cheia pode fazer qualquer coisa. So vale quando os dois
     de cima nao servem -- e ai o Claude olha a tela antes para saber onde.

Usa ctypes direto no user32 em vez de somar mais uma biblioteca: mover o mouse
e enumerar janelas sao tres chamadas de sistema, nao merecem uma dependencia.
"""
from __future__ import annotations

import ctypes
import logging
import time
from ctypes import wintypes

log = logging.getLogger("orion.gui")

user32 = ctypes.WinDLL("user32", use_last_error=True)

# ------------------------------------------------------------------ atalhos
# O que cada programa entende. Vem primeiro porque e o caminho que nao erra.
ATALHOS: dict[str, dict[str, str]] = {
    "discord": {
        "mutar": "ctrl+shift+m",        # liga/desliga o microfone
        "desmutar": "ctrl+shift+m",
        "surdo": "ctrl+shift+d",        # ensurdecer (nao ouve ninguem)
        "atender": "ctrl+enter",
        "desligar": "ctrl+shift+h",     # sair da call
        "silenciar": "ctrl+shift+m",
        "buscar": "ctrl+k",             # pular para servidor/canal
    },
    "spotify": {
        "tocar": "space",
        "pausar": "space",
        "proxima": "ctrl+right",
        "anterior": "ctrl+left",
    },
    "navegador": {
        "nova aba": "ctrl+t",
        "fechar aba": "ctrl+w",
        "recarregar": "f5",
        "buscar": "ctrl+f",
    },
}

# nome da tecla -> codigo virtual do Windows
_TECLAS = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
    "enter": 0x0D, "esc": 0x1B, "escape": 0x1B, "space": 0x20, "tab": 0x09,
    "backspace": 0x08, "delete": 0x2E, "up": 0x26, "down": 0x28,
    "left": 0x25, "right": 0x27, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22,
    **{f"f{n}": 0x6F + n for n in range(1, 13)},
    **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"},
}


def _codigo(nome: str) -> int | None:
    return _TECLAS.get(nome.strip().lower())


def teclar(combinacao: str) -> bool:
    """Manda uma combinacao como "ctrl+shift+m". Segura os modificadores."""
    partes = [p for p in combinacao.lower().replace(" ", "").split("+") if p]
    codigos = [_codigo(p) for p in partes]
    if not codigos or any(c is None for c in codigos):
        log.warning("combinacao desconhecida: %r", combinacao)
        return False

    KEYEVENTF_KEYUP = 0x0002
    try:
        for c in codigos:                       # desce na ordem
            user32.keybd_event(c, 0, 0, 0)
            time.sleep(0.012)
        for c in reversed(codigos):             # sobe na ordem inversa
            user32.keybd_event(c, 0, KEYEVENTF_KEYUP, 0)
            time.sleep(0.012)
        log.info("teclas: %s", combinacao)
        return True
    except Exception as erro:  # noqa: BLE001
        log.warning("falha ao teclar %s: %s", combinacao, erro)
        return False


def digitar(texto: str, intervalo: float = 0.01) -> bool:
    """Escreve um texto. Usa unicode, entao acento e emoji funcionam."""
    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_KEYUP = 0x0002
    try:
        for ch in texto:
            codigo = ord(ch)
            user32.keybd_event(0, codigo, KEYEVENTF_UNICODE, 0)
            user32.keybd_event(0, codigo, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0)
            time.sleep(intervalo)
        log.info("digitou %d caracteres", len(texto))
        return True
    except Exception as erro:  # noqa: BLE001
        log.warning("falha ao digitar: %s", erro)
        return False


# -------------------------------------------------------------------- mouse
def tamanho_tela() -> tuple[int, int]:
    """Largura e altura de TODOS os monitores juntos.

    Importa porque quem olha a captura ve a area toda: numa configuracao de
    tres telas, a coordenada 3000 e o monitor da direita, e nao um erro.
    """
    SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79
    return (user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))


def _origem_virtual() -> tuple[int, int]:
    return (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77))


def mover(x: int, y: int) -> bool:
    ox, oy = _origem_virtual()
    return bool(user32.SetCursorPos(int(x) + ox, int(y) + oy))


def clicar(x: int | None = None, y: int | None = None,
           botao: str = "esquerdo", duplo: bool = False) -> bool:
    """Clica onde voce mandar. Sem coordenada, clica onde o cursor esta."""
    if x is not None and y is not None:
        if not mover(x, y):
            return False
        time.sleep(0.06)   # a janela sob o cursor precisa registrar o hover

    eventos = {
        "esquerdo": (0x0002, 0x0004),
        "direito": (0x0008, 0x0010),
        "meio": (0x0020, 0x0040),
    }.get(botao, (0x0002, 0x0004))

    try:
        for _ in range(2 if duplo else 1):
            user32.mouse_event(eventos[0], 0, 0, 0, 0)
            user32.mouse_event(eventos[1], 0, 0, 0, 0)
            if duplo:
                time.sleep(0.06)
        log.info("clique %s em (%s, %s)", botao, x, y)
        return True
    except Exception as erro:  # noqa: BLE001
        log.warning("falha no clique: %s", erro)
        return False


def rolar(quanto: int) -> bool:
    """Rola a roda do mouse. Positivo sobe, negativo desce."""
    try:
        user32.mouse_event(0x0800, 0, 0, quanto * 120, 0)
        return True
    except Exception:  # noqa: BLE001
        return False


def onde_esta() -> tuple[int, int]:
    """Posicao atual do cursor, em coordenadas da area virtual."""
    class Ponto(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    p = Ponto()
    user32.GetCursorPos(ctypes.byref(p))
    ox, oy = _origem_virtual()
    return (p.x - ox, p.y - oy)


def arrastar(x1: int, y1: int, x2: int, y2: int, passos: int = 24) -> bool:
    """Arrasta de um ponto a outro com o botao esquerdo pressionado.

    O movimento e feito em passos, e nao num salto: janela, barra de rolagem e
    seletor de texto acompanham o cursor, e um pulo de A para B costuma ser
    lido como um clique solto no destino, sem arrasto nenhum.
    """
    BAIXO, CIMA = 0x0002, 0x0004
    try:
        if not mover(x1, y1):
            return False
        time.sleep(0.08)
        user32.mouse_event(BAIXO, 0, 0, 0, 0)
        time.sleep(0.06)
        for i in range(1, passos + 1):
            mover(int(x1 + (x2 - x1) * i / passos),
                  int(y1 + (y2 - y1) * i / passos))
            time.sleep(0.012)
        time.sleep(0.06)
        user32.mouse_event(CIMA, 0, 0, 0, 0)
        log.info("arrastei de (%d,%d) para (%d,%d)", x1, y1, x2, y2)
        return True
    except Exception as erro:  # noqa: BLE001
        log.warning("falha ao arrastar: %s", erro)
        return False


# ------------------------------------------------------------------ janelas
def listar_janelas() -> list[tuple[int, str]]:
    """Todas as janelas visiveis com titulo. E o mapa do que esta aberto."""
    achadas: list[tuple[int, str]] = []
    CB = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visitar(hwnd, _):  # noqa: ANN001
        if not user32.IsWindowVisible(hwnd):
            return True
        tamanho = user32.GetWindowTextLengthW(hwnd)
        if tamanho == 0:
            return True
        buffer = ctypes.create_unicode_buffer(tamanho + 1)
        user32.GetWindowTextW(hwnd, buffer, tamanho + 1)
        titulo = buffer.value.strip()
        if titulo:
            achadas.append((hwnd, titulo))
        return True

    user32.EnumWindows(CB(visitar), 0)
    return achadas


def achar_janela(nome: str) -> tuple[int, str] | None:
    alvo = nome.strip().lower()
    for hwnd, titulo in listar_janelas():
        if alvo in titulo.lower():
            return hwnd, titulo
    return None


def focar(nome: str) -> str | None:
    """Traz a janela para a frente. Devolve o titulo dela, ou None.

    O Windows recusa SetForegroundWindow vindo de um processo que nao esta em
    primeiro plano -- e uma protecao contra janelas que roubam o foco. O
    truque de minimizar e restaurar contorna isso sem precisar de privilegio.
    """
    achou = achar_janela(nome)
    if achou is None:
        log.info("nao achei janela com %r", nome)
        return None
    hwnd, titulo = achou
    try:
        user32.ShowWindow(hwnd, 6)   # SW_MINIMIZE
        time.sleep(0.12)
        user32.ShowWindow(hwnd, 9)   # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.25)             # a janela precisa terminar de subir
        log.info("foquei: %s", titulo)
        return titulo
    except Exception as erro:  # noqa: BLE001
        log.warning("falha ao focar %s: %s", nome, erro)
        return None


def atalho_de(programa: str, acao: str) -> str | None:
    """O atalho que aquele programa entende para aquela acao, se houver."""
    tabela = ATALHOS.get(programa.strip().lower())
    if not tabela:
        return None
    return tabela.get(acao.strip().lower())
