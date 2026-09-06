"""O gravador termina quando VOCE para de falar -- e nao quando o barulho para.

Este teste existe porque a versao anterior decidia por volume, e por volume os
dois erros sao invisiveis no codigo e obvios no uso:

    voce fala baixo   -> ele te corta no meio da frase
    tem ventilador    -> ele grava vinte segundos de nada e manda pro Whisper

Aqui a fila do microfone e alimentada a mao com audio de verdade, entao da
para medir exatamente onde ele corta -- coisa que falando ao microfone e so
impressao.

    .venv/Scripts/python.exe teste_escuta.py
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from orion import config  # noqa: E402
from orion.audio.ouvido import Ouvido  # noqa: E402

TAXA = config.TAXA_AMOSTRAGEM
BLOCO = config.BLOCO_AUDIO
FALA = Path(".cache/audicao/1-thalita-calma.mp3")


def carregar_fala() -> np.ndarray:
    import soundfile as sf
    from scipy.signal import resample_poly

    dados, taxa = sf.read(str(FALA), dtype="float32")
    if dados.ndim > 1:
        dados = dados.mean(axis=1)
    audio = resample_poly(dados, TAXA, taxa).astype(np.float32)
    return audio[:int(4.0 * TAXA)]      # 4 segundos bastam


def silencio(segundos: float, nivel: float) -> np.ndarray:
    return (np.random.randn(int(segundos * TAXA)) * nivel).astype(np.float32)


def alimentar(ouvido: Ouvido, sinal: np.ndarray) -> threading.Thread:
    """Empurra o sinal para a fila como o microfone faria: aos poucos.

    Encher a fila de uma vez nao serve. O gravador comeca limpando o que
    estiver acumulado -- e faz certo, porque audio velho nao tem relacao com o
    pedido de agora -- entao um teste que pre-enche a fila mede o vazio.

    Alimentar em blocos, por uma thread, e o unico jeito de exercitar o
    caminho de verdade. O intervalo e menor que os 80 ms reais so para o teste
    nao levar um minuto: o silencio que encerra e contado em AUDIO, entao o
    resultado nao muda com a velocidade da alimentacao.
    """
    def bombear() -> None:
        for i in range(0, len(sinal) - BLOCO, BLOCO):
            ouvido._fila.put(sinal[i:i + BLOCO])
            time.sleep(0.004)

    t = threading.Thread(target=bombear, daemon=True)
    t.start()
    return t


def gravar(sinal: np.ndarray, aproveitar: bool = False) -> np.ndarray | None:
    # Sem dormir antes de gravar. Dormindo, a thread alimentadora empurra
    # quase um segundo de áudio, e o gravador começa jogando fora o que
    # estiver acumulado -- o que é certo em produção, onde a fila só tem
    # áudio velho, mas aqui comia o começo da fala e a medição variava a cada
    # execução. O blocos() já espera até 0,5 s pelo primeiro bloco.
    ouvido = Ouvido()
    alimentar(ouvido, sinal)
    return ouvido.gravar_fala(aproveitar_fila=aproveitar)


def segundos(audio: np.ndarray | None) -> float:
    return 0.0 if audio is None else len(audio) / TAXA


def main() -> int:
    if not FALA.exists():
        print(f"  falta o audio de teste: {FALA}")
        print("  gere com:  python -m orion --voz-dela")
        return 2

    fala = carregar_fala()
    dur_fala = len(fala) / TAXA
    print(f"\n  fala de referencia: {dur_fala:.1f}s\n")
    falhas = 0

    def conferir(rotulo: str, ok: bool, detalhe: str) -> None:
        nonlocal falhas
        print(f"  {'ok  ' if ok else 'FALHA'}  {rotulo:<42} {detalhe}")
        if not ok:
            falhas += 1

    # ------------------------------------------------------------------ 1
    # Fala normal com silencio antes e depois. O corte deve cair logo depois
    # da fala -- nao no meio dela, nem la na frente.
    sinal = np.concatenate([silencio(1.0, 0.002), fala, silencio(3.0, 0.002)])
    saida = gravar(sinal)
    d = segundos(saida)
    # A margem e frouxa de proposito. O que este teste precisa provar e que a
    # fala inteira saiu e que a gravacao terminou logo depois -- nao um numero
    # exato: onde o VAD percebe o inicio depende de alguns milissegundos, e um
    # teste preso a 0,1 s falha por escalonamento e nao por defeito.
    conferir("fala normal, corta logo depois dela",
             dur_fala * 0.90 <= d <= dur_fala + 1.8,
             f"{d:.1f}s de {dur_fala:.1f}s")

    # ------------------------------------------------------------------ 2
    # Falando baixo: RMS abaixo do LIMIAR_VOZ. Por volume isto era silencio.
    baixa = fala * 0.05
    rms_baixa = float(np.sqrt(np.mean(baixa ** 2)))
    sinal = np.concatenate([silencio(1.0, 0.0005), baixa, silencio(3.0, 0.0005)])
    saida = gravar(sinal)
    d = segundos(saida)
    conferir("fala baixa ainda e ouvida", d >= dur_fala * 0.8,
             f"RMS {rms_baixa:.4f} (limiar {config.LIMIAR_VOZ}) -> {d:.1f}s")

    # ------------------------------------------------------------------ 3
    # Ruido alto e SO ruido: nao pode virar gravacao.
    sinal = silencio(6.0, 0.15)
    rms_ruido = float(np.sqrt(np.mean(sinal ** 2)))
    saida = gravar(sinal)
    conferir("ruido alto sozinho nao vira gravacao", saida is None,
             f"RMS {rms_ruido:.4f} -> "
             + ("nada, certo" if saida is None else f"{segundos(saida):.1f}s"))

    # ------------------------------------------------------------------ 4
    # Fala com ruido por cima: tem de sair a fala, e tem de terminar.
    ruidosa = fala + (np.random.randn(len(fala)) * 0.04).astype(np.float32)
    sinal = np.concatenate([silencio(1.0, 0.04), ruidosa, silencio(3.0, 0.04)])
    saida = gravar(sinal)
    d = segundos(saida)
    conferir("fala com ruido por cima termina",
             dur_fala * 0.8 <= d <= dur_fala + 2.5, f"{d:.1f}s")

    # ------------------------------------------------------------------ 5
    # Pausa curta no meio da frase nao pode encerrar: 0,5 s de silencio e
    # gente pensando, nao gente que acabou de falar.
    metade = len(fala) // 2
    com_pausa = np.concatenate([fala[:metade], silencio(0.5, 0.001), fala[metade:]])
    sinal = np.concatenate([silencio(1.0, 0.001), com_pausa, silencio(3.0, 0.001)])
    saida = gravar(sinal)
    d = segundos(saida)
    conferir("pausa de 0,5 s no meio nao encerra", d >= dur_fala + 0.4,
             f"{d:.1f}s (a frase inteira com pausa da {dur_fala + 0.5:.1f}s)")

    # ------------------------------------------------------------------ 6
    # O que ja estava na fila quando o chamado veio nao pode ser jogado fora:
    # e ali que mora o "abre o Discord" dito junto com o nome.
    # Nada de dormir esperando a thread chegar num ponto: isso passa ou falha
    # conforme o escalonador do dia. O primeiro segundo entra na fila AGORA,
    # que e exatamente o estado real quando o vigia acabou de ouvir o nome, e
    # o resto chega depois.
    ouvido = Ouvido()
    ja_na_fila, resto = fala[:TAXA], fala[TAXA:]
    for i in range(0, len(ja_na_fila) - BLOCO, BLOCO):
        ouvido._fila.put(ja_na_fila[i:i + BLOCO])
    alimentar(ouvido, np.concatenate([resto, silencio(3.0, 0.002)]))
    saida = ouvido.gravar_fala(aproveitar_fila=True)
    d = segundos(saida)
    conferir("audio ja na fila entra na gravacao", d >= dur_fala * 0.8,
             f"{d:.1f}s de {dur_fala:.1f}s")

    print(f"\n  {'tudo passou' if not falhas else str(falhas) + ' falha(s)'}\n")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
