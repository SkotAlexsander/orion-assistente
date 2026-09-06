"""Grava voce dizendo "Orion", para entrar no treino do wake word.

Por que isso importa: o treino sintetico gera milhares de vozes que nao sao a
sua. Um modelo pessoal, usado por UMA pessoa, fica bem melhor quando algumas
centenas de amostras reais sao dessa pessoa, no microfone dela, na sala dela.
Sao 3 minutos aqui que economizam falso negativo pelo resto do uso.

    .venv\\Scripts\\python.exe treinar_wake\\1_gravar.py
    .venv\\Scripts\\python.exe treinar_wake\\1_gravar.py --quantas 80

As gravacoes saem em treinar_wake/amostras/ como WAV 16 kHz mono, que e
exatamente o formato que o openWakeWord espera.
"""
from __future__ import annotations

import argparse
import collections
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from orion import config  # noqa: E402
from orion.audio.ouvido import Ouvido, rms  # noqa: E402

PASTA = Path(__file__).resolve().parent / "amostras"
TAXA = config.TAXA_AMOSTRAGEM

# Variar as condicoes e o que ensina o modelo a nao depender de um jeito unico
# de falar. Sem isso ele so reconhece "Orion" dito exatamente como no treino.
JEITOS = [
    "normal, como voce falaria no dia a dia",
    "um pouco mais rapido",
    "mais devagar, separando as silabas",
    "mais baixo, quase sussurrando",
    "mais alto, como se estivesse do outro lado da sala",
    "virado de lado, sem olhar para o microfone",
    "com a entonacao de quem esta chamando alguem",
    "meio sem vontade, arrastado",
]

# Sobra antes e depois da fala. O openWakeWord olha uma janela; cortar rente
# demais faz o modelo aprender a depender do silencio, e ai ele falha ao vivo.
PRE_ROLL = 0.35
POS_ROLL = 0.45
LIMITE = 2.2  # nenhuma amostra passa disso


def salvar(audio: np.ndarray, destino: Path) -> None:
    pcm = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
    with wave.open(str(destino), "wb") as arq:
        arq.setnchannels(1)
        arq.setsampwidth(2)
        arq.setframerate(TAXA)
        arq.writeframes(pcm.tobytes())


def gravar_uma(ouvido: Ouvido, limiar: float) -> np.ndarray | None:
    """Espera voce falar, grava com sobra dos dois lados e devolve o trecho."""
    blocos_pre = int(PRE_ROLL * TAXA / config.BLOCO_AUDIO)
    pre = collections.deque(maxlen=blocos_pre)
    ouvido.limpar()

    limite_espera = time.time() + 6.0
    for bloco in ouvido.blocos(timeout=0.5):
        if rms(bloco) >= limiar:
            break
        pre.append(bloco)
        if time.time() > limite_espera:
            return None
    else:
        return None

    pedacos = list(pre) + [bloco]
    silencio_desde: float | None = None
    fim_duro = time.time() + LIMITE
    for bloco in ouvido.blocos(timeout=0.5):
        pedacos.append(bloco)
        agora = time.time()
        if rms(bloco) < limiar:
            silencio_desde = silencio_desde or agora
            if agora - silencio_desde >= POS_ROLL:
                break
        else:
            silencio_desde = None
        if agora > fim_duro:
            break
    return np.concatenate(pedacos)


def principal() -> None:
    ap = argparse.ArgumentParser(description="grava amostras de 'Orion'")
    ap.add_argument("--quantas", type=int, default=60)
    ap.add_argument("--palavra", default="Orion")
    args = ap.parse_args()

    PASTA.mkdir(parents=True, exist_ok=True)
    ja_tem = len(list(PASTA.glob("*.wav")))

    print(f"\n  Vou gravar {args.quantas} amostras de \"{args.palavra}\".")
    if ja_tem:
        print(f"  (ja existem {ja_tem} na pasta; estas serao somadas)")
    print("  Fale so a palavra, sem frase em volta. Ctrl+C para parar.\n")

    ouvido = Ouvido()
    ouvido.abrir()
    # um pouco acima do limiar de conversa: aqui queremos a palavra, nao ruido
    limiar = max(config.LIMIAR_VOZ, 0.015)
    salvas = 0
    try:
        time.sleep(0.8)
        for n in range(1, args.quantas + 1):
            jeito = JEITOS[(n - 1) % len(JEITOS)]
            print(f"  [{n:3d}/{args.quantas}]  diga \"{args.palavra}\"  -- {jeito}")
            audio = gravar_uma(ouvido, limiar)
            if audio is None:
                print("            (nao ouvi nada, pulando)")
                continue
            duracao = len(audio) / TAXA
            if duracao < 0.4:
                print(f"            (curto demais: {duracao:.2f}s, pulando)")
                continue
            destino = PASTA / f"{args.palavra.lower()}_{ja_tem + salvas + 1:04d}.wav"
            salvar(audio, destino)
            salvas += 1
            print(f"            ok, {duracao:.2f}s -> {destino.name}")
            time.sleep(0.35)
    except KeyboardInterrupt:
        print("\n  parado por voce.")
    finally:
        ouvido.fechar()

    total = len(list(PASTA.glob("*.wav")))
    print(f"\n  {salvas} gravadas agora, {total} no total em {PASTA}")
    if total < 30:
        print("  Menos de 30 e pouco. Rode de novo para somar mais.")
    else:
        print("  Bom. Proximo passo: treinar_wake/LEIA-ME.md")
    print()


if __name__ == "__main__":
    principal()
