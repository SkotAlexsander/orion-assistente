"""Cadastra voce: a sua voz e o seu rosto.

Os dois perfis ficam em assets/, so nesta maquina, como vetores de numeros --
nao ha audio nem foto guardados, e desses vetores nao da para reconstruir nem
a sua voz nem a sua cara.

    python -m orion --cadastrar-voz
    python -m orion --cadastrar-rosto

Cada cadastro termina medindo a si mesmo e sugerindo o limiar. Isso importa
mais do que parece: um limiar chutado ou tranca voce do lado de fora, ou
deixa entrar qualquer um, e nos dois casos voce so descobre usando.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from . import config

RAIZ = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------- voz
FRASES = [
    "Taylor, abre o YouTube pra mim",
    "que horas sao agora",
    "me lembra em dez minutos de tomar agua",
    "procura no google como fazer pao caseiro",
    "aumenta o volume um pouco",
    "Taylor, organiza a pasta de downloads",
    "hoje o dia rendeu bastante aqui em casa",
    "voce pode fechar todos os programas abertos",
]


def cadastrar_voz(quantas: int = 8) -> None:
    from .audio.locutor import Locutor, salvar_perfil
    from .audio.ouvido import Ouvido

    print("\n" + "=" * 66)
    print("  CADASTRO DE VOZ")
    print("=" * 66)
    print("\n  Vou pedir para voce ler algumas frases. Fale como voce fala")
    print("  normalmente com ele -- mesma distancia, mesmo tom.")
    print("  Frases curtas nao servem: a identidade da voz precisa de uns")
    print("  dois segundos de fala para aparecer.\n")

    locutor = Locutor()
    ouvido = Ouvido()
    ouvido.abrir()
    vetores: list[np.ndarray] = []
    try:
        time.sleep(0.8)
        for n in range(quantas):
            frase = FRASES[n % len(FRASES)]
            print(f"  [{n + 1}/{quantas}]  leia:  \"{frase}\"")
            audio = ouvido.gravar_fala(espera=8.0)
            if audio is None:
                print("           (nao ouvi nada, pulando)")
                continue
            duracao = len(audio) / config.TAXA_AMOSTRAGEM
            if duracao < 1.2:
                print(f"           (curto demais: {duracao:.1f}s, pulando)")
                continue
            vetor = locutor.embutir(audio)
            if vetor is None:
                print("           (nao consegui medir, pulando)")
                continue
            vetores.append(vetor)
            print(f"           ok, {duracao:.1f}s")
            time.sleep(0.3)
    except KeyboardInterrupt:
        print("\n  interrompido.")
    finally:
        ouvido.fechar()

    if len(vetores) < 4:
        print(f"\n  So {len(vetores)} amostras boas. Preciso de pelo menos 4.")
        print("  Tente de novo, falando frases inteiras.\n")
        return

    pilha = np.stack(vetores)
    media = pilha.mean(axis=0)
    media /= np.linalg.norm(media)
    proprias = np.array([float(np.dot(v, media)) for v in vetores])

    print(f"\n  {len(vetores)} amostras.")
    print(f"  A sua voz bate consigo mesma entre {proprias.min():.2f} "
          f"e {proprias.max():.2f} (media {proprias.mean():.2f}).")

    # Um limiar util fica abaixo da sua pior amostra, com folga -- se ficar
    # acima dela, voce mesmo sera barrado nos dias em que estiver rouco.
    sugerido = max(0.25, round(proprias.min() - 0.12, 2))
    salvar_perfil(vetores, config.DONO)
    print(f"\n  Perfil salvo. Limiar sugerido: {sugerido}")
    print("\n  Para ele passar a obedecer so voce, ponha no .env:")
    print("      ORION_SO_MINHA_VOZ=true")
    print(f"      ORION_VOZ_LIMIAR={sugerido}")
    print("\n  Aviso honesto: verificacao de voz erra dos dois lados. Se ele")
    print("  comecar a te ignorar, baixe esse numero. O atalho Ctrl+Alt+J")
    print("  nunca passa pelo porteiro, entao voce nunca fica trancado.\n")


# ------------------------------------------------------------------- rosto
POSES = [
    "olhando para a camera, normal",
    "virando um pouco o rosto para a esquerda",
    "virando um pouco para a direita",
    "um pouco mais longe da camera",
    "de novo de frente, agora sorrindo",
    "como voce fica quando esta usando o PC",
]


def cadastrar_rosto() -> None:
    from .camera import Olho, salvar_perfil

    print("\n" + "=" * 66)
    print("  CADASTRO DE ROSTO")
    print("=" * 66)
    print("\n  A camera liga so durante o cadastro. Nenhuma foto e gravada --")
    print("  o que fica no disco sao 128 numeros por pose, e deles nao da")
    print("  para reconstruir a sua imagem.\n")

    olho = Olho()
    vetores: list[np.ndarray] = []
    try:
        for n, pose in enumerate(POSES, 1):
            print(f"  [{n}/{len(POSES)}]  {pose}")
            input("           Enter quando estiver pronto...")
            achados = olho.olhar(quadros=8)
            if not achados:
                print("           (nao te achei; tente com mais luz)")
                continue
            vetores.extend(achados)
            print(f"           ok, {len(achados)} leituras")
    except KeyboardInterrupt:
        print("\n  interrompido.")

    if len(vetores) < 6:
        print(f"\n  So {len(vetores)} leituras. Preciso de mais.")
        print("  Melhore a luz e tente de novo.\n")
        return

    pilha = np.stack(vetores)
    media = pilha.mean(axis=0)
    media /= np.linalg.norm(media)
    proprias = np.array([float(np.dot(v, media)) for v in vetores])

    print(f"\n  {len(vetores)} leituras de {len(POSES)} poses.")
    print(f"  O seu rosto bate consigo mesmo entre {proprias.min():.2f} "
          f"e {proprias.max():.2f}.")

    sugerido = max(0.30, round(proprias.min() - 0.08, 2))
    salvar_perfil(vetores)
    print(f"\n  Perfil salvo. Limiar sugerido: {sugerido}")
    print("  (o padrao do proprio SFace e 0.363, e serve bem)")
    print("\n  Para ligar, ponha no .env:")
    print("      ORION_CAMERA_LIGADA=true")
    print(f"      ORION_ROSTO_LIMIAR={sugerido}")
    print("\n  Com isso ele passa a saber quando voce esta na frente do PC.")
    print("  Para RECUSAR pedidos quando nao te ver, some tambem:")
    print("      ORION_EXIGIR_ROSTO=true")
    print("  (pense antes: virar de lado ou apagar a luz ja basta para ele")
    print("   deixar de te ver, e ai voce fica falando sozinho)\n")
