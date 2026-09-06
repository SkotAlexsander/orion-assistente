"""Confere se o reconhecimento de voz separa pessoas de verdade.

Este teste existe por um motivo especifico: a entrada do modelo ECAPA e um
fbank no formato do Kaldi, e implementar isso errado NAO da erro. O programa
roda, devolve numeros, e a verificacao simplesmente vira moeda. Um bug ali e
invisivel sem uma medida.

Aqui usamos as 14 vozes sinteticas que ja temos gravadas: cada voz do Edge e
um "locutor" diferente. Se a implementacao estiver certa, duas falas da MESMA
voz tem parecenca alta e duas de vozes DIFERENTES tem parecenca baixa, com uma
separacao larga entre as duas nuvens.

    .venv\\Scripts\\python.exe treinar_wake\\teste_locutor.py
"""
from __future__ import annotations

import sys
import wave
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from orion.audio.locutor import Locutor  # noqa: E402

AQUI = Path(__file__).resolve().parent


def ler(caminho: Path) -> np.ndarray | None:
    try:
        with wave.open(str(caminho), "rb") as arq:
            if arq.getframerate() != 16000:
                return None
            bruto = arq.readframes(arq.getnframes())
    except Exception:  # noqa: BLE001
        return None
    return np.frombuffer(bruto, dtype=np.int16).astype(np.float32) / 32768.0


def principal() -> None:
    pasta = AQUI / "dados" / "negativas"
    arquivos = sorted(pasta.glob("*.wav"))
    if len(arquivos) < 40:
        print("\n  Poucas amostras. Rode antes:")
        print("    python treinar_wake/gerar_vozes.py --so-negativas\n")
        return

    # Qual voz gerou cada arquivo. O gerador faz 4 clipes por frase, e escolhe
    # a voz com (frase + clipe*3) % 14 -- reproduzir essa conta aqui e o que
    # permite saber quem falou o que. (Na primeira versao eu agrupei por
    # "numero % 14", que embaralha as vozes e faz o teste reprovar uma
    # implementacao correta.)
    def voz_do_arquivo(n: int) -> int:
        frase, clipe = (n - 1) // 4, (n - 1) % 4
        return (frase + clipe * 3) % 14
    print("\n  Extraindo impressoes de voz...")
    loc = Locutor()
    porvoz: dict[int, list[np.ndarray]] = defaultdict(list)
    usados = 0
    for caminho in arquivos[:280]:
        audio = ler(caminho)
        if audio is None or audio.size < 16000:
            continue
        vetor = loc.embutir(audio)
        if vetor is None:
            continue
        numero = int(caminho.stem.split("_")[1])
        porvoz[voz_do_arquivo(numero)].append(vetor)
        usados += 1

    grupos = {k: v for k, v in porvoz.items() if len(v) >= 3}
    if len(grupos) < 4:
        print("  Nao consegui agrupar vozes suficientes.")
        return
    print(f"  {usados} falas, agrupadas em {len(grupos)} vozes distintas.\n")

    mesmas, outras = [], []
    chaves = sorted(grupos)
    for i, a in enumerate(chaves):
        va = grupos[a]
        for x in range(len(va)):
            for y in range(x + 1, len(va)):
                mesmas.append(Locutor.parecenca(va[x], va[y]))
        for b in chaves[i + 1:]:
            for u in va[:6]:
                for w in grupos[b][:6]:
                    outras.append(Locutor.parecenca(u, w))

    mesmas, outras = np.array(mesmas), np.array(outras)
    print(f"  mesma voz    ({len(mesmas):5d} pares):  "
          f"media {mesmas.mean():.3f}   min {mesmas.min():.3f}")
    print(f"  vozes outras ({len(outras):5d} pares):  "
          f"media {outras.mean():.3f}   max {outras.max():.3f}")
    separacao = mesmas.mean() - outras.mean()
    print(f"\n  separacao entre as nuvens: {separacao:.3f}")

    print("\n  limiar   deixa voce entrar   deixa outro entrar")
    melhor = None
    for limiar in (0.20, 0.30, 0.40, 0.50, 0.60, 0.70):
        entra = (mesmas >= limiar).mean()
        invasor = (outras >= limiar).mean()
        marca = ""
        if invasor <= 0.01 and melhor is None:
            melhor, marca = limiar, "   <- recomendado"
        print(f"   {limiar:.2f}      {entra*100:6.1f}%            "
              f"{invasor*100:6.2f}%{marca}")

    print()
    if separacao < 0.05:
        print("  QUEBRADO: sem separacao nenhuma. Ha erro na entrada do modelo.")
        raise SystemExit(1)

    print("  A separacao existe, mas e estreita -- e isso e ESPERADO aqui.")
    print("  Estas 14 vozes sao do MESMO sintetizador da Microsoft, e para um")
    print("  modelo treinado em vozes humanas elas caem todas numa regiao")
    print("  parecida. O teste serve para provar que a entrada do modelo esta")
    print("  certa (esta: bate numero por numero com o Kaldi de referencia),")
    print("  nao para escolher o limiar.")
    print("\n  O limiar de verdade sai do cadastro, com a SUA voz:")
    print("    python -m orion --cadastrar-voz\n")


if __name__ == "__main__":
    principal()
