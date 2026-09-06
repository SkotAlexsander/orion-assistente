"""Compara os modelos do Whisper na SUA CPU, com frases que voce realmente fala.

Escolher modelo por tabela de benchmark nao serve: quase todas medem GPU, e
aqui nao ha CUDA. O que decide e o par (segundos, erros) nesta maquina, com
comandos curtos de assistente -- que e um caso bem diferente de transcrever
uma reuniao de uma hora.

    .venv\\Scripts\\python.exe treinar_wake\\teste_whisper.py
    .venv\\Scripts\\python.exe treinar_wake\\teste_whisper.py --modelos small,medium
"""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
import time
import unicodedata
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

AQUI = Path(__file__).resolve().parent
AUDIOS = AQUI / "dados" / "frases_teste"

# O que voce fala com ele. Curtas, com nome proprio e termo de programa --
# exatamente onde o modelo pequeno costuma escorregar.
FRASES = [
    "Taylor abre o Discord e entra na call",
    "muta o meu microfone no Discord",
    "me lembra em quinze minutos de tirar o bolo do forno",
    "pesquisa no Google como configurar o WhatsApp Web",
    "que erro e esse que apareceu na tela",
    "organiza a pasta de downloads por tipo de arquivo",
    "aumenta o volume para setenta por cento",
    "abre o Visual Studio Code no projeto Jarvis",
]

VOZES = ["pt-BR-AntonioNeural", "pt-BR-FranciscaNeural",
         "pt-BR-ThalitaMultilingualNeural"]


def _limpo(texto: str) -> list[str]:
    sem = "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                  if unicodedata.category(c) != "Mn")
    return re.findall(r"[a-z0-9]+", sem)


def erro_de_palavras(esperado: str, obtido: str) -> float:
    """WER simples por distancia de edicao entre listas de palavras."""
    a, b = _limpo(esperado), _limpo(obtido)
    if not a:
        return 0.0
    d = np.arange(len(b) + 1)
    for i in range(1, len(a) + 1):
        anterior, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            atual = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1,
                       anterior + (a[i - 1] != b[j - 1]))
            anterior = atual
    return d[len(b)] / len(a)


async def _gerar() -> None:
    import edge_tts
    import soundfile as sf

    AUDIOS.mkdir(parents=True, exist_ok=True)
    for i, frase in enumerate(FRASES):
        destino = AUDIOS / f"f{i:02d}.wav"
        if destino.exists():
            continue
        mp3 = destino.with_suffix(".mp3")
        await edge_tts.Communicate(frase, VOZES[i % len(VOZES)]).save(str(mp3))
        audio, taxa = sf.read(str(mp3), dtype="float32")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        n = int(len(audio) * 16000 / taxa)
        audio = np.interp(np.linspace(0, len(audio) - 1, n),
                          np.arange(len(audio)), audio).astype(np.float32)
        with wave.open(str(destino), "wb") as arq:
            arq.setnchannels(1)
            arq.setsampwidth(2)
            arq.setframerate(16000)
            arq.writeframes(np.clip(audio * 32767, -32768, 32767)
                            .astype(np.int16).tobytes())
        mp3.unlink(missing_ok=True)


def ler(p: Path) -> np.ndarray:
    with wave.open(str(p), "rb") as arq:
        bruto = arq.readframes(arq.getnframes())
    return np.frombuffer(bruto, dtype=np.int16).astype(np.float32) / 32768.0


def principal() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", default="tiny,base,small,medium,large-v3-turbo")
    ap.add_argument("--com-contexto", action="store_true",
                    help="testa tambem com initial_prompt")
    args = ap.parse_args()

    print("\n  preparando as frases de teste...")
    asyncio.run(_gerar())
    audios = [(FRASES[i], ler(AUDIOS / f"f{i:02d}.wav")) for i in range(len(FRASES))]
    duracao = sum(len(a) for _, a in audios) / 16000
    print(f"  {len(audios)} frases, {duracao:.1f}s de audio no total\n")

    from faster_whisper import WhisperModel

    from orion import config

    contexto = config.WHISPER_CONTEXTO if hasattr(config, "WHISPER_CONTEXTO") else None

    print("  modelo            carrega   por frase    erro    exemplo do que errou")
    print("  " + "-" * 74)
    for nome in [m.strip() for m in args.modelos.split(",") if m.strip()]:
        try:
            t = time.time()
            modelo = WhisperModel(nome, device="cpu", compute_type="int8")
            carga = time.time() - t
        except Exception as erro:  # noqa: BLE001
            print(f"  {nome:<16}  FALHOU: {str(erro)[:44]}")
            continue

        tempos, erros, pior = [], [], ("", "")
        for esperado, audio in audios:
            t = time.time()
            segs, _ = modelo.transcribe(
                audio, language="pt", beam_size=1, vad_filter=True,
                condition_on_previous_text=False,
                initial_prompt=contexto if args.com_contexto else None,
            )
            obtido = " ".join(s.text.strip() for s in segs).strip()
            tempos.append(time.time() - t)
            e = erro_de_palavras(esperado, obtido)
            erros.append(e)
            if e >= max(erros):
                pior = (esperado, obtido)

        medio = float(np.mean(erros)) * 100
        exemplo = pior[1][:30] if medio > 0 else "(nada)"
        print(f"  {nome:<16} {carga:6.1f}s   {np.mean(tempos):6.2f}s   "
              f"{medio:5.1f}%    {exemplo}")
        del modelo

    print("\n  'erro' e a taxa de palavras trocadas. Abaixo de 5% ja e bom para")
    print("  comando de assistente; o que importa e nao errar nome de programa.\n")


if __name__ == "__main__":
    principal()
