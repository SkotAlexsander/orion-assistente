"""Voz -> texto com o faster-whisper, rodando na CPU.

O modelo e carregado uma unica vez e fica na memoria (o "small" ocupa ~250 MB
em int8). A primeira transcricao demora mais porque o modelo desce da internet;
da segunda em diante fica em ~1-2 s para uma frase curta.
"""
from __future__ import annotations

import logging
import threading

import numpy as np

from .. import config
from . import correcao

log = logging.getLogger("orion.transcricao")

_modelo = None
_trava = threading.Lock()


def carregar():
    """Carrega o Whisper. Pode ser chamado no aquecimento, em segundo plano."""
    global _modelo
    with _trava:
        if _modelo is not None:
            return _modelo
        from faster_whisper import WhisperModel

        log.info("carregando whisper %s (%s)...", config.WHISPER_MODELO, config.WHISPER_PRECISAO)
        _modelo = WhisperModel(
            config.WHISPER_MODELO,
            device="cpu",
            compute_type=config.WHISPER_PRECISAO,
            cpu_threads=max(2, (threading.active_count() and 4)),
        )
        log.info("whisper pronto")
        return _modelo


_rapido = None
_trava_rapido = threading.Lock()


def carregar_rapido():
    """O modelo "tiny", usado so para conferir o wake word.

    Vale ter um segundo modelo carregado (uns 75 MB) em vez de usar o grande:
    a conferencia roda em ate 2 segundos de audio e precisa devolver rapido,
    enquanto o modelo principal existe para entender o pedido inteiro.
    """
    global _rapido
    with _trava_rapido:
        if _rapido is not None:
            return _rapido
        from faster_whisper import WhisperModel

        log.info("carregando whisper tiny (conferencia do wake word)...")
        _rapido = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=2)
        return _rapido


def transcrever_rapido(audio: np.ndarray) -> str:
    """Transcricao curta e barata, para confirmar que o nome foi mesmo dito.

    O `initial_prompt` aqui nao e enfeite. O modelo "tiny" e ruim de nome
    proprio, e medido com o nome sintetizado em tres vozes:

        sem prompt   'Deimos.'   'Te ir ver.'   'Taylor'
        com prompt   'Deimos.'   'Taylor.'      'Taylor.'

    Conserta um caso de tres. Nao resolve sozinho -- por isso o vigia tambem
    aceita por confianca alta e por semelhanca -- mas e de graca.
    """
    modelo = carregar_rapido()
    segmentos, _ = modelo.transcribe(
        audio,
        language=config.WHISPER_IDIOMA,
        beam_size=1,
        without_timestamps=True,
        vad_filter=False,      # o trecho ja e curto; o VAD so tiraria contexto
        condition_on_previous_text=False,
        initial_prompt=f"Chamei a minha assistente pelo nome. "
                       f"O nome dela e {config.NOME}.",
    )
    return " ".join(s.text.strip() for s in segmentos).strip()


def transcrever(audio: np.ndarray) -> str:
    """Recebe float32 mono a 16 kHz e devolve o texto, ja limpo."""
    modelo = carregar()
    segmentos, info = modelo.transcribe(
        audio,
        language=config.WHISPER_IDIOMA,
        beam_size=1,              # ganancioso: comando curto nao precisa de mais
        vad_filter=True,          # corta silencio nas pontas
        vad_parameters={"min_silence_duration_ms": 400},
        condition_on_previous_text=False,  # sem isso ele inventa continuacao
        # Enviesa para o vocabulario que voce usa. Medido: sem isto o "small"
        # transcreve "Taylor abre o Discord" como "Tem morabrio de escorde".
        initial_prompt=config.WHISPER_CONTEXTO or None,
    )
    texto = " ".join(s.text.strip() for s in segmentos).strip()
    # Conserta o que o modelo quase acertou, usando o vocabulario que voce usa
    # de verdade. Sem isto, "Discord" vira "escorde" e o pedido se perde.
    texto = correcao.corrigir(texto)
    log.info("transcrito (%.0f%% de confianca no idioma): %s",
             info.language_probability * 100, texto)
    return texto
