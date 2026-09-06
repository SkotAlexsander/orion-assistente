"""Audicao de vozes: ouve todas as candidatas e escolhe a do Orion.

Escolher voz lendo nome de arquivo nao funciona -- "pt-BR-AntonioNeural" nao
diz nada sobre como soa. Aqui ele fala a MESMA frase com cada voz, na ordem,
anunciando qual e. Voce ouve, anota o numero e poe no .env.

    python -m orion --vozes             so as vozes em portugues do Brasil
    python -m orion --vozes --todas     inclui as multilingues (sotaque variavel)
"""
from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

from . import config

# Uma frase que exercita o que o Orion realmente diz: numero, nome proprio,
# pergunta e uma pausa. Voz que soa bem em frase curta as vezes desanda aqui.
AMOSTRA = (
    "Certo, {dono}. Abri o YouTube e coloquei o volume em setenta por cento. "
    "A tarefa que voce pediu terminou faz dois minutos. Quer que eu leia o resultado?"
)


async def _vozes_edge(so_br: bool) -> list[tuple[str, str]]:
    import edge_tts

    todas = await edge_tts.list_voices()
    br = [(v["ShortName"], v["Gender"]) for v in todas if v["Locale"] == "pt-BR"]
    if so_br:
        return sorted(br)
    multi = [(v["ShortName"], v["Gender"]) for v in todas
             if "Multilingual" in v["ShortName"] and v["Locale"] != "pt-BR"]
    return sorted(br) + sorted(multi)


def _vozes_sapi() -> list[str]:
    """Vozes instaladas no Windows. Feias, mas funcionam sem internet."""
    saida = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Add-Type -AssemblyName System.Speech; "
         "(New-Object System.Speech.Synthesis.SpeechSynthesizer)"
         ".GetInstalledVoices().VoiceInfo | "
         "Where-Object { $_.Culture.Name -like 'pt*' } | "
         "Select-Object -ExpandProperty Name"],
        capture_output=True, text=True, timeout=30,
    )
    return [l.strip() for l in saida.stdout.splitlines() if l.strip()]


def _falar_sapi(texto: str, voz: str) -> None:
    seguro = texto.replace("'", "''")
    subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Add-Type -AssemblyName System.Speech; "
         "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
         f"$s.SelectVoice('{voz}'); $s.Speak('{seguro}')"],
        capture_output=True, timeout=90,
    )


