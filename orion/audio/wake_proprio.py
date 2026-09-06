"""Detector do nome dele, treinado aqui mesmo (treinar_wake/treinar_local.py).

Funciona em duas etapas, e as duas existem por um motivo concreto.

ETAPA 1 -- o classificador, sempre ligado (~3% de um nucleo)
    Reaproveita os modelos ONNX do openWakeWord para virar audio em
    embeddings, e um classificador pequeno decide se aquilo foi "Orion".
    Sozinho ele erra: o conjunto de treino tem centenas de frases negativas,
    nao as milhares de horas que os modelos de fabrica usaram. Medido no
    treino: ~1% de disparo errado por janela.

    Duas defesas baratas cortam quase tudo isso:
      - QUADROS SEGUIDOS. A palavra dura uns 0,6 s, entao aparece em varias
        janelas em sequencia. Um pico isolado e ruido, e ignorar picos
        isolados derruba a taxa de erro de uma ordem de grandeza.
      - DESCANSO depois de aceitar, para o eco da propria palavra nao contar
        como um segundo chamado.

ETAPA 2 -- o Whisper confere (opcional, ligado por padrao)
    So roda QUANDO a etapa 1 aceita, nunca em tempo integral. Medi antes de
    escolher: transcrever continuamente custaria 86% de um nucleo, inviavel;
    rodando so nos disparos, custa 1,3 s de vez em quando. Ele pega os ultimos
    2 segundos, transcreve com o modelo "tiny" e confirma se o nome esta ali.
    E o que permite viver com um classificador imperfeito.
"""
from __future__ import annotations

import collections
import logging
import re
import time
import unicodedata
from pathlib import Path

import numpy as np

from .. import config

log = logging.getLogger("orion.wake")

# Como o Whisper costuma ESCREVER o nome quando o ouve. Nao basta procurar a
# grafia certa: o modelo transcreve foneticamente, e um nome curto dito de
# supetao vira coisas como "tailor" ou "ori on". Cada nome tem sua lista.
_VARIANTES = {
    "orion": (r"orion|orions|orian|oriom|oryon|oriona|"
              r"ori on|ori-on|o rion|o ri on|aurion|aryon|orlon"),
    "taylor": (r"taylor|tailor|tayler|teilor|teylor|tailer|taylo|tailo|"
               r"tay lor|tei lor|tailour|taylour|taila|teila"),
}


# Palavras comuns do portugues que caem perto do nome por semelhanca e NAO
# podem valer como chamado. "tela" fica a uma edicao de "teila", e voce fala
# de tela o tempo todo com ela ("olha a tela", "que erro tem na tela").
_PARECIDAS_PROIBIDAS = {
    "tela", "telas", "tenta", "tenha", "tenho", "tudo", "teatro", "telha",
    "tele", "toda", "tarde", "talvez", "tanto", "tarefa", "terra",
}


def _grafias(palavra: str) -> list[str]:
    """As grafias do nome, uma a uma, para medir semelhanca."""
    corpo = _VARIANTES.get(palavra.lower())
    if corpo is None:
        return [palavra.lower()]
    return [g for g in corpo.split("|") if g]


def _distancia(a: str, b: str) -> int:
    """Quantas edicoes separam duas palavras."""
    if abs(len(a) - len(b)) > 3:
        return 99
    anterior = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        atual = [i]
        for j, cb in enumerate(b, 1):
            atual.append(min(anterior[j] + 1, atual[j - 1] + 1,
                             anterior[j - 1] + (ca != cb)))
        anterior = atual
    return anterior[-1]


def _regex_do_nome(palavra: str) -> re.Pattern:
    """Monta o filtro da conferencia para o nome que este modelo detecta."""
    corpo = _VARIANTES.get(palavra.lower())
    if corpo is None:
        # nome sem lista propria: aceita a grafia dele e pouco mais
        corpo = re.escape(palavra.lower())
    return re.compile(rf"\b({corpo})\b")


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


def caminho_modelo(nome: str) -> Path:
    """Aceita um caminho direto ou um nome dentro de assets/wakewords/."""
    direto = Path(nome).expanduser()
    if direto.suffix == ".joblib" and direto.is_file():
        return direto
    pasta = Path(__file__).resolve().parent.parent.parent / "assets" / "wakewords"
    candidato = pasta / f"{Path(nome).stem}.joblib"
    if candidato.is_file():
        return candidato
    raise FileNotFoundError(
        f"modelo {nome!r} nao encontrado em {pasta}.\n"
        "Treine o seu:  python treinar_wake/treinar_local.py"
    )


