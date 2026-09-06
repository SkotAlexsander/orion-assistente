"""A janela do Orion: a esfera 3D e a ponte entre ela e o Python.

Roda numa janela sem bordas, sempre no topo, arrastavel pela propria esfera.
Usa o WebView2 (que ja vem no Windows 11), entao nao ha Electron nem Chromium
embarcado: a janela custa ~40 MB de RAM em vez de 300.

O contrato com o JavaScript e minusculo, de proposito:

    window.orion.estado("ouvindo")      muda cor, agitacao e o rotulo
    window.orion.nivel(0.42)            amplitude do audio, 0..1
    window.orion.legenda("texto", "usuario"|"orion")

Se a janela estiver fechada ou ainda carregando, toda chamada vira no-op --
o assistente continua funcionando sem rosto.
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Callable

from . import config

log = logging.getLogger("orion.interface")

ESTADOS = ("repouso", "ouvindo", "pensando", "falando", "erro")


class Ponte:
    """Objeto exposto ao JavaScript como `window.pywebview.api`."""

    def __init__(self, ao_acordar: Callable[[], None], ao_esconder: Callable[[], None]):
        self._ao_acordar = ao_acordar
        self._ao_esconder = ao_esconder

    def acordar(self) -> None:
        """Clique na esfera: mesma coisa que dizer 'Orion'."""
        threading.Thread(target=self._ao_acordar, daemon=True).start()

    def esconder(self) -> None:
        self._ao_esconder()


class Interface:
    """Fachada que o resto do programa usa. Nunca levanta excecao."""

    def __init__(self) -> None:
        self._janela = None
        self._pronta = threading.Event()
        self._estado = "repouso"
        self._visivel = not config.JANELA_INICIAR_ESCONDIDA
        # True quando VOCE mandou aparecer; nesse caso ela nao some sozinha
        self.fixada = False
        self._nivel_anterior = -1.0

    # ------------------------------------------------------------ ciclo de vida
    def criar(self, ao_acordar: Callable[[], None]) -> None:
        import webview

        html = Path(__file__).resolve().parent.parent / "ui" / "orbe.html"
        self._janela = webview.create_window(
            title=config.NOME,
            url=str(html),
            js_api=Ponte(ao_acordar, self.esconder),
            width=config.JANELA_LARGURA,
            height=config.JANELA_ALTURA,
            frameless=True,
            easy_drag=False,        # o arrasto vem da regiao no HTML
            on_top=config.JANELA_SEMPRE_NO_TOPO,
            transparent=config.JANELA_TRANSPARENTE,
            background_color="#05070d",
            resizable=True,
            min_size=(240, 300),
        )
        self._janela.events.loaded += self._quando_carregar

    def _quando_carregar(self) -> None:
        self._pronta.set()
        log.info("esfera carregada")
        # o WebView2 nao aceita query string em file://, entao a flag vai por JS
        modo = "true" if config.JANELA_TRANSPARENTE else "false"
        self._js(f"document.body.classList.toggle('transparente', {modo})")
        self.estado("repouso")
        # so da para esconder depois que a janela existe de verdade
        if config.JANELA_INICIAR_ESCONDIDA:
            self.esconder()

    def rodar(self, alvo: Callable[[], None]) -> None:
        """Bloqueia a thread principal com o loop da janela.

        `alvo` roda em paralelo -- e onde o assistente de fato vive.
        """
        import webview

        webview.start(alvo, private_mode=False, storage_path=str(config.PASTA_TEMP / "webview"))

    # ------------------------------------------------------------------ desenho
    def _js(self, codigo: str) -> None:
        if self._janela is None or not self._pronta.is_set():
            return
        try:
            self._janela.evaluate_js(codigo)
        except Exception as erro:  # noqa: BLE001 -- a cara nunca derruba o corpo
            log.debug("evaluate_js falhou: %s", erro)

    def estado(self, nome: str) -> None:
        if nome not in ESTADOS:
            return
        self._estado = nome
        self._js(f"window.orion.estado({json.dumps(nome)})")

    def nivel(self, valor: float) -> None:
        """Amplitude do audio. Chamada ~20x/s, entao evita repetir o mesmo valor."""
        valor = max(0.0, min(1.0, float(valor)))
        if abs(valor - self._nivel_anterior) < 0.015:
            return
        self._nivel_anterior = valor
        self._js(f"window.orion.nivel({valor:.3f})")

    def legenda(self, texto: str, dono: str = "orion") -> None:
        self._js(f"window.orion.legenda({json.dumps(texto)}, {json.dumps(dono)})")

    # ------------------------------------------------------------- visibilidade
    def esconder(self) -> None:
        if self._janela is None:
            return
        try:
            self._janela.hide()
            self._visivel = False
        except Exception:  # noqa: BLE001
            log.debug("nao consegui esconder a janela")

    def mostrar(self) -> None:
        if self._janela is None:
            return
        try:
            self._janela.show()
            self._visivel = True
        except Exception:  # noqa: BLE001
            log.debug("nao consegui mostrar a janela")

    def alternar(self) -> None:
        """Alterna e FIXA no estado escolhido.

        Fixar importa: se voce abriu a esfera pela bandeja para olhar, ela nao
        pode sumir sozinha assim que ele terminar de responder.
        """
        if self._visivel:
            self.fixada = False
            self.esconder()
        else:
            self.fixada = True
            self.mostrar()

    def auto_mostrar(self) -> None:
        """Aparece porque ele acordou -- nao porque voce pediu."""
        if config.JANELA_AUTO and not self._visivel:
            self.mostrar()

    def auto_esconder(self) -> None:
        """Some porque a conversa acabou. Respeita a janela fixada por voce."""
        if config.JANELA_AUTO and not self.fixada:
            self.esconder()

    def encerrar(self) -> None:
        if self._janela is None:
            return
        try:
            self._janela.destroy()
        except Exception:  # noqa: BLE001
            pass


class InterfaceMuda(Interface):
    """Modo sem rosto -- para rodar o Orion no terminal, sem janela."""

    def criar(self, ao_acordar):  # noqa: D102, ANN001
        return None

    def rodar(self, alvo):  # noqa: D102, ANN001
        alvo()

    def _js(self, codigo: str) -> None:
        return None

    def auto_mostrar(self) -> None:
        return None

    def auto_esconder(self) -> None:
        return None
