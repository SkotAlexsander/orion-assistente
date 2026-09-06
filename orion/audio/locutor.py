"""Reconhece QUEM esta falando, para ele obedecer so a uma pessoa.

Usa o ECAPA-TDNN do WeSpeaker em ONNX (24 MB, roda no onnxruntime que ja
temos). O modelo transforma uma fala em 192 numeros -- a "impressao digital"
daquela voz -- e vozes da mesma pessoa caem perto umas das outras nesse
espaco. Comparar e so medir o angulo entre dois vetores.

O trabalho de verdade aqui foi a entrada. O modelo nao come audio: come fbank
de 80 dimensoes no formato do Kaldi, e errar um detalhe dessa conta (a janela
Povey, a pre-enfase, o piso do log) nao quebra nada visivelmente -- so entrega
embeddings ruins, e a verificacao passa a chutar. Por isso a implementacao
abaixo e conferida por um teste que separa 14 vozes conhecidas antes de a
gente confiar nela (treinar_wake/teste_locutor.py).
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from .. import config

log = logging.getLogger("orion.locutor")

MODELO = Path(__file__).resolve().parent.parent.parent / "assets" / "modelos" / "voz_ecapa.onnx"
PERFIL = Path(__file__).resolve().parent.parent.parent / "assets" / "perfil_voz.npz"

TAXA = 16000
JANELA = 400        # 25 ms
PASSO = 160         # 10 ms
NFFT = 512
N_MEL = 80
PRE_ENFASE = 0.97


def _mel(f: np.ndarray) -> np.ndarray:
    return 1127.0 * np.log(1.0 + f / 700.0)


def _mel_inv(m: np.ndarray) -> np.ndarray:
    return 700.0 * (np.exp(m / 1127.0) - 1.0)


def _banco_mel(baixa: float = 20.0, alta: float = 0.0) -> np.ndarray:
    """Filtros triangulares do Kaldi.

    O detalhe que erra facil: o triangulo e linear NA ESCALA MEL, e o peso de
    cada bin da FFT sai da posicao mel daquele bin. A construcao comum -- somar
    triangulos entre bins arredondados -- da um banco parecido de longe e
    diferente o bastante para o embedding perder a identidade da voz.
    """
    alta = alta if alta > 0 else TAXA / 2.0
    mel_baixa, mel_alta = float(_mel(np.array(baixa))), float(_mel(np.array(alta)))
    passo = (mel_alta - mel_baixa) / (N_MEL + 1)

    n_bins = NFFT // 2 + 1
    freq_bin = np.arange(n_bins) * (TAXA / NFFT)
    mel_bin = _mel(freq_bin)

    banco = np.zeros((N_MEL, n_bins), dtype=np.float32)
    for i in range(N_MEL):
        esq = mel_baixa + i * passo
        centro = mel_baixa + (i + 1) * passo
        dire = mel_baixa + (i + 2) * passo
        subida = (mel_bin - esq) / (centro - esq)
        descida = (dire - mel_bin) / (dire - centro)
        peso = np.minimum(subida, descida)
        banco[i] = np.where((mel_bin > esq) & (mel_bin < dire), peso, 0.0)
    return banco


_BANCO = _banco_mel()
# O WeSpeaker chama o fbank com window_type='hamming'. O padrao do Kaldi seria
# a janela Povey; usar a errada desloca o espectro o suficiente para as vozes
# deixarem de se separar -- foi o que o teste de locutor pegou aqui.
_JANELA = (0.54 - 0.46 * np.cos(
    2 * np.pi * np.arange(JANELA) / (JANELA - 1))).astype(np.float32)


def fbank(audio: np.ndarray) -> np.ndarray:
    """Audio float32 16 kHz -> (quadros, 80), no formato que o ECAPA espera.

    Usa a implementacao real do Kaldi (kaldi-native-fbank, 300 KB) em vez de
    uma reescrita. Eu tentei reescrever: sao umas trinta linhas de numpy e
    parecia simples. Errei tres detalhes em sequencia -- a janela, a forma dos
    filtros mel e o piso do log -- e nenhum deles da erro. O programa roda,
    devolve numeros, e a separacao entre vozes fica em 0,12 quando deveria ser
    0,5. Com a biblioteca de referencia isso deixa de ser um risco silencioso.
    """
    import kaldi_native_fbank as knf

    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if audio.size < JANELA:
        return np.zeros((0, N_MEL), dtype=np.float32)

    opcoes = knf.FbankOptions()
    opcoes.frame_opts.samp_freq = float(TAXA)
    opcoes.frame_opts.dither = 0.0
    opcoes.frame_opts.frame_length_ms = 25.0
    opcoes.frame_opts.frame_shift_ms = 10.0
    # o WeSpeaker chama o fbank com hamming, nao com a janela padrao do Kaldi
    opcoes.frame_opts.window_type = "hamming"
    opcoes.mel_opts.num_bins = N_MEL
    opcoes.use_energy = False

    extrator = knf.OnlineFbank(opcoes)
    # o Kaldi trabalha na escala de inteiro de 16 bits
    extrator.accept_waveform(float(TAXA), (audio.astype(np.float32) * 32768.0).tolist())
    extrator.input_finished()

    n = extrator.num_frames_ready
    if n == 0:
        return np.zeros((0, N_MEL), dtype=np.float32)
    saida = np.stack([extrator.get_frame(i) for i in range(n)]).astype(np.float32)
    # normalizacao por media (CMN): tira o efeito do microfone e da sala,
    # que e justamente o que NAO deve entrar na identidade da voz
    return saida - saida.mean(axis=0, keepdims=True)


class Locutor:
    """Compara vozes. Um vetor por fala, e o angulo entre eles decide."""

    def __init__(self) -> None:
        import onnxruntime as ort

        if not MODELO.exists():
            raise FileNotFoundError(f"modelo de voz nao encontrado: {MODELO}")
        opcoes = ort.SessionOptions()
        opcoes.log_severity_level = 3
        self._sessao = ort.InferenceSession(
            str(MODELO), sess_options=opcoes, providers=["CPUExecutionProvider"])
        self._entrada = self._sessao.get_inputs()[0].name

    def embutir(self, audio: np.ndarray) -> np.ndarray | None:
        """A impressao digital desta fala, normalizada. None se for curta demais."""
        # menos de meio segundo nao carrega identidade suficiente
        if audio.size < TAXA // 2:
            return None
        feats = fbank(audio)
        if feats.shape[0] < 25:
            return None
        vetor = self._sessao.run(None, {self._entrada: feats[None, ...]})[0][0]
        norma = np.linalg.norm(vetor)
        return (vetor / norma).astype(np.float32) if norma > 0 else None

    @staticmethod
    def parecenca(a: np.ndarray, b: np.ndarray) -> float:
        """Cosseno entre duas impressoes. 1 = identica, 0 = nada a ver."""
        return float(np.dot(a, b))


# ------------------------------------------------------------------ perfil
def salvar_perfil(vetores: list[np.ndarray], dono: str) -> Path:
    """Guarda a media das suas amostras -- e o 'quem e voce' do sistema.

    Guardamos tambem os vetores individuais: a media sozinha esconde o quanto
    a sua propria voz varia entre um dia e outro, e essa variacao e o que
    define um limiar honesto.
    """
    pilha = np.stack(vetores)
    media = pilha.mean(axis=0)
    media /= np.linalg.norm(media)
    PERFIL.parent.mkdir(parents=True, exist_ok=True)
    np.savez(PERFIL, media=media, amostras=pilha, dono=dono)
    log.info("perfil de voz salvo com %d amostras", len(vetores))
    return PERFIL


def carregar_perfil() -> dict | None:
    if not PERFIL.exists():
        return None
    try:
        dados = np.load(PERFIL, allow_pickle=False)
        return {"media": dados["media"], "amostras": dados["amostras"]}
    except Exception:  # noqa: BLE001
        log.warning("perfil de voz ilegivel; ignorando")
        return None


class Porteiro:
    """Decide se a voz que falou e a sua. Nunca levanta excecao."""

    def __init__(self) -> None:
        self.ativo = False
        self._locutor: Locutor | None = None
        self._media: np.ndarray | None = None
        if not config.SO_MINHA_VOZ:
            return
        perfil = carregar_perfil()
        if perfil is None:
            log.warning("SO_MINHA_VOZ ligado mas nao ha perfil; "
                        "rode: python -m orion --cadastrar-voz")
            return
        try:
            self._locutor = Locutor()
            self._media = perfil["media"]
            self.ativo = True
            log.info("porteiro de voz ativo (limiar %.2f)", config.VOZ_LIMIAR)
        except Exception:  # noqa: BLE001
            log.exception("nao consegui ligar o porteiro de voz")

    def e_voce(self, audio: np.ndarray) -> tuple[bool, float]:
        """(passou, parecenca). Sem porteiro, passa sempre."""
        if not self.ativo or self._locutor is None or self._media is None:
            return True, 1.0
        try:
            vetor = self._locutor.embutir(audio)
        except Exception:  # noqa: BLE001
            log.debug("falha ao medir a voz; deixando passar", exc_info=True)
            return True, 1.0
        if vetor is None:
            # curta demais para julgar: deixa passar em vez de trancar voce fora
            return True, 1.0
        nota = Locutor.parecenca(vetor, self._media)
        return nota >= config.VOZ_LIMIAR, nota
