"""Testa o wake word ao vivo, sem abrir o Orion inteiro.

Mostra a nota do classificador em tempo real e avisa a cada disparo. Serve
para duas coisas:

  1. Ver se ele te reconhece. Fale "Orion" umas dez vezes, de longe, de perto,
     virado de lado. Se ele perder muitas, o limiar esta alto demais.

  2. Medir o falso positivo NO SEU AMBIENTE, que e o unico numero que importa.
     Deixe rodando com voce conversando, ou com um video tocando, e veja
     quantos disparos aparecem por minuto sem voce chamar.

    python treinar_wake/testar.py
    python treinar_wake/testar.py --limiar 0.8 --sem-conferir
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from orion import config  # noqa: E402


def principal() -> None:
    ap = argparse.ArgumentParser(description="testa o wake word ao vivo")
    ap.add_argument("--limiar", type=float, default=None)
    ap.add_argument("--seguidos", type=int, default=None)
    ap.add_argument("--segundos", type=float, default=0,
                    help="encerra sozinho depois deste tempo (0 = ate o Ctrl+C)")
    ap.add_argument("--sem-conferir", action="store_true",
                    help="pula a checagem do Whisper (mostra o erro cru)")
    args = ap.parse_args()

    if args.limiar is not None:
        config.WAKE_LIMIAR = args.limiar
    if args.seguidos is not None:
        config.WAKE_SEGUIDOS = args.seguidos
    if args.sem_conferir:
        config.WAKE_CONFERIR = False

    import logging

    logging.basicConfig(level=logging.INFO, format="  %(name)-14s %(message)s")

    from orion.audio.ouvido import Ouvido
    from orion.audio.wake_proprio import VigiaProprio

    print(f"\n  Detector: {config.WAKE_MODELO}")
    print(f"  Limiar {config.WAKE_LIMIAR} | {config.WAKE_SEGUIDOS} quadros seguidos"
          f" | conferencia {'ligada' if config.WAKE_CONFERIR else 'DESLIGADA'}")
    print("\n  Fale \"Orion\". Ctrl+C encerra e mostra o resumo.\n")

    vigia = VigiaProprio()
    ouvido = Ouvido()
    ouvido.abrir()

    inicio = time.time()
    disparos: list[float] = []
    pico = 0.0
    ultimo_desenho = 0.0
    try:
        for bloco in ouvido.blocos(timeout=1.0):
            chamou = vigia.ouviu(bloco)
            pico = max(pico, vigia.ultima_nota)
            agora = time.time()

            if chamou:
                disparos.append(agora)
                print(f"\n  >>> CHAMOU  ({agora - inicio:5.1f}s, "
                      f"confianca {vigia.ultima_nota:.2f})\n")
                pico = 0.0
                continue

            if args.segundos and agora - inicio >= args.segundos:
                break

            if agora - ultimo_desenho > 0.25:
                ultimo_desenho = agora
                barra = "#" * int(vigia.ultima_nota * 40)
                print(f"  {vigia.ultima_nota:5.2f} |{barra:<40}|", end="\r")
    except KeyboardInterrupt:
        pass
    finally:
        ouvido.fechar()

    minutos = (time.time() - inicio) / 60
    print(f"\n\n  {len(disparos)} disparos em {minutos:.1f} minutos"
          f"  ({len(disparos)/max(minutos, 0.01):.1f} por minuto)")
    print("\n  Se voce nao chamou nenhuma vez, esse numero e a taxa de falso")
    print("  positivo do SEU ambiente. Acima de 1 por minuto, suba o limiar.")
    print("  Se voce chamou e ele nao pegou, baixe o limiar ou os quadros.\n")


if __name__ == "__main__":
    principal()
