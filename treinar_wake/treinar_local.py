"""Treina o detector de "Orion" aqui mesmo, sem GPU e sem Colab.

A ideia que torna isso possivel: nao precisamos treinar uma rede do zero. O
openWakeWord ja tem dois modelos ONNX prontos que transformam audio em
"embeddings" -- 16 quadros de 96 numeros para cada 2 segundos. Esses modelos
foram treinados pelo Google em muita fala; o que sobra para nos e um
classificador pequeno em cima disso, e isso um notebook faz em segundos.

O que faz ou quebra a qualidade nao e o classificador, e a AUGMENTACAO. Cada
clipe sintetizado vira varias versoes com ruido, reverberacao, ganho e -- a
mais importante -- deslocamento no tempo. Sem o deslocamento o modelo aprende
"a palavra comeca no instante zero", e ao vivo, quando ela chega em qualquer
lugar da janela, ele nao reconhece nada.

    python treinar_wake/treinar_local.py
    python treinar_wake/treinar_local.py --variacoes 14
"""
from __future__ import annotations

import argparse
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

AQUI = Path(__file__).resolve().parent
DADOS = AQUI / "dados"
MINHAS = AQUI / "amostras"          # as gravacoes da sua propria voz
SAIDA = AQUI.parent / "assets" / "wakewords"

TAXA = 16000
JANELA = 2 * TAXA                   # 2,0 s -> exatamente (16, 96) de embedding
SEMENTE = 20260905


def ler_wav(caminho: Path) -> np.ndarray | None:
    try:
        with wave.open(str(caminho), "rb") as arq:
            if arq.getframerate() != TAXA or arq.getnchannels() != 1:
                return None
            bruto = arq.readframes(arq.getnframes())
    except Exception:  # noqa: BLE001
        return None
    audio = np.frombuffer(bruto, dtype=np.int16).astype(np.float32) / 32768.0
    return audio if audio.size >= 1600 else None


