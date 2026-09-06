"""Garante que so existe UM Orion rodando.

Isto deixa de ser detalhe no momento em que ele passa a subir sozinho com o
Windows: voce esquece que ele ja esta la, clica no atalho, e as duas copias
disputam o microfone. O sintoma e horrivel de diagnosticar -- ele passa a
ouvir metade das frases, porque cada instancia leva metade dos blocos de audio.

Usa um mutex nomeado do proprio Windows em vez de arquivo de lock: o sistema
libera sozinho quando o processo morre, inclusive se morrer de forma feia.
Arquivo de lock ficaria orfao depois de um travamento e exigiria limpeza
manual.
"""
from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes

log = logging.getLogger("orion.instancia")

ERRO_JA_EXISTE = 183  # ERROR_ALREADY_EXISTS
NOME_MUTEX = "Global\\OrionAssistentePessoal"

_mutex = None


def unica() -> bool:
    """True se esta e a unica instancia. False se ja tem outra de pe.

    O handle fica guardado num global de proposito: se ele for coletado, o
    mutex morre junto e a garantia evapora.
    """
    global _mutex
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE

        _mutex = kernel32.CreateMutexW(None, False, NOME_MUTEX)
        if not _mutex:
            log.debug("nao consegui criar o mutex; seguindo sem a garantia")
            return True
        if ctypes.get_last_error() == ERRO_JA_EXISTE:
            log.warning("ja existe um Orion rodando nesta maquina")
            return False
        return True
    except Exception:  # noqa: BLE001 -- sem mutex e melhor rodar do que nao rodar
        log.debug("mutex indisponivel; seguindo sem a garantia", exc_info=True)
        return True


def liberar() -> None:
    global _mutex
    if _mutex:
        try:
            ctypes.WinDLL("kernel32").CloseHandle(_mutex)
        except Exception:  # noqa: BLE001
            pass
        _mutex = None
