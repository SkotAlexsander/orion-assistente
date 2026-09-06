"""Escolhe o microfone certo ouvindo todos ao mesmo tempo.

O jeito comum de resolver isso -- listar os dispositivos e pedir para a pessoa
escolher pelo nome -- falha justamente quando mais importa. "Microfone (High
Definition Audio Device)" nao diz se e o headset, o microfone da webcam ou uma
entrada vazia; e o padrao do Windows costuma estar no dispositivo errado sem
ninguem perceber.

Aqui a gente abre TODOS os dispositivos de entrada de uma vez, voce fala uma
frase, e o que capturou a sua voz mais alto e limpo ganha. Uma frase, uma
resposta, sem adivinhacao.

    python -m orion --escolher-microfone
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

import numpy as np


log = logging.getLogger("orion.microfone")

DURACAO = 5.0          # tempo de gravacao simultanea
TAXA = 16000
# Abaixo disso nao houve fala de verdade, so o piso de ruido do aparelho.
VOZ_MINIMA = 0.006


def _entradas() -> list[tuple[int, str]]:
    """Dispositivos de entrada reais, sem os mapeadores genericos do Windows.

    Os "Mapeador de som" e "Driver de captura primario" sao atalhos para o
    padrao do sistema -- inclui-los so faria o mesmo microfone competir
    consigo mesmo com nomes diferentes.
    """
    import sounddevice as sd

    ignorar = ("mapeador", "mapper", "captura de som prim", "primary sound",
               "mixed capture")
    vistos: dict[str, tuple[int, str]] = {}
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] < 1:
            continue
        nome = d["name"]
        if any(p in nome.lower() for p in ignorar):
            continue
        # O mesmo dispositivo aparece em varias APIs (MME, WASAPI, DirectSound).
        # A API antiga (MME) corta o nome em 31 caracteres, entao
        # "Microfone (High Definition Audi" e "Microfone (High Definition Audio
        # Device)" sao o MESMO aparelho -- comparar pelo prefixo evita que ele
        # dispute consigo mesmo na hora de escolher.
        chave = nome[:28].lower().strip()
        anterior = vistos.get(chave)
        # entre duplicatas, fica a de nome mais completo (a API moderna)
        if anterior is None or len(nome) > len(anterior[1]):
            vistos[chave] = (i, nome)
    return list(vistos.values())


def _abrir(indice: int) -> tuple[object, list]:
    import sounddevice as sd

    pedacos: list[np.ndarray] = []

    def captura(dados, quadros, tempo, status):  # noqa: ANN001, ARG001
        pedacos.append(dados[:, 0].copy())

    fluxo = sd.InputStream(samplerate=TAXA, blocksize=1600, channels=1,
                           dtype="float32", device=indice, callback=captura)
    fluxo.start()
    return fluxo, pedacos


def _avaliar(audio: np.ndarray) -> dict:
    """Mede o que separa um bom microfone de um ruim para reconhecimento.

    Nao basta ser alto: um microfone com chiado forte tem RMS alto e presta
    menos que um mais baixo e limpo. Por isso a nota final e a distancia entre
    a fala e o silencio -- que e exatamente o que o detector de voz enxerga.
    """
    if audio.size < TAXA:
        return {"voz": 0.0, "fundo": 0.0, "nota": 0.0, "cortou": 0.0}

    quadro = 800  # 50 ms
    n = len(audio) // quadro
    niveis = np.sqrt(np.mean(
        audio[:n * quadro].reshape(n, quadro).astype(np.float64) ** 2, axis=1))

    fundo = float(np.percentile(niveis, 20))   # os trechos mais quietos
    voz = float(np.percentile(niveis, 90))     # os trechos de fala
    cortou = float(np.mean(np.abs(audio) > 0.98))  # saturacao

    # relacao sinal/ruido em dB; e o numero que decide
    nota = 20 * np.log10((voz + 1e-9) / (fundo + 1e-9))

    # Um microfone mudo tem sinal quase zero E ruido quase zero, o que da uma
    # razao alta e o colocaria em primeiro lugar sem ter captado nada. Entao
    # quem nao trouxe voz de verdade sai da disputa antes de comparar razoes.
    if voz < VOZ_MINIMA:
        nota -= 60
    if cortou > 0.01:
        nota -= 12  # distorcido: o Whisper erra muito nesse material
    return {"voz": voz, "fundo": fundo, "nota": float(nota), "cortou": cortou}


def escolher(salvar: bool = True) -> str | None:
    """Grava de todos ao mesmo tempo e devolve o nome do melhor microfone."""
    dispositivos = _entradas()
    if not dispositivos:
        print("\n  Nenhum microfone encontrado.\n")
        return None

    print(f"\n  {len(dispositivos)} microfones para testar:\n")
    for i, (_, nome) in enumerate(dispositivos, 1):
        print(f"    {i}. {nome}")

    fluxos = []
    for indice, nome in dispositivos:
        try:
            fluxos.append((nome, *_abrir(indice)))
        except Exception as erro:  # noqa: BLE001
            print(f"\n  (nao consegui abrir {nome}: {str(erro)[:50]})")

    if not fluxos:
        print("\n  Nenhum microfone abriu. Outro programa esta usando?\n")
        return None

    print(f"\n  Gravando de todos ao mesmo tempo por {DURACAO:.0f} segundos.")
    print("  FALE NORMALMENTE, como se estivesse pedindo algo:\n")
    print('    "Orion, abre o YouTube e me diz que horas sao"\n')
    for conta in (3, 2, 1):
        print(f"    {conta}...", end="\r")
        time.sleep(1)
    print("    FALE AGORA                    ")

    time.sleep(DURACAO)
    print("    pronto\n")

    resultados = []
    for nome, fluxo, pedacos in fluxos:
        try:
            fluxo.stop()
            fluxo.close()
        except Exception:  # noqa: BLE001
            pass
        audio = np.concatenate(pedacos) if pedacos else np.zeros(1, dtype=np.float32)
        medida = _avaliar(audio)
        medida["nome"] = nome
        resultados.append(medida)

    resultados.sort(key=lambda r: -r["nota"])

    print("  Resultado (quanto maior a nota, melhor):\n")
    print("    nota    voz      fundo    dispositivo")
    for r in resultados:
        alerta = "  DISTORCIDO" if r["cortou"] > 0.01 else ""
        print(f"    {r['nota']:5.1f}  {r['voz']:.4f}  {r['fundo']:.5f}  "
              f"{r['nome'][:44]}{alerta}")

    melhor = resultados[0]
    if melhor["voz"] < VOZ_MINIMA:
        print("\n  Nenhum microfone captou voz. Voce falou durante a gravacao?")
        print("  Se falou, o microfone pode estar mudo no Windows.\n")
        return None
    if melhor["nota"] < 12:
        print("\n  O melhor ainda esta ruim (pouca diferenca entre voz e ruido).")
        print("  Aproxime o microfone da boca ou suba o ganho no Windows.")

    print(f"\n  Melhor: {melhor['nome']}")
    if salvar:
        _gravar_env(melhor["nome"])
    return melhor["nome"]


def medidor(segundos: float = 0) -> None:
    """Mostra o nivel de todos os microfones ao vivo, lado a lado.

    Serve para o caso em que o dispositivo certo existe, nao esta mudo, e
    mesmo assim nao capta nada -- quando o problema e fisico. Voce fala, ou
    bate no microfone, e ve na hora qual barra se mexe. Da para trocar o
    plugue de entrada com isto rodando e descobrir a certa em segundos.

        python -m orion --nivel
    """
    dispositivos = _entradas()
    if not dispositivos:
        print("\n  Nenhum microfone encontrado.\n")
        return

    fluxos = []
    for indice, nome in dispositivos:
        try:
            fluxos.append((nome, *_abrir(indice)))
        except Exception as erro:  # noqa: BLE001
            print(f"  (nao abriu {nome}: {str(erro)[:40]})")
    if not fluxos:
        print("\n  Nenhum microfone abriu.\n")
        return

    print("\n  Fale, assopre, ou bata no microfone. A barra que mexer e ele.")
    print("  Pode trocar o plugue de entrada com isto rodando.")
    print("  Ctrl+C encerra.\n")
    for _, _, _ in fluxos:
        print()

    largura = 34
    picos = [0.0] * len(fluxos)
    fim = time.time() + segundos if segundos else None
    try:
        while fim is None or time.time() < fim:
            time.sleep(0.12)
            linhas = []
            for i, (nome, _, pedacos) in enumerate(fluxos):
                recente = pedacos[-6:]
                del pedacos[:-6]  # nao deixa a memoria crescer sem parar
                if recente:
                    bloco = np.concatenate(recente)
                    nivel = float(np.sqrt(np.mean(bloco.astype(np.float64) ** 2)))
                else:
                    nivel = 0.0
                picos[i] = max(nivel, picos[i] * 0.88)  # queda suave
                cheio = int(min(1.0, picos[i] / 0.08) * largura)
                barra = "#" * cheio + "-" * (largura - cheio)
                marca = "  <<< CAPTANDO" if picos[i] > VOZ_MINIMA else ""
                linhas.append(f"  |{barra}|  {nome[:34]:<34}{marca}")
            # sobe o cursor e redesenha no lugar
            print(f"\033[{len(fluxos)}A" + "\n".join(linhas))
    except KeyboardInterrupt:
        pass
    finally:
        for _, fluxo, _ in fluxos:
            try:
                fluxo.stop()
                fluxo.close()
            except Exception:  # noqa: BLE001
                pass
        print("\n")


def _gravar_env(nome: str) -> None:
    """Escreve ORION_MICROFONE no .env, preservando o que ja estiver la."""
    env = Path(__file__).resolve().parent.parent / ".env"
    # um pedaco distintivo do nome basta, e sobrevive a mudanca de numeracao
    # dos dispositivos quando voce pluga ou tira alguma coisa
    trecho = nome.split("(")[-1].rstrip(")") if "(" in nome else nome
    trecho = trecho.strip()[:40]

    linhas = []
    achou = False
    if env.exists():
        for linha in env.read_text(encoding="utf-8").splitlines():
            if linha.strip().startswith("ORION_MICROFONE="):
                linhas.append(f"ORION_MICROFONE={trecho}")
                achou = True
            else:
                linhas.append(linha)
    if not achou:
        if linhas and linhas[-1].strip():
            linhas.append("")
        linhas.append("# escolhido por `python -m orion --escolher-microfone`")
        linhas.append(f"ORION_MICROFONE={trecho}")

    env.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"  Gravado em {env.name}:  ORION_MICROFONE={trecho}")
    print("\n  Reinicie o Orion para ele usar:")
    print("    schtasks /end /tn Orion  &&  schtasks /run /tn Orion\n")
