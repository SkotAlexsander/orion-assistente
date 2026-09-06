"""A boca do Orion: texto -> fala, com fila para nada sair por cima de nada.

Usa o edge-tts (vozes neurais da Microsoft, gratuitas e boas em PT-BR).
Precisa de internet. Se falhar, cai no sintetizador do proprio Windows (SAPI),
que e feio mas nunca deixa o assistente mudo.
"""
from __future__ import annotations

import asyncio
import logging
import queue
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable

from . import config

log = logging.getLogger("orion.voz")

_fila: "queue.Queue[str | None]" = queue.Queue()
_worker: threading.Thread | None = None
_falando = threading.Event()
_silenciar = threading.Event()
# funcao que recebe a amplitude (0..1) durante a fala -- e o que alimenta a esfera
_medidor: "Callable[[float], None] | None" = None


def definir_medidor(funcao: "Callable[[float], None] | None") -> None:
    """Liga a boca na esfera: cada bloco tocado vira amplitude na tela."""
    global _medidor
    _medidor = funcao


def _sintetizar_edge(texto: str, destino: Path) -> None:
    """Vozes neurais da Microsoft. Gratis, precisam de internet."""
    import edge_tts

    async def _run() -> None:
        com = edge_tts.Communicate(
            texto,
            config.VOZ,
            rate=config.VOZ_VELOCIDADE,
            pitch=config.VOZ_TOM,
        )
        await com.save(str(destino))

    asyncio.run(_run())


def _sintetizar_eleven(texto: str, destino: Path) -> None:
    """ElevenLabs. A melhor qualidade que da para ter hoje, e a mais rapida.

    Nao uso a biblioteca oficial de proposito: sao duas chamadas HTTP simples,
    e uma dependencia a menos e uma coisa a menos para quebrar.
    """
    import requests

    if not config.ELEVEN_CHAVE:
        raise RuntimeError("falta a chave: ELEVENLABS_API_KEY no .env")
    if not config.ELEVEN_VOZ:
        raise RuntimeError("falta o id da voz: rode `python -m orion --vozes`")

    resposta = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{config.ELEVEN_VOZ}",
        headers={"xi-api-key": config.ELEVEN_CHAVE, "Content-Type": "application/json"},
        json={
            "text": texto,
            "model_id": config.ELEVEN_MODELO,
            "voice_settings": {
                "stability": config.ELEVEN_ESTABILIDADE,
                "similarity_boost": config.ELEVEN_SEMELHANCA,
                "style": config.ELEVEN_ESTILO,
                "use_speaker_boost": True,
            },
        },
        timeout=30,
    )
    if resposta.status_code == 401:
        raise RuntimeError("chave da ElevenLabs recusada")
    if resposta.status_code == 429:
        raise RuntimeError("cota da ElevenLabs esgotada neste mes")
    resposta.raise_for_status()
    destino.write_bytes(resposta.content)


MOTORES = {
    "edge": _sintetizar_edge,
    "elevenlabs": _sintetizar_eleven,
}


def _sintetizar(texto: str, destino: Path) -> None:
    motor = MOTORES.get(config.VOZ_MOTOR)
    if motor is None:
        raise RuntimeError(f"motor de voz desconhecido: {config.VOZ_MOTOR!r}")
    motor(texto, destino)


def _tocar(caminho: Path) -> None:
    """Toca em blocos de ~50 ms, medindo o volume de cada um.

    Tocar de uma vez com sd.play() seria mais curto, mas ai a esfera nao teria
    de onde tirar a amplitude: e este RMS por bloco que faz a superficie
    ondular no ritmo exato do que ele esta dizendo.
    """
    import numpy as np
    import sounddevice as sd
    import soundfile as sf

    dados, taxa = sf.read(str(caminho), dtype="float32")
    if dados.ndim > 1:
        dados = dados.mean(axis=1)

    quadro = max(256, int(taxa * 0.05))
    with sd.OutputStream(samplerate=taxa, channels=1, dtype="float32") as saida:
        for inicio in range(0, len(dados), quadro):
            if _silenciar.is_set():
                break
            bloco = dados[inicio:inicio + quadro]
            saida.write(bloco)
            if _medidor is not None:
                volume = float(np.sqrt(np.mean(np.square(bloco, dtype=np.float64))))
                try:
                    _medidor(min(1.0, volume / 0.22))
                except Exception:  # noqa: BLE001
                    pass
    if _medidor is not None:
        try:
            _medidor(0.0)
        except Exception:  # noqa: BLE001
            pass


