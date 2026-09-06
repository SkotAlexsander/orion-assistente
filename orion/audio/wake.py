"""Detector da palavra de despertar ("hey jarvis"), 100% offline.

O openWakeWord roda um modelinho ONNX sobre janelas de 80 ms. Custa pouco:
uns 2-4% de um nucleo, o que da para deixar ligado o dia inteiro.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

import numpy as np

from .. import config

log = logging.getLogger("orion.wake")


def _caminho_modelo(nome: str) -> str:
    """Resolve o modelo de wake word.

    Aceita tres formas, nesta ordem:
      1. caminho absoluto para um .onnx seu  (modelo treinado para "Orion")
      2. um .onnx dentro de assets/wakewords/ do projeto
      3. o nome de um dos modelos que vem de fabrica no openWakeWord
         (hey_jarvis, alexa, hey_mycroft, hey_rhasspy)
    """
    import openwakeword

    # 1. caminho que voce passou direto
    direto = Path(nome).expanduser()
    if direto.suffix == ".onnx" and direto.is_file():
        return str(direto)

    # 2. modelo proprio guardado no projeto
    proprios = Path(__file__).resolve().parent.parent.parent / "assets" / "wakewords"
    achados = sorted(proprios.glob(f"{Path(nome).stem}*.onnx"))
    if achados:
        return str(achados[0])

    # 3. os que vem junto com a biblioteca (versionados: hey_jarvis_v0.1.onnx)
    fabrica = Path(openwakeword.__file__).parent / "resources" / "models"
    achados = sorted(fabrica.glob(f"{nome}*.onnx"))
    if achados:
        return str(achados[0])

    raise FileNotFoundError(
        f"modelo de wake word {nome!r} nao encontrado.\n"
        f"  procurei em: {direto}\n"
        f"               {proprios}\n"
        f"               {fabrica}\n"
        "Se faltam os de fabrica, rode:\n"
        '  python -c "import openwakeword.utils as u; u.download_models()"'
    )


class Vigia:
    """Escuta o fluxo do microfone esperando ouvir o nome dele."""

    def __init__(self) -> None:
        from openwakeword.model import Model

        caminho = _caminho_modelo(config.WAKE_MODELO)
        self._modelo = Model(wakeword_models=[caminho], inference_framework="onnx")
        self._chave = Path(caminho).stem  # ex: hey_jarvis_v0.1
        self._proximo_permitido = 0.0
        log.info("vigia pronto (%s, limiar %.2f)", self._chave,
         config.WAKE_LIMIAR or 0.5)

    def reiniciar(self) -> None:
        """Zera o historico interno. Chamar depois de atender um comando,
        senao o eco do proprio disparo pode disparar de novo."""
        try:
            self._modelo.reset()
        except Exception:  # noqa: BLE001 -- versoes antigas nao tem reset()
            pass
        self._proximo_permitido = time.time() + config.WAKE_DESCANSO

    def ouviu(self, bloco: np.ndarray) -> bool:
        """Recebe um bloco float32 do microfone. True = ele foi chamado."""
        if time.time() < self._proximo_permitido:
            return False
        pcm = np.clip(bloco * 32767.0, -32768, 32767).astype(np.int16)
        notas = self._modelo.predict(pcm)
        nota = max(notas.values()) if notas else 0.0
        if nota >= (config.WAKE_LIMIAR or 0.5):
            log.info("chamado (confianca %.2f)", nota)
            self.reiniciar()
            return True
        return False
