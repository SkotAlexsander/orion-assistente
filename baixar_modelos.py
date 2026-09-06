"""Baixa os modelos que nao ficam no repositorio.

Sao 64 MB de pesos de terceiros. Nao vao para o git por dois motivos: o
tamanho, e o fato de nao serem meus para redistribuir. Aqui eles vem da fonte
oficial, e o tamanho de cada um e conferido -- um download cortado pela metade
nao da erro, so devolve embeddings sem sentido depois.

    python baixar_modelos.py

Sem eles o assistente continua funcionando: o reconhecimento de voz e o de
rosto se desligam sozinhos e o resto segue igual.
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

DESTINO = Path(__file__).resolve().parent / "assets" / "modelos"

# (nome local, url, bytes esperados, para que serve)
MODELOS = [
    (
        "voz_ecapa.onnx",
        "https://huggingface.co/Wespeaker/wespeaker-ecapa-tdnn512-LM/"
        "resolve/main/voxceleb_ECAPA512_LM.onnx",
        24_861_931,
        "reconhecer a SUA voz (WeSpeaker ECAPA-TDNN, Apache 2.0)",
    ),
    (
        "face_deteccao_yunet.onnx",
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/"
        "models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        232_589,
        "achar o rosto na imagem (YuNet, do OpenCV Zoo)",
    ),
    (
        "face_reconhecimento_sface.onnx",
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/"
        "models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        38_696_353,
        "reconhecer o SEU rosto (SFace, do OpenCV Zoo)",
    ),
]


def baixar(nome: str, url: str, tamanho: int, para_que: str) -> bool:
    alvo = DESTINO / nome
    if alvo.exists() and alvo.stat().st_size == tamanho:
        print(f"  ja tenho   {nome}")
        return True

    print(f"  baixando   {nome}  ({tamanho/1e6:.1f} MB)")
    print(f"             {para_que}")
    parcial = alvo.with_suffix(alvo.suffix + ".parcial")
    try:
        with urllib.request.urlopen(url, timeout=120) as resposta, \
                parcial.open("wb") as arquivo:
            baixado = 0
            while pedaco := resposta.read(1 << 16):
                arquivo.write(pedaco)
                baixado += len(pedaco)
                if tamanho:
                    print(f"             {100*baixado/tamanho:5.1f}%",
                          end="\r", flush=True)
    except Exception as erro:  # noqa: BLE001
        print(f"             falhou: {str(erro)[:90]}")
        parcial.unlink(missing_ok=True)
        return False

    real = parcial.stat().st_size
    if tamanho and real != tamanho:
        # Um arquivo truncado nao levanta erro nenhum na hora de usar: o
        # onnxruntime ate carrega, e os embeddings saem errados em silencio.
        print(f"             tamanho errado: {real} em vez de {tamanho}")
        parcial.unlink(missing_ok=True)
        return False

    parcial.replace(alvo)
    print("             pronto                    ")
    return True


def principal() -> int:
    DESTINO.mkdir(parents=True, exist_ok=True)
    print(f"\n  Modelos em {DESTINO}\n")
    falhas = [nome for nome, url, tam, uso in MODELOS
              if not baixar(nome, url, tam, uso)]
    if falhas:
        print(f"\n  Faltaram: {', '.join(falhas)}")
        print("  Sem eles, biometria desligada; o resto funciona.\n")
        return 1
    print("\n  Todos no lugar.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