def _fallback_sapi(texto: str) -> None:
    """Plano B: a voz nativa do Windows. Sem internet, sem dependencia."""
    seguro = texto.replace("'", "''")
    subprocess.run(
        [
            "powershell", "-NoProfile", "-Command",
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Speak('{seguro}')",
        ],
        capture_output=True,
        timeout=60,
    )


# ------------------------------------------------------------------- cache
# As respostas de reflexo sao um conjunto FECHADO e conhecido: "Abrindo.",
# "Pode deixar.", "Deixa eu ver." Nao ha razao para pagar 1,5 s de sintese
# toda vez que ele diz uma frase que ja disse ontem.
#
# Medido aqui: o edge-tts leva ~1,4 s para qualquer frase, e quase tudo isso e
# conexao, nao geracao -- por isso quebrar em frases so ajudou 33%. O cache
# ataca o problema certo: essas frases nunca mais passam pela rede.
PASTA_CACHE = config.PASTA_TEMP / "falas"


def _assinatura_voz() -> str:
    """Identifica a voz atual. Trocar de voz precisa invalidar o cache."""
    import hashlib

    marca = f"{config.VOZ_MOTOR}|{config.VOZ}|{config.VOZ_VELOCIDADE}|{config.VOZ_TOM}"
    if config.VOZ_MOTOR == "elevenlabs":
        marca += f"|{config.ELEVEN_VOZ}|{config.ELEVEN_MODELO}"
    return hashlib.sha1(marca.encode()).hexdigest()[:10]


def _caminho_cache(texto: str) -> Path:
    import hashlib

    chave = hashlib.sha1(texto.strip().encode("utf-8")).hexdigest()[:16]
    return PASTA_CACHE / _assinatura_voz() / f"{chave}.mp3"


def _limpar_cache_antigo() -> None:
    """Joga fora o cache das vozes que nao sao mais a dela.

    Cada voz tem a sua pasta, pela assinatura. Trocar de voz -- que agora se
    faz com uma linha no .env -- deixava a pasta antiga inteira no disco para
    sempre, e ninguem volta la para apagar.
    """
    atual = _assinatura_voz()
    if not PASTA_CACHE.exists():
        return
    for pasta in PASTA_CACHE.iterdir():
        if not pasta.is_dir() or pasta.name == atual:
            continue
        try:
            for arquivo in pasta.iterdir():
                arquivo.unlink()
            pasta.rmdir()
            log.info("cache da voz antiga descartado (%s)", pasta.name)
        except OSError:
            log.debug("nao consegui limpar %s", pasta.name)


def preparar_cache(frases: list[str]) -> int:
    """Sintetiza antes da hora as frases que ele repete. Roda no aquecimento."""
    _limpar_cache_antigo()
    prontas = 0
    for frase in frases:
        destino = _caminho_cache(frase)
        if destino.exists() and destino.stat().st_size > 500:
            prontas += 1
            continue
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            _sintetizar(frase, destino)
            prontas += 1
        except Exception:  # noqa: BLE001 -- cache e luxo, nunca obrigacao
            log.debug("nao consegui pre-sintetizar %r", frase[:40])
    log.info("cache de falas: %d de %d prontas", prontas, len(frases))
    return prontas


