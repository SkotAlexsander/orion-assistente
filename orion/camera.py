"""Ve se voce esta na frente do PC, pela camera.

Usa o que ja vem no OpenCV: YuNet acha o rosto (227 KB) e SFace transforma o
rosto em 128 numeros (37 MB). Comparar dois rostos e medir o angulo entre dois
vetores, igual ao que fazemos com a voz. Tudo local -- nenhuma imagem sai da
maquina, e nenhuma e gravada em disco.

A camera NAO fica ligada o tempo todo. Ela e aberta so quando alguem chama, e
fechada logo depois: alem de nao esquentar a webcam a toa, e o que impede o
Orion de ser uma camera de vigilancia acesa no seu quarto o dia inteiro.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import numpy as np

from . import config

log = logging.getLogger("orion.camera")

MODELOS = Path(__file__).resolve().parent.parent / "assets" / "modelos"
DETECTOR = MODELOS / "face_deteccao_yunet.onnx"
RECONHECEDOR = MODELOS / "face_reconhecimento_sface.onnx"
PERFIL = Path(__file__).resolve().parent.parent / "assets" / "perfil_rosto.npz"

LARGURA, ALTURA = 640, 480


class Olho:
    """Abre a camera, acha rostos e devolve a impressao de cada um."""

    def __init__(self) -> None:
        import cv2

        if not DETECTOR.exists() or not RECONHECEDOR.exists():
            raise FileNotFoundError(
                f"modelos de rosto faltando em {MODELOS}. "
                "Baixe-os com: python -m orion --baixar-modelos")
        self._cv2 = cv2
        self._detector = cv2.FaceDetectorYN.create(
            str(DETECTOR), "", (LARGURA, ALTURA),
            score_threshold=0.85, nms_threshold=0.3, top_k=5)
        self._reconhecedor = cv2.FaceRecognizerSF.create(str(RECONHECEDOR), "")
        self._trava = threading.Lock()

    def _abrir(self):
        cv2 = self._cv2
        camera = cv2.VideoCapture(config.CAMERA_INDICE, cv2.CAP_DSHOW)
        if not camera.isOpened():
            camera = cv2.VideoCapture(config.CAMERA_INDICE)
        if not camera.isOpened():
            return None
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, LARGURA)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, ALTURA)
        return camera

    def olhar(self, quadros: int = 6) -> list[np.ndarray]:
        """Liga a camera, olha alguns quadros e devolve as impressoes achadas.

        Varios quadros porque o primeiro costuma sair escuro: a webcam leva
        uns instantes para ajustar exposicao, e um rosto subexposto vira uma
        impressao ruim que so atrapalha.
        """
        with self._trava:
            camera = self._abrir()
            if camera is None:
                log.warning("nao consegui abrir a camera %d", config.CAMERA_INDICE)
                return []
            achadas: list[np.ndarray] = []
            try:
                for n in range(quadros):
                    ok, quadro = camera.read()
                    if not ok or quadro is None:
                        continue
                    if n < 2:
                        continue  # descarta os primeiros, ainda ajustando
                    achadas.extend(self._rostos_do_quadro(quadro))
            finally:
                camera.release()
            return achadas

    def _rostos_do_quadro(self, quadro) -> list[np.ndarray]:  # noqa: ANN001
        altura, largura = quadro.shape[:2]
        self._detector.setInputSize((largura, altura))
        _, faces = self._detector.detect(quadro)
        if faces is None:
            return []
        saida = []
        for face in faces:
            try:
                alinhado = self._reconhecedor.alignCrop(quadro, face)
                vetor = self._reconhecedor.feature(alinhado)[0].astype(np.float32)
                norma = np.linalg.norm(vetor)
                if norma > 0:
                    saida.append(vetor / norma)
            except Exception:  # noqa: BLE001
                continue
        return saida

    @staticmethod
    def parecenca(a: np.ndarray, b: np.ndarray) -> float:
        return float(np.dot(a, b))


# ------------------------------------------------------------------ perfil
def salvar_perfil(vetores: list[np.ndarray]) -> Path:
    pilha = np.stack(vetores)
    media = pilha.mean(axis=0)
    media /= np.linalg.norm(media)
    PERFIL.parent.mkdir(parents=True, exist_ok=True)
    np.savez(PERFIL, media=media, amostras=pilha)
    log.info("perfil de rosto salvo com %d amostras", len(vetores))
    return PERFIL


def carregar_perfil() -> dict | None:
    if not PERFIL.exists():
        return None
    try:
        dados = np.load(PERFIL, allow_pickle=False)
        return {"media": dados["media"], "amostras": dados["amostras"]}
    except Exception:  # noqa: BLE001
        return None


class Presenca:
    """Responde 'e voce que esta ai?'. Nunca levanta excecao."""

    def __init__(self) -> None:
        self.ativo = False
        self._olho: Olho | None = None
        self._media: np.ndarray | None = None
        self._ultima_resposta = (False, 0.0, 0.0)   # (era voce, nota, quando)
        if not config.CAMERA_LIGADA:
            return
        perfil = carregar_perfil()
        if perfil is None:
            log.warning("camera ligada mas sem perfil de rosto; "
                        "rode: python -m orion --cadastrar-rosto")
            return
        try:
            self._olho = Olho()
            self._media = perfil["media"]
            self.ativo = True
            log.info("reconhecimento de rosto ativo (limiar %.2f)",
                     config.ROSTO_LIMIAR)
        except Exception:  # noqa: BLE001
            log.exception("nao consegui ligar a camera")

    def voce_esta_ai(self, cache: float = 0.0) -> tuple[bool, float]:
        """(e voce, parecenca do melhor rosto visto).

        `cache` reaproveita uma resposta recente: olhar custa ~0,6 s e ligar a
        camera a cada frase de uma conversa seria absurdo.
        """
        if not self.ativo or self._olho is None or self._media is None:
            return False, 0.0
        era, nota, quando = self._ultima_resposta
        if cache > 0 and time.time() - quando < cache:
            return era, nota
        try:
            rostos = self._olho.olhar()
        except Exception:  # noqa: BLE001
            log.debug("falha ao olhar", exc_info=True)
            return False, 0.0
        if not rostos:
            self._ultima_resposta = (False, 0.0, time.time())
            return False, 0.0
        melhor = max(Olho.parecenca(r, self._media) for r in rostos)
        era = melhor >= config.ROSTO_LIMIAR
        self._ultima_resposta = (era, melhor, time.time())
        log.info("camera: %s (parecenca %.2f, %d rosto(s))",
                 "e voce" if era else "nao e voce", melhor, len(rostos))
        return era, melhor
