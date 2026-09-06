"""Mede a partir de que volume o Orion para de te ouvir.

Pega clipes reais de "Orion", atenua ate os niveis de quem fala baixo, e
passa pelo detector -- com e sem o controle automatico de ganho. O numero que
sai daqui e a resposta para "preciso gritar?".

    .venv\\Scripts\\python.exe treinar_wake\\teste_voz_baixa.py
"""
from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from orion import config  # noqa: E402
from orion.audio.ouvido import ControleDeGanho  # noqa: E402

AQUI = Path(__file__).resolve().parent
BLOCO = config.BLOCO_AUDIO

# Picos tipicos, do grito ao sussurro. O 0,02 e mais ou menos o que chega de
# quem fala baixo a um metro de uma webcam.
NIVEIS = [0.60, 0.30, 0.15, 0.08, 0.04, 0.02, 0.01]


def ler(caminho: Path) -> np.ndarray | None:
    with wave.open(str(caminho), "rb") as arq:
        if arq.getframerate() != 16000:
            return None
        bruto = arq.readframes(arq.getnframes())
    return np.frombuffer(bruto, dtype=np.int16).astype(np.float32) / 32768.0


def detecta(vigia, audio: np.ndarray, com_ganho: bool) -> tuple[bool, float]:
    """Roda o clipe pelo detector, bloco a bloco, como aconteceria ao vivo."""
    vigia.reiniciar()
    vigia._proximo_permitido = 0.0        # sem descanso: e um teste
    ganho = ControleDeGanho(alvo=config.GANHO_ALVO, ganho_maximo=config.GANHO_MAXIMO)

    # 0,7 s de silencio antes, para o estimador de ruido se assentar
    entrada = np.concatenate([np.zeros(11200, dtype=np.float32), audio,
                              np.zeros(4800, dtype=np.float32)])
    melhor = 0.0
    pegou = False
    for i in range(0, len(entrada) - BLOCO, BLOCO):
        bloco = entrada[i:i + BLOCO]
        if com_ganho:
            bloco = ganho.aplicar(bloco)
        if vigia.ouviu(bloco):
            pegou = True
        melhor = max(melhor, vigia.ultima_nota)
    return pegou, melhor


def principal() -> None:
    pasta = AQUI / "dados" / "positivas"
    arquivos = sorted(pasta.glob("*.wav"))[::17][:12]   # uma amostra variada
    if not arquivos:
        print("\n  Sem amostras. Rode antes: python treinar_wake/gerar_vozes.py\n")
        return

    from orion.audio.wake_proprio import VigiaProprio

    config.WAKE_CONFERIR = False    # aqui interessa so a etapa 1
    vigia = VigiaProprio()

    clipes = [c for c in (ler(a) for a in arquivos) if c is not None]
    print(f"\n  {len(clipes)} clipes de \"Orion\", em varios volumes.")
    print(f"  Limiar do detector: {vigia.limiar}   "
          f"({config.WAKE_SEGUIDOS} quadros seguidos)\n")
    print("   pico    sem ganho automatico    com ganho automatico")
    print("           pegou    nota           pegou    nota")

    for pico in NIVEIS:
        linha = {"sem": [0, 0.0], "com": [0, 0.0]}
        for clipe in clipes:
            atual = np.abs(clipe).max()
            if atual < 1e-6:
                continue
            baixo = (clipe / atual * pico).astype(np.float32)
            for chave, usar_ganho in (("sem", False), ("com", True)):
                pegou, nota = detecta(vigia, baixo, usar_ganho)
                linha[chave][0] += int(pegou)
                linha[chave][1] += nota
        n = len(clipes)
        s_pegou, s_nota = linha["sem"][0] / n, linha["sem"][1] / n
        c_pegou, c_nota = linha["com"][0] / n, linha["com"][1] / n
        marca = "   <-- fala baixa" if pico <= 0.04 else ""
        print(f"   {pico:.2f}    {s_pegou*100:5.0f}%   {s_nota:.2f}"
              f"           {c_pegou*100:5.0f}%   {c_nota:.2f}{marca}")

    print("\n  'pico' e o volume do sinal que chega do microfone.")
    print("  0,60 e falar alto/perto; 0,02 e falar baixo a um metro.\n")


if __name__ == "__main__":
    principal()