# ------------------------------------------------------------- augmentacao
def _reverb(audio: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Reverberacao barata: uma cauda exponencial com reflexoes esparsas.

    Nao e um impulso de sala medido como o do dataset do MIT, mas cumpre o
    papel -- ensinar o modelo que a palavra chega com cauda, e nao seca como
    sai do sintetizador.
    """
    duracao = rng.uniform(0.05, 0.30)
    n = int(duracao * TAXA)
    impulso = np.zeros(n, dtype=np.float32)
    impulso[0] = 1.0
    quantas = rng.integers(4, 14)
    posicoes = rng.integers(1, n, size=quantas)
    decaimento = np.exp(-3.0 * posicoes / n)
    impulso[posicoes] = decaimento * rng.uniform(0.1, 0.5, size=quantas)
    saida = np.convolve(audio, impulso, mode="full")[:len(audio)]
    pico = np.abs(saida).max()
    return saida / pico * np.abs(audio).max() if pico > 0 else audio


def _ruido(n: int, rng: np.random.Generator) -> np.ndarray:
    """Branco ou rosa. O rosa parece mais com ar-condicionado e ventilador."""
    branco = rng.standard_normal(n).astype(np.float32)
    if rng.random() < 0.5:
        return branco
    espectro = np.fft.rfft(branco)
    freq = np.arange(1, espectro.size + 1, dtype=np.float32)
    return np.fft.irfft(espectro / np.sqrt(freq), n=n).astype(np.float32)


def variar(audio: np.ndarray, rng: np.random.Generator,
           fundos: list[np.ndarray]) -> np.ndarray:
    """Uma versao possivel deste clipe, do jeito que ele chegaria ao microfone."""
    som = audio.copy()

    if rng.random() < 0.55:
        som = _reverb(som, rng)

    # velocidade: 0,9x a 1,1x, sem mexer no tom (reamostragem simples)
    if rng.random() < 0.4:
        fator = rng.uniform(0.9, 1.1)
        novo_n = max(1600, int(len(som) / fator))
        som = np.interp(np.linspace(0, len(som) - 1, novo_n),
                        np.arange(len(som)), som).astype(np.float32)

    som = som[:JANELA]
    tela = np.zeros(JANELA, dtype=np.float32)
    # O DESLOCAMENTO: a palavra cai em qualquer ponto da janela. Sem isto o
    # modelo so reconhece a palavra que comeca no instante zero.
    folga = JANELA - len(som)
    inicio = int(rng.integers(0, folga + 1)) if folga > 0 else 0
    tela[inicio:inicio + len(som)] = som

    pico = np.abs(tela).max()
    if pico > 0:
        tela *= rng.uniform(0.25, 0.95) / pico     # distancia do microfone

    if fundos and rng.random() < 0.6:
        # fala de fundo (TV, outra pessoa na sala) e o negativo mais realista
        fundo = fundos[int(rng.integers(0, len(fundos)))]
        if len(fundo) < JANELA:
            fundo = np.pad(fundo, (0, JANELA - len(fundo)))
        corte = int(rng.integers(0, max(1, len(fundo) - JANELA + 1)))
        recorte = fundo[corte:corte + JANELA]
        pico_f = np.abs(recorte).max()
        if pico_f > 0:
            tela += recorte / pico_f * rng.uniform(0.03, 0.22)

    tela += _ruido(JANELA, rng) * rng.uniform(0.0005, 0.012)
    return np.clip(tela, -1.0, 1.0)


def para_int16(audio: np.ndarray) -> np.ndarray:
    return np.clip(audio * 32767, -32768, 32767).astype(np.int16)


# ------------------------------------------------------------------ treino
def carregar(pasta: Path) -> list[np.ndarray]:
    if not pasta.exists():
        return []
    return [a for a in (ler_wav(p) for p in sorted(pasta.glob("*.wav"))) if a is not None]


def principal() -> None:
    ap = argparse.ArgumentParser(description="treina o wake word localmente")
    ap.add_argument("--variacoes", type=int, default=12,
                    help="quantas versoes de cada clipe (mais = melhor e mais lento)")
    ap.add_argument("--nome", default="orion")
    args = ap.parse_args()

    rng = np.random.default_rng(SEMENTE)
    print()

    positivas = carregar(DADOS / "positivas")
    negativas = carregar(DADOS / "negativas")
    minhas = carregar(MINHAS)

    if not positivas:
        print("  Nao ha positivas. Rode antes:")
        print("    python treinar_wake/gerar_vozes.py\n")
        return
    if len(negativas) < 50:
        print("  Poucas negativas; o modelo vai disparar sozinho.")
        print("    python treinar_wake/gerar_vozes.py --so-negativas\n")
        return

    print(f"  sinteticas positivas : {len(positivas)}")
    print(f"  sinteticas negativas : {len(negativas)}")
    print(f"  sua propria voz      : {len(minhas)}"
          + ("" if minhas else "   (rode 1_gravar.py para somar as suas)"))

    # A sua voz vale mais que a sintetica: e ela que vai usar isto todo dia.
    # Repetindo antes de variar, cada gravacao rende mais versoes distintas.
    peso_meu = 4 if minhas else 0
    fonte_pos = positivas + minhas * peso_meu
    fundos = negativas[::3]  # usados como fala de fundo na augmentacao

    print(f"\n  Gerando {args.variacoes} variacoes de cada clipe...")
    t0 = time.time()
    X_audio, y = [], []
    for audio in fonte_pos:
        for _ in range(args.variacoes):
            X_audio.append(variar(audio, rng, fundos))
            y.append(1)
    for audio in negativas:
        for _ in range(args.variacoes):
            X_audio.append(variar(audio, rng, []))
            y.append(0)

    # Silencio e ruido puro precisam ser negativos explicitos, senao qualquer
    # sala vazia vira "Orion" para o classificador.
    for _ in range(len(negativas) * args.variacoes // 6):
        X_audio.append(_ruido(JANELA, rng) * rng.uniform(0.0005, 0.03))
        y.append(0)

    y = np.array(y)
    print(f"  {len(X_audio)} clipes ({y.sum()} positivos) em {time.time()-t0:.0f}s")

    print("\n  Extraindo embeddings (os modelos ONNX do openWakeWord)...")
    import openwakeword
    from openwakeword.utils import AudioFeatures

    base = Path(openwakeword.__file__).parent / "resources" / "models"
    extrator = AudioFeatures(
        melspec_model_path=str(base / "melspectrogram.onnx"),
        embedding_model_path=str(base / "embedding_model.onnx"),
        inference_framework="onnx",
    )
    t0 = time.time()
    lotes = []
    for i in range(0, len(X_audio), 256):
        pedaco = np.array([para_int16(a) for a in X_audio[i:i + 256]])
        lotes.append(extrator.embed_clips(pedaco, batch_size=64))
        print(f"    {min(i+256, len(X_audio))}/{len(X_audio)}", end="\r")
    X = np.concatenate(lotes).reshape(len(X_audio), -1)
    print(f"    {X.shape} em {time.time()-t0:.0f}s          ")

    from sklearn.model_selection import train_test_split
    from sklearn.neural_network import MLPClassifier

    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=SEMENTE, stratify=y)

    print("\n  Treinando o classificador...")
    t0 = time.time()
    modelo = MLPClassifier(
        hidden_layer_sizes=(96, 32),
        activation="relu",
        alpha=3e-4,               # regularizacao: o conjunto e pequeno
        batch_size=128,
        learning_rate_init=1e-3,
        max_iter=260,
        early_stopping=True,
        n_iter_no_change=14,
        validation_fraction=0.15,
        random_state=SEMENTE,
    )
    modelo.fit(X_tr, y_tr)
    print(f"  pronto em {time.time()-t0:.0f}s, {modelo.n_iter_} iteracoes")

    notas = modelo.predict_proba(X_te)[:, 1]
    print("\n  Como ele se sai no que nunca viu:\n")
    print("    limiar   pega a palavra   dispara errado")
    melhor = None
    for limiar in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
        pegou = (notas[y_te == 1] >= limiar).mean()
        errou = (notas[y_te == 0] >= limiar).mean()
        marca = ""
        if errou <= 0.005 and melhor is None:
            melhor, marca = limiar, "   <- recomendado"
        print(f"    {limiar:.2f}     {pegou*100:6.1f}%        {errou*100:6.2f}%{marca}")
    melhor = melhor or 0.9

    SAIDA.mkdir(parents=True, exist_ok=True)
    destino = SAIDA / f"{args.nome}.joblib"
    import joblib

    joblib.dump({
        "modelo": modelo,
        "palavra": args.nome,
        "limiar_sugerido": float(melhor),
        "quadros": 16,
        "dimensoes": 96,
        "treinado_em": time.strftime("%Y-%m-%d %H:%M"),
        "amostras": int(len(X_audio)),
        "voz_propria": int(len(minhas)),
    }, destino)

    print(f"\n  Modelo salvo: {destino.name} ({destino.stat().st_size//1024} KB)")
    print("\n  Ponha no .env:")
    print("    ORION_WAKE_MOTOR=proprio")
    print(f"    ORION_WAKE_MODELO={args.nome}")
    print(f"    ORION_WAKE_LIMIAR={melhor}")
    print("\n  E teste sem abrir o Orion inteiro:")
    print("    python treinar_wake/testar.py\n")


if __name__ == "__main__":
    principal()