def _tocar_bytes(dados: bytes) -> None:
    import io

    import sounddevice as sd
    import soundfile as sf

    audio, taxa = sf.read(io.BytesIO(dados), dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    sd.play(audio, taxa)
    sd.wait()


def audicionar_eleven(genero: str = "female", idioma: str = "pt",
                      quantas: int = 20) -> None:
    """Passeia pela biblioteca compartilhada da ElevenLabs.

    Sao milhares de vozes da comunidade, filtraveis por idioma e genero. E o
    acervo grande que nao existe no Edge, que tem so tres vozes pt-BR.

    O detalhe que faz isso valer a pena: cada voz vem com uma previa pronta
    (`preview_url`), e ouvir previa NAO GASTA CREDITO. Da para escutar cem
    vozes sem tirar um caractere da sua cota -- so a sintese de verdade cobra.
    """
    import requests

    if not config.ELEVEN_CHAVE:
        print("\n  Falta a chave da ElevenLabs.")
        print("  1. Crie a conta em https://elevenlabs.io (o plano gratis serve)")
        print("  2. Perfil -> API Keys -> copie a chave")
        print("  3. Ponha no .env:  ELEVENLABS_API_KEY=sk_...\n")
        return

    cabecalho = {"xi-api-key": config.ELEVEN_CHAVE}
    print(f"\n  Buscando vozes {genero} em '{idioma}' na biblioteca compartilhada...")
    try:
        resposta = requests.get(
            "https://api.elevenlabs.io/v1/shared-voices",
            headers=cabecalho,
            params={"gender": genero, "language": idioma,
                    "page_size": min(quantas, 100)},
            timeout=30,
        )
        resposta.raise_for_status()
        vozes = resposta.json().get("voices", [])
    except Exception as erro:  # noqa: BLE001
        print(f"  A biblioteca compartilhada falhou ({str(erro)[:90]}).")
        print("  Tentando as vozes da sua conta...")
        try:
            resposta = requests.get("https://api.elevenlabs.io/v1/voices",
                                    headers=cabecalho, timeout=30)
            resposta.raise_for_status()
            vozes = [v for v in resposta.json().get("voices", [])
                     if (v.get("labels") or {}).get("gender", genero) == genero]
        except Exception as erro2:  # noqa: BLE001
            print(f"  Tambem falhou: {str(erro2)[:120]}")
            return

    if not vozes:
        print("  Nenhuma voz encontrada com esse filtro.")
        return

    print(f"  {len(vozes)} vozes. Ouvindo as previas (nao gasta credito).")
    print("  Ctrl+C para parar.\n")

    escolhidas: list[tuple[str, str]] = []
    try:
        for n, voz in enumerate(vozes, 1):
            nome = voz.get("name", "?")
            vid = voz.get("voice_id", "")
            rotulos = voz.get("labels") or {}
            descricao = ", ".join(
                str(rotulos.get(c)) for c in ("accent", "age", "descriptive", "use_case")
                if rotulos.get(c)
            ) or voz.get("description", "") or ""
            print(f"  [{n:2d}]  {nome:<24} {descricao[:52]}")
            print(f"        id: {vid}")
            previa = voz.get("preview_url")
            if not previa:
                print("        (sem previa)")
                continue
            try:
                audio = requests.get(previa, timeout=30)
                audio.raise_for_status()
                _tocar_bytes(audio.content)
            except Exception as erro:  # noqa: BLE001
                print(f"        (previa falhou: {str(erro)[:60]})")
            escolhidas.append((nome, vid))
    except KeyboardInterrupt:
        print("\n  parado.")

    print("\n  Gostou de alguma? Ponha o id no .env:\n")
    print("      ORION_VOZ_MOTOR=elevenlabs")
    print("      ELEVENLABS_API_KEY=sk_...")
    print("      ORION_ELEVEN_VOZ=<o id da voz>\n")
    print("  Lembre da conta: o plano gratis da ~10 mil caracteres por mes,")
    print("  que a ~60 caracteres por resposta sao umas 160 falas.\n")


def audicionar(so_br: bool = True) -> None:
    import sounddevice as sd
    import soundfile as sf

    pasta = config.PASTA_LOGS / "vozes"
    pasta.mkdir(parents=True, exist_ok=True)
    texto = AMOSTRA.format(dono=config.DONO)

    vozes = asyncio.run(_vozes_edge(so_br))
    sapi = _vozes_sapi()

    print(f"\n  {len(vozes)} vozes do Edge (neurais, precisam de internet)")
    print(f"  {len(sapi)} vozes do Windows (offline, qualidade menor)")
    print(f"\n  Frase de teste:\n    \"{texto}\"\n")
    print("  Ctrl+C a qualquer momento para parar.\n")

    def tocar(caminho: Path) -> None:
        dados, taxa = sf.read(str(caminho), dtype="float32")
        sd.play(dados, taxa)
        sd.wait()

    numero = 0
    try:
        import edge_tts

        for nome, genero in vozes:
            numero += 1
            marca = " (padrao atual)" if nome == config.VOZ else ""
            print(f"  [{numero:2d}]  {nome:<34} {genero}{marca}")
            destino = pasta / f"{numero:02d}_{nome}.mp3"
            try:
                if not destino.exists():
                    com = edge_tts.Communicate(
                        texto, nome,
                        rate=config.VOZ_VELOCIDADE, pitch=config.VOZ_TOM,
                    )
                    asyncio.run(com.save(str(destino)))
                tocar(destino)
            except Exception as erro:  # noqa: BLE001
                print(f"        (falhou: {str(erro)[:70]})")

        for nome in sapi:
            numero += 1
            print(f"  [{numero:2d}]  {nome:<34} (Windows, offline)")
            _falar_sapi(texto, nome)
    except KeyboardInterrupt:
        print("\n  parado.")

    print(f"\n  Os arquivos ficaram em {pasta}")
    print("  Escolha uma e ponha no .env, por exemplo:\n")
    print("      ORION_VOZ=pt-BR-AntonioNeural")
    print("      ORION_VOZ_VELOCIDADE=+12%      (mais alto = mais rapido)")
    print("      ORION_VOZ_TOM=-4Hz             (negativo = mais grave)\n")


# ------------------------------------------------------- audicao das femininas
# O Edge tem exatamente TRES vozes pt-BR: Antonio, Francisca e Thalita. Duas
# femininas, entao a escolha aqui e curta -- o que amplia o leque sao as
# multilingues de outros locales, que falam portugues com um fio de sotaque.
#
# A velocidade importa tanto quanto a voz. A mesma Thalita a +12% soa eficiente
# e a +0% soa calma; e a diferenca que voce ouve primeiro, antes do timbre.
CANDIDATAS: list[tuple[str, str, str, str]] = [
    # rotulo             voz                                  velocidade  tom
    ("Thalita calma",    "pt-BR-ThalitaMultilingualNeural",   "+0%",   "+0Hz"),
    ("Thalita mais grave", "pt-BR-ThalitaMultilingualNeural", "-4%",   "-4Hz"),
    ("Francisca",        "pt-BR-FranciscaNeural",             "+0%",   "+0Hz"),
    ("Francisca suave",  "pt-BR-FranciscaNeural",             "-4%",   "-3Hz"),
    ("Ava (sotaque leve)", "en-US-AvaMultilingualNeural",     "+0%",   "+0Hz"),
    ("Vivienne (sotaque leve)", "fr-FR-VivienneMultilingualNeural", "+0%", "+0Hz"),
    ("Seraphina (sotaque leve)", "de-DE-SeraphinaMultilingualNeural", "+0%", "+0Hz"),
    ("Antonio, a antiga", "pt-BR-AntonioNeural",              "+12%",  "+0Hz"),
]


def audicionar_femininas() -> None:
    """Ouve so as candidatas a voz calma, ja nas velocidades certas.

    Diferente de --vozes, que passeia por tudo: aqui sao poucas opcoes, cada
    uma no ajuste em que faz sentido usar. Voce ouve oito e escolhe uma.
    """
    import asyncio as _asyncio

    import edge_tts
    import sounddevice as sd
    import soundfile as sf

    pasta = config.PASTA_TEMP / "audicao"
    pasta.mkdir(parents=True, exist_ok=True)
    texto = AMOSTRA.format(dono=config.DONO)

    print("\n" + "=" * 68)
    print("  A VOZ DELA")
    print("=" * 68)
    print(f"\n  Frase de teste:\n    \"{texto}\"\n")
    print("  Ctrl+C para parar no meio.\n")

    for numero, (rotulo, voz, velocidade, tom) in enumerate(CANDIDATAS, 1):
        atual = (voz == config.VOZ and velocidade == config.VOZ_VELOCIDADE
                 and tom == config.VOZ_TOM)
        print(f"  [{numero}]  {rotulo:<28} {velocidade:>5} {tom:>6}"
              f"{'   <- a de agora' if atual else ''}")
        destino = pasta / f"{numero}-{voz}-{velocidade}-{tom}.mp3"
        try:
            if not destino.exists() or destino.stat().st_size < 500:
                com = edge_tts.Communicate(texto, voz, rate=velocidade, pitch=tom)
                _asyncio.run(com.save(str(destino)))
            dados, taxa = sf.read(str(destino), dtype="float32")
            sd.play(dados, taxa)
            sd.wait()
        except KeyboardInterrupt:
            sd.stop()
            print("\n  parado.")
            break
        except Exception as erro:  # noqa: BLE001
            print(f"        (falhou: {str(erro)[:70]})")

    print("\n  Gostou de qual? Ponha as tres linhas no .env:\n")
    for numero, (rotulo, voz, velocidade, tom) in enumerate(CANDIDATAS, 1):
        print(f"  [{numero}] {rotulo}")
        print(f"      ORION_VOZ={voz}")
        print(f"      ORION_VOZ_VELOCIDADE={velocidade}")
        print(f"      ORION_VOZ_TOM={tom}")
    print("\n  Depois reinicie: schtasks /end /tn Orion & schtasks /run /tn Orion")
    print("  (o cache de falas se refaz sozinho, a voz nova invalida o antigo)\n")
