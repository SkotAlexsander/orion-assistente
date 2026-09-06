"""Diz se ISTO e voz humana -- nao se esta alto.

O gravador antigo decidia por volume: passou de LIMIAR_VOZ, e fala; abaixo
disso, silencio. Funciona numa sala vazia e falha em toda outra situacao:

  - com o controle de ganho ligado, o proprio ruido de fundo e amplificado
    nas pausas, fica acima do limiar, e a gravacao NUNCA termina -- vai ate o
    teto de 20 segundos e manda 20 segundos de nada para o Whisper;
  - com ventilador, ar-condicionado ou musica na caixa de som, o mesmo;
  - falando baixo, o oposto: a fala nao alcanca o limiar e ele corta voce no
    meio da frase.

O Silero VAD decide pelo formato do som, nao pela energia. Um ventilador alto
da probabilidade baixa; um sussurro perto do microfone da probabilidade alta.
E o modelo ja esta aqui: vem dentro do faster-whisper (1,2 MB, ONNX), entao
nao ha dependencia nova para instalar.

Custo medido: cerca de 0,2 ms por janela de 32 ms de audio, o que da menos de
1% de um nucleo rodando continuamente.

HISTERESE. Entrar em "esta falando" exige probabilidade alta; sair exige uma
probabilidade bem mais baixa. Sem isso, a oscilacao normal do modelo no meio
de uma palavra ligaria e desligaria o estado varias vezes por segundo, e
qualquer contagem de silencio em cima disso vira lixo.
"""
from __future__ import annotations

import logging
import os
import threading

import numpy as np

log = logging.getLogger("orion.vad")

JANELA = 512        # 32 ms a 16 kHz -- o tamanho que o modelo espera
CONTEXTO = 64       # amostras da janela anterior que entram junto


def _caminho_modelo() -> str:
    from faster_whisper.utils import get_assets_path

    return os.path.join(get_assets_path(), "silero_vad_v6.onnx")


class Vad:
    """Detector de fala em fluxo. Alimente bloco a bloco, na ordem."""

    def __init__(self, entrar: float = 0.5, sair: float = 0.3) -> None:
        import onnxruntime as ort

        opcoes = ort.SessionOptions()
        # Um nucleo basta e evita brigar com o Whisper e o wake word pelos
        # mesmos threads -- os tres rodam ao mesmo tempo nesta maquina.
        opcoes.inter_op_num_threads = 1
        opcoes.intra_op_num_threads = 1
        opcoes.log_severity_level = 4
        self._sessao = ort.InferenceSession(
            _caminho_modelo(), providers=["CPUExecutionProvider"],
            sess_options=opcoes)

        self.entrar = entrar
        self.sair = sair
        # O modelo carrega estado (h, c e o contexto) de uma janela para a
        # outra, e ha um unico detector no processo. Duas threads alimentando
        # ao mesmo tempo nao dariam erro -- misturariam as duas falas dentro
        # da mesma memoria, e o resultado seria ruim sem parecer quebrado.
        self._trava = threading.Lock()
        self.falando = False
        self.ultima_prob = 0.0
        self._sobra = np.zeros(0, dtype=np.float32)
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._contexto = np.zeros((1, CONTEXTO), dtype=np.float32)

    def reiniciar(self) -> None:
        """Zera a memoria do modelo. Entre uma gravacao e outra."""
        with self._trava:
            self._zerar()

    def _zerar(self) -> None:
        self.falando = False
        self.ultima_prob = 0.0
        self._sobra = np.zeros(0, dtype=np.float32)
        self._h[:] = 0.0
        self._c[:] = 0.0
        self._contexto[:] = 0.0

    def _uma_janela(self, janela: np.ndarray) -> float:
        entrada = np.concatenate(
            [self._contexto, janela.reshape(1, -1)], axis=1).astype(np.float32)
        prob, self._h, self._c = self._sessao.run(
            None, {"input": entrada, "h": self._h, "c": self._c})
        self._contexto = janela[-CONTEXTO:].reshape(1, -1).astype(np.float32)
        return float(np.asarray(prob).reshape(-1)[-1])

    def alimentar(self, bloco: np.ndarray) -> float:
        """Consome um bloco do microfone e devolve a maior probabilidade nele.

        O microfone entrega 1280 amostras por bloco e o modelo come 512, entao
        a sobra fica guardada para o proximo -- e por isso que os blocos
        precisam chegar em ordem, sem buraco.
        """
        with self._trava:
            amostras = np.concatenate(
                [self._sobra, np.asarray(bloco, dtype=np.float32)])
            total = (len(amostras) // JANELA) * JANELA
            self._sobra = amostras[total:]
            if total == 0:
                return self.ultima_prob

            maior = 0.0
            for inicio in range(0, total, JANELA):
                prob = self._uma_janela(amostras[inicio:inicio + JANELA])
                maior = max(maior, prob)
                # histerese: sobe no limiar alto, so desce no baixo
                if prob >= self.entrar:
                    self.falando = True
                elif prob < self.sair:
                    self.falando = False
            self.ultima_prob = maior
            return maior


_compartilhado: "Vad | None" = None


def obter() -> "Vad | None":
    """O detector unico do processo. None se nao der para carregar.

    Nunca levanta excecao: sem VAD o gravador volta a decidir por volume, que
    e pior mas continua funcionando. Ficar mudo porque um modelo opcional nao
    carregou seria a troca errada.
    """
    global _compartilhado
    if _compartilhado is None:
        try:
            from .. import config

            _compartilhado = Vad(entrar=config.VAD_ENTRAR,
                                 sair=config.VAD_SAIR)
            log.info("VAD pronto (silero v6)")
        except Exception:  # noqa: BLE001
            log.warning("nao consegui carregar o VAD; "
                        "o gravador vai decidir por volume", exc_info=True)
            return None
    return _compartilhado
