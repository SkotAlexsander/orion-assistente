"""Notificacao do Windows -- o aviso que sobrevive a voce nao estar na sala."""
from __future__ import annotations

import logging
import threading

from . import config

log = logging.getLogger("orion.notificar")


def _enviar(titulo: str, corpo: str) -> None:
    try:
        from win11toast import notify

        notify(titulo, corpo, app_id=config.NOME, duration="short")
    except Exception as erro:  # noqa: BLE001 -- notificacao nunca derruba nada
        log.debug("toast falhou: %s", erro)


def avisar(corpo: str, titulo: str | None = None) -> None:
    """Dispara o toast numa thread: o win11toast bloqueia enquanto exibe."""
    if not corpo:
        return
    threading.Thread(
        target=_enviar,
        args=(titulo or config.NOME, corpo[:250]),
        daemon=True,
    ).start()