def dividir(texto: str) -> list[str]:
    """Quebra a resposta em pedacos que podem ser sintetizados em paralelo.

    O ganho e no tempo ate a PRIMEIRA palavra. Sintetizando a resposta inteira,
    voce ouve silencio enquanto o servico gera tudo; quebrando em frases, a
    primeira comeca a tocar enquanto as outras ainda estao sendo geradas.

    Fragmentos curtos sao colados no vizinho de proposito: cada pedaco custa
    uma ida ao servico, e uma frase de tres palavras nao paga essa viagem --
    alem de a emenda entre dois audios curtos soar picotada.
    """
    import re as _re

    partes = [p.strip() for p in _re.split(r"(?<=[.!?:])\s+", texto) if p.strip()]
    if not partes:
        return []

    juntas: list[str] = []
    for parte in partes:
        if juntas and (len(parte) < 25 or len(juntas[-1]) < 25):
            juntas[-1] = f"{juntas[-1]} {parte}"
        else:
            juntas.append(parte)
    return juntas


def _falar_texto(texto: str) -> None:
    """Sintetiza e toca, com uma frase sendo gerada enquanto a outra toca."""
    # Ja falou isso antes? Entao nem toca na rede.
    pronta = _caminho_cache(texto)
    if pronta.exists() and pronta.stat().st_size > 500:
        _tocar(pronta)
        return

    partes = dividir(texto)
    if len(partes) <= 1:
        with tempfile.TemporaryDirectory(dir=config.PASTA_TEMP) as tmp:
            mp3 = Path(tmp) / "fala.mp3"
            _sintetizar(texto, mp3)
            _tocar(mp3)
        return

    from concurrent.futures import ThreadPoolExecutor

    with tempfile.TemporaryDirectory(dir=config.PASTA_TEMP) as tmp:
        pasta = Path(tmp)

        def preparar(indice_parte):  # noqa: ANN001
            i, parte = indice_parte
            destino = pasta / f"p{i:02d}.mp3"
            _sintetizar(parte, destino)
            return destino

        # Duas de cada vez: enquanto a primeira toca, a segunda ja esta
        # pronta e a terceira em producao. Mais que isso so somaria conexoes
        # simultaneas ao servico, sem ganho -- o gargalo passa a ser o audio.
        with ThreadPoolExecutor(max_workers=2) as pool:
            for futuro in [pool.submit(preparar, (i, p))
                           for i, p in enumerate(partes)]:
                if _silenciar.is_set():
                    break
                _tocar(futuro.result())


def _loop() -> None:
    while True:
        texto = _fila.get()
        if texto is None:
            break
        _silenciar.clear()
        _falando.set()
        try:
            if config.VOZ_MOTOR == "sapi":
                _fallback_sapi(texto)
                continue
            _falar_texto(texto)
        except Exception as erro:  # noqa: BLE001 — a voz nunca pode derrubar o app
            log.warning("edge-tts falhou (%s), usando a voz do Windows", erro)
            try:
                _fallback_sapi(texto)
            except Exception:  # noqa: BLE001
                log.exception("nem o SAPI funcionou; seguindo mudo")
        finally:
            _falando.clear()
            _fila.task_done()


def iniciar() -> None:
    global _worker
    if _worker and _worker.is_alive():
        return
    _worker = threading.Thread(target=_loop, name="voz", daemon=True)
    _worker.start()


def falar(texto: str) -> None:
    """Enfileira uma fala. Nao bloqueia."""
    texto = (texto or "").strip()
    if not texto:
        return
    log.info("falando: %s", texto[:120])
    if not config.FALAR:
        print(f"[{config.NOME}] {texto}")
        return
    iniciar()
    _fila.put(texto)


def falar_e_esperar(texto: str, timeout: float = 60.0) -> None:
    falar(texto)
    if config.FALAR:
        _fila.join()


def calar() -> None:
    """Corta a fala atual e esvazia a fila. Para quando voce muda de ideia."""
    _silenciar.set()
    while not _fila.empty():
        try:
            _fila.get_nowait()
            _fila.task_done()
        except queue.Empty:
            break


def esta_falando() -> bool:
    return _falando.is_set()
