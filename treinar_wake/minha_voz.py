"""Ensina o Orion a reconhecer VOCE dizendo o nome dele.

Faz tudo de uma vez: mede como ele te ouve hoje, grava suas amostras,
retreina, e mede de novo para voce ver a diferenca.

    .venv\\Scripts\\python.exe treinar_wake\\minha_voz.py

Por que isso e necessario: o modelo saiu treinado com 14 vozes sintetizadas.
Elas cobrem varias pronuncias, mas nenhuma delas e a sua -- nem o seu
microfone, nem a acustica da sua sala. Para um detector que so precisa
reconhecer UMA pessoa, algumas dezenas de amostras dessa pessoa valem mais
que milhares de vozes de outras.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(RAIZ))

from orion import config  # noqa: E402

PYTHON = RAIZ / ".venv" / "Scripts" / "python.exe"
if not PYTHON.exists():
    PYTHON = Path(sys.executable)


def medir(quantas: int = 5) -> tuple[float, int]:
    """Pede para voce falar o nome e devolve (melhor nota, quantas pegou)."""
    from orion.audio.ouvido import Ouvido
    from orion.audio.wake_proprio import VigiaProprio

    config.WAKE_CONFERIR = False   # medindo so a etapa 1
    vigia = VigiaProprio()
    ouvido = Ouvido()
    ouvido.abrir()

    notas: list[float] = []
    pegou = 0
    try:
        time.sleep(0.8)
        for n in range(1, quantas + 1):
            print(f"    [{n}/{quantas}]  diga \"Orion\"  ...", end="", flush=True)
            ouvido.limpar()
            vigia.reiniciar()
            vigia._proximo_permitido = 0.0
            melhor = 0.0
            acertou = False
            fim = time.time() + 4.0
            for bloco in ouvido.blocos(timeout=0.5):
                if vigia.ouviu(bloco):
                    acertou = True
                melhor = max(melhor, vigia.ultima_nota)
                if time.time() > fim:
                    break
            notas.append(melhor)
            pegou += acertou
            print(f"  nota {melhor:.2f}   {'PEGOU' if acertou else 'nao pegou'}")
            time.sleep(0.4)
    except KeyboardInterrupt:
        pass
    finally:
        ouvido.fechar()
    return (float(np.mean(notas)) if notas else 0.0), pegou


def principal() -> None:
    print("\n" + "=" * 66)
    print("  ENSINAR O ORION A OUVIR A SUA VOZ")
    print("=" * 66)

    print("\n  [1/4] Primeiro, como ele te ouve HOJE.")
    print("        Fale normalmente, do lugar onde voce costuma falar.\n")
    antes_nota, antes_pegou = medir(5)
    print(f"\n        media {antes_nota:.2f}, pegou {antes_pegou} de 5")
    if antes_pegou >= 4:
        print("\n  Ele ja te reconhece bem. Quer treinar mesmo assim? (s/N) ", end="")
        if input().strip().lower() not in ("s", "sim"):
            return

    print("\n  [2/4] Agora vou gravar voce dizendo o nome dele.")
    print("        Sao 60 vezes, com variacoes. Leva uns 3 minutos.")
    print("        SIGA as instrucoes de cada uma -- e a variacao que ensina.\n")
    input("        Enter para comecar...")
    subprocess.run([str(PYTHON), str(AQUI / "1_gravar.py"), "--quantas", "60"])

    gravadas = len(list((AQUI / "amostras").glob("*.wav")))
    if gravadas < 20:
        print(f"\n  So {gravadas} amostras. E pouco para melhorar; parando aqui.")
        print("  Rode de novo quando puder gravar mais.\n")
        return

    print(f"\n  [3/4] Retreinando com as suas {gravadas} amostras...")
    print("        Uns 4 minutos. Pode deixar rodando.\n")
    # SEM o --nome, o treino salvava 'orion.joblib' enquanto o .env carrega
    # 'taylor.joblib': a sessao inteira rodava, dizia que deu certo, e o
    # modelo treinado ia parar num arquivo que ninguem le.
    subprocess.run([str(PYTHON), str(AQUI / "treinar_local.py"),
                    "--variacoes", "14", "--nome", config.WAKE_MODELO])

    print("\n  [4/4] Medindo de novo, para ver se melhorou.")
    print("        Fale como voce falou na primeira vez.\n")
    time.sleep(1.0)
    depois_nota, depois_pegou = medir(5)

    print("\n" + "=" * 66)
    print(f"  antes:   media {antes_nota:.2f}   pegou {antes_pegou}/5")
    print(f"  depois:  media {depois_nota:.2f}   pegou {depois_pegou}/5")
    print("=" * 66)
    if depois_pegou > antes_pegou or depois_nota > antes_nota + 0.1:
        print("\n  Melhorou. Reinicie o Orion para ele usar o modelo novo:")
        print("    schtasks /end /tn Orion  &&  schtasks /run /tn Orion\n")
    else:
        print("\n  Nao melhorou o suficiente. O que tentar, nesta ordem:")
        print("    1. baixar o limiar:   ORION_WAKE_LIMIAR=0.7  no .env")
        print("    2. menos quadros:     ORION_WAKE_SEGUIDOS=2")
        print("    3. gravar mais amostras e rodar isto de novo")
        print("    4. conferir o microfone:  python -m orion --nivel\n")


if __name__ == "__main__":
    principal()
