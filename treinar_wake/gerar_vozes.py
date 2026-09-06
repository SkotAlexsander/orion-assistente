"""Gera as amostras de treino do wake word com as vozes neurais do Edge.

Por que isto e melhor do que o caminho do Colab: o gerador oficial do
openWakeWord fala INGLES. Para ele produzir o "o-ri-ON" brasileiro seria
preciso escrever a palavra foneticamente ("oh ree own") e torcer. Aqui usamos
14 vozes que falam portugues de verdade -- as tres nativas pt-BR mais as
multilingues da Microsoft -- entao a pronuncia sai certa de graca.

    python treinar_wake/gerar_vozes.py
    python treinar_wake/gerar_vozes.py --palavra Orion --so-positivas

Sai em treinar_wake/dados/positivas/ e .../negativas/, em WAV 16 kHz mono.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

AQUI = Path(__file__).resolve().parent
DADOS = AQUI / "dados"

# As tres nativas primeiro; as multilingues falam portugues com sotaque leve,
# o que ate ajuda: ensina o modelo a nao depender de um sotaque so.
VOZES = [
    "pt-BR-AntonioNeural",
    "pt-BR-FranciscaNeural",
    "pt-BR-ThalitaMultilingualNeural",
    "en-US-AndrewMultilingualNeural",
    "en-US-AvaMultilingualNeural",
    "en-US-BrianMultilingualNeural",
    "en-US-EmmaMultilingualNeural",
    "en-AU-WilliamMultilingualNeural",
    "fr-FR-VivienneMultilingualNeural",
    "fr-FR-RemyMultilingualNeural",
    "de-DE-SeraphinaMultilingualNeural",
    "de-DE-FlorianMultilingualNeural",
    "it-IT-GiuseppeMultilingualNeural",
    "ko-KR-HyunsuMultilingualNeural",
]

VELOCIDADES = ["-25%", "-10%", "+0%", "+15%", "+30%"]
TONS = ["-25Hz", "+0Hz", "+25Hz"]

# O que ele NAO pode confundir com o nome. Metade da lista termina em -ao:
# esse som nasal e o vizinho mais perigoso de "Orion" em portugues, e e o que
# mais aparece numa conversa qualquer.
NEGATIVAS = [
    # o final nasal, que e o risco de verdade
    "nao", "entao", "avião", "caminhão", "mão", "pão", "chão", "coração",
    "irmão", "verão", "limão", "opinião", "televisão", "situação", "atenção",
    "informação", "operação", "razão", "estão", "vão", "são", "botão",
    # parentes proximos do nome
    "oriente", "orienta", "orientação", "oriundo", "ório", "oria", "oriel",
    "orion belt", "oriana", "ariel", "adriano", "mariano", "rio", "o rio",
    "leo", "teo", "ryan", "brian", "onion", "iron",
    # o que voce fala perto dele todo dia
    "abre o youtube", "que horas são", "aumenta o volume", "pausa a música",
    "obrigado", "bom dia", "boa noite", "tudo bem", "beleza", "valeu",
    "espera um pouco", "não é isso", "deixa pra lá", "pode ser",
    # vizinhos de "Taylor" em portugues: o "lh"/"lr" e o ditongo "ai/ei"
    "talher", "talheres", "melhor", "trailer", "atalho", "detalhe",
    "trabalho", "toalha", "medalha", "batalha", "palha", "malha",
    "bailarina", "baile", "taila", "tailandes", "tailandia",
    "tayla", "teila", "taila", "tolerar", "tolerancia", "telefone",
    "teatro", "tesouro", "tempero", "tailandesa", "alho", "olho",
    "escolher", "colher", "mulher", "valor", "calor", "maior",

    # negativos DIFICEIS: carregam os mesmos pedacos sonoros do nome
    # (o "ri", o "o" aberto, o final nasal) sem serem o nome
    "ori", "orio", "oro", "oria", "orin", "orim", "orion não",
    "rio de janeiro", "o rio subiu", "prioridade", "prioritário",
    "vitória", "memória", "história", "categoria", "diretoria",
    "auditoria", "trajetória", "glória", "euforia", "teoria",
    "harmonia", "cerimônia", "colônia", "sinfonia", "companhia",
    "melhoria", "moradia", "energia", "alegria", "bateria",
    "ligação", "criação", "reunião", "região", "religião",
    "milhão", "bilhão", "campeão", "cidadão", "capitão",
    "estação", "canção", "porção", "questão", "gestão",
    "senhor", "melhor", "amor", "calor", "favor", "valor",
    "doutor", "motor", "monitor", "computador", "elevador",

    # fala corrida generica: o grosso de qualquer conversa
    "a gente precisa resolver isso hoje ainda",
    "eu acho que vai dar certo do jeito que você falou",
    "ontem eu vi um vídeo muito bom sobre isso",
    "não sei se compensa fazer agora ou deixar pra depois",
    "me manda uma mensagem quando você chegar em casa",
    "o preço subiu de novo esse mês inteiro",
    "vamos marcar alguma coisa pro fim de semana",
    "ele falou que ia trazer mas acabou esquecendo",
    "isso aqui não está funcionando como deveria",
    "depois eu te explico com mais calma pessoalmente",
    "a reunião foi adiada para a semana que vem",
    "tem alguma coisa errada com esse arquivo aqui",
]


def salvar_wav(mp3: Path, destino: Path) -> bool:
    """Converte o mp3 do Edge em WAV 16 kHz mono, que e o formato do treino."""
    import numpy as np
    import soundfile as sf

    try:
        audio, taxa = sf.read(str(mp3), dtype="float32")
    except Exception:  # noqa: BLE001
        return False
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if taxa != 16000:
        # reamostragem linear: para fala curta a diferenca para um resampler
        # de verdade nao aparece nas features do openWakeWord
        novo_n = int(len(audio) * 16000 / taxa)
        audio = np.interp(
            np.linspace(0, len(audio) - 1, novo_n),
            np.arange(len(audio)), audio,
        ).astype(np.float32)
    if len(audio) < 1600:  # menos de 0,1 s: deu ruim na sintese
        return False
    pcm = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
    with wave.open(str(destino), "wb") as arq:
        arq.setnchannels(1)
        arq.setsampwidth(2)
        arq.setframerate(16000)
        arq.writeframes(pcm.tobytes())
    return True


async def _uma(texto: str, voz: str, velocidade: str, tom: str,
               destino: Path, limitador: asyncio.Semaphore) -> bool:
    import edge_tts

    async with limitador:
        temporario = destino.with_suffix(".mp3")
        for tentativa in range(3):
            try:
                com = edge_tts.Communicate(texto, voz, rate=velocidade, pitch=tom)
                await com.save(str(temporario))
                break
            except Exception:  # noqa: BLE001
                if tentativa == 2:
                    return False
                await asyncio.sleep(1.5 * (tentativa + 1))
    ok = salvar_wav(temporario, destino)
    temporario.unlink(missing_ok=True)
    return ok


async def gerar(pedidos: list[tuple[str, str, str, str, Path]], rotulo: str) -> int:
    # Seis de cada vez: mais que isso e o servico da Microsoft comeca a recusar.
    limitador = asyncio.Semaphore(6)
    tarefas = [_uma(t, v, vel, tom, dest, limitador) for t, v, vel, tom, dest in pedidos]
    feitos = 0
    for n, coro in enumerate(asyncio.as_completed(tarefas), 1):
        if await coro:
            feitos += 1
        if n % 40 == 0 or n == len(tarefas):
            print(f"    {rotulo}: {n}/{len(tarefas)}  ({feitos} ok)")
    return feitos


# Um nome pode ser lido de mais de um jeito, e o modelo precisa conhecer
# todos. "Taylor" sai "TEI-lor" numa voz inglesa e "ta-i-LOR" numa voz que le
# como se escreve em portugues -- e voce vai falar de um jeito so, mas nao da
# para saber qual. Cobrir as duas custa nada e evita treinar para a errada.
GRAFIAS = {
    "orion": ["Orion", "Órion", "Ori-on"],
    "taylor": ["Taylor", "Têilor", "Teilor", "Tay lor", "Táilor"],
}


def plano_positivas(palavra: str) -> list[tuple[str, str, str, str, Path]]:
    pasta = DADOS / "positivas"
    pasta.mkdir(parents=True, exist_ok=True)
    grafias = GRAFIAS.get(palavra.lower(), [palavra])
    pedidos = []
    n = 0
    for i, voz in enumerate(VOZES):
        for j, velocidade in enumerate(VELOCIDADES):
            for k, tom in enumerate(TONS):
                # rodizia as grafias entre as combinacoes, em vez de multiplicar
                # tudo por elas: mantem o total gerenciavel e a variedade alta
                grafia = grafias[(i + j + k) % len(grafias)]
                n += 1
                pedidos.append((grafia, voz, velocidade, tom,
                                pasta / f"pos_{n:05d}.wav"))
    return pedidos


def plano_negativas() -> list[tuple[str, str, str, str, Path]]:
    pasta = DADOS / "negativas"
    pasta.mkdir(parents=True, exist_ok=True)
    pedidos = []
    n = 0
    for i, texto in enumerate(NEGATIVAS):
        # rodiziando vozes e velocidades: cobre mais variacao com menos clipes
        for j in range(4):
            voz = VOZES[(i + j * 3) % len(VOZES)]
            velocidade = VELOCIDADES[(i + j) % len(VELOCIDADES)]
            tom = TONS[(i + j) % len(TONS)]
            n += 1
            pedidos.append((texto, voz, velocidade, tom,
                            pasta / f"neg_{n:05d}.wav"))
    return pedidos


def principal() -> None:
    ap = argparse.ArgumentParser(description="gera amostras do wake word")
    ap.add_argument("--palavra", default="Orion")
    ap.add_argument("--so-positivas", action="store_true")
    ap.add_argument("--so-negativas", action="store_true")
    args = ap.parse_args()

    print("\n  Gerando amostras para \"{args.palavra}\" com {len(VOZES)} vozes.")
    print("  Precisa de internet. Leva uns 3 a 5 minutos.\n")

    total = 0
    if not args.so_negativas:
        pedidos = plano_positivas(args.palavra)
        print(f"  positivas: {len(pedidos)} clipes "
              f"({len(VOZES)} vozes x {len(VELOCIDADES)} velocidades x {len(TONS)} tons)")
        total += asyncio.run(gerar(pedidos, "positivas"))
    if not args.so_positivas:
        pedidos = plano_negativas()
        print(f"  negativas: {len(pedidos)} clipes de {len(NEGATIVAS)} frases")
        total += asyncio.run(gerar(pedidos, "negativas"))

    pos = len(list((DADOS / "positivas").glob("*.wav"))) if (DADOS / "positivas").exists() else 0
    neg = len(list((DADOS / "negativas").glob("*.wav"))) if (DADOS / "negativas").exists() else 0
    print(f"\n  Total no disco: {pos} positivas, {neg} negativas")
    print("  Proximo passo:  python treinar_wake/treinar_local.py\n")


if __name__ == "__main__":
    principal()