class VigiaProprio:
    """Escuta o fluxo do microfone esperando ouvir o nome dele."""

    def __init__(self) -> None:
        import joblib
        import openwakeword
        from openwakeword.utils import AudioFeatures

        pacote = joblib.load(caminho_modelo(config.WAKE_MODELO))
        self._modelo = pacote["modelo"]
        self.palavra = pacote.get("palavra", "orion")
        self._aceita = _regex_do_nome(self.palavra)
        self._grafias = _grafias(self.palavra)

        if config.WAKE_LIMIAR > 0:
            self.limiar = config.WAKE_LIMIAR
        elif config.WAKE_CONFERIR:
            # Com o Whisper conferindo cada candidato, esta etapa nao precisa
            # ter razao -- precisa NAO PERDER voce. Errar para mais custa 410 ms
            # de conferencia; errar para menos custa voce falar e nada acontecer,
            # que e o unico erro que estraga o assistente. Por isso, quando ha
            # segunda etapa, o limiar cai bem abaixo do que o treino sugeriu.
            self.limiar = config.WAKE_LIMIAR_CONFERIDO
        else:
            self.limiar = pacote.get("limiar_sugerido", 0.9)
        self._quadros = pacote.get("quadros", 16)

        base = Path(openwakeword.__file__).parent / "resources" / "models"
        self._features = AudioFeatures(
            melspec_model_path=str(base / "melspectrogram.onnx"),
            embedding_model_path=str(base / "embedding_model.onnx"),
            inference_framework="onnx",
        )

        # Os ultimos 2 segundos de audio cru, para a etapa 2 conferir.
        self._memoria = collections.deque(
            maxlen=int(2.0 * config.TAXA_AMOSTRAGEM / config.BLOCO_AUDIO) + 2)
        self._seguidos = 0
        self._proximo_permitido = 0.0
        self.ultima_nota = 0.0

        log.info("vigia proprio pronto (%s, limiar %.2f, %d quadros seguidos%s)",
                 self.palavra, self.limiar, config.WAKE_SEGUIDOS,
                 ", conferido pelo Whisper" if config.WAKE_CONFERIR else "")

    # --------------------------------------------------------------- etapa 1
    def _nota(self) -> float:
        vetor = self._features.get_features(self._quadros).reshape(1, -1)
        return float(self._modelo.predict_proba(vetor)[0, 1])

    # --------------------------------------------------------------- etapa 2
    def _confere(self) -> bool:
        """Transcreve os ultimos 2 s e ve se o nome esta mesmo la."""
        from . import transcricao

        audio = np.concatenate(list(self._memoria)) if self._memoria else None
        if audio is None or audio.size < config.TAXA_AMOSTRAGEM // 2:
            return True  # sem material para conferir: aceita e segue
        try:
            texto = transcricao.transcrever_rapido(audio)
        except Exception:  # noqa: BLE001 -- a conferencia nunca pode barrar tudo
            log.debug("conferencia falhou; aceitando o disparo", exc_info=True)
            return True
        if not texto:
            log.info("descartado: nao transcreveu nada")
            return False
        limpo = _sem_acento(texto)
        if self._aceita.search(limpo):
            log.info("conferencia passou: %r", texto[:60])
            return True
        # A grafia exata falhou. O modelo "tiny" e ruim de nome proprio e
        # escreve o nome de um jeito que nao esta em lista nenhuma -- foi o
        # que aconteceu com 'Te-lo!' aqui. Entao vale tambem por semelhanca:
        # duas edicoes de distancia de alguma grafia conhecida.
        for palavra in re.findall(r"[a-z]+", limpo)[:3]:
            if palavra in _PARECIDAS_PROIBIDAS:
                continue
            if min(_distancia(palavra, g) for g in self._grafias) <= 2:
                log.info("conferencia passou por semelhanca: %r", texto[:60])
                return True
        log.info("conferencia reprovou: %r", texto[:60])
        return False

    # ----------------------------------------------------------------- vida
    def reiniciar(self) -> None:
        self._seguidos = 0
        self._memoria.clear()
        try:
            self._features.reset()
        except Exception:  # noqa: BLE001
            pass
        self._proximo_permitido = time.time() + config.WAKE_DESCANSO

    def ouviu(self, bloco: np.ndarray) -> bool:
        """Recebe um bloco float32 do microfone. True = ele foi chamado."""
        self._memoria.append(bloco)
        pcm = np.clip(bloco * 32767.0, -32768, 32767).astype(np.int16)
        self._features(pcm)  # alimenta o buffer de embeddings

        if time.time() < self._proximo_permitido:
            return False

        self.ultima_nota = self._nota()
        if self.ultima_nota < self.limiar:
            self._seguidos = 0
            return False

        self._seguidos += 1
        if self._seguidos < config.WAKE_SEGUIDOS:
            return False

        log.info("candidato a chamado (confianca %.2f)", self.ultima_nota)
        # Certeza alta na etapa 1 dispensa a etapa 2. Sem isto, o verificador
        # vetava chamados de confianca 0.99 porque escreveu o nome errado --
        # e ai voce fala e nada acontece, que e o unico erro que nao da para
        # conviver. Errar para mais custa um "oi?" a toa.
        if self.ultima_nota >= config.WAKE_CONFIANCA_DIRETA:
            log.info("aceito direto: confianca acima de %.2f",
                     config.WAKE_CONFIANCA_DIRETA)
            self.reiniciar()
            return True
        if config.WAKE_CONFERIR and not self._confere():
            self.reiniciar()
            return False
        self.reiniciar()
        return True
