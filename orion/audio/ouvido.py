"""O ouvido: um unico fluxo do microfone, aberto uma vez e compartilhado.

Abrir e fechar o dispositivo a cada comando custa uns 300 ms e as vezes o
Windows devolve o microfone ocupado. Entao mantemos UM stream sempre aberto e
os consumidores (o detector de wake word e o gravador) leem da mesma fila.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Iterator

import numpy as np
import sounddevice as sd

from .. import config

log = logging.getLogger("orion.ouvido")


def _achar_dispositivo(pedaco: str, avisar: bool = True) -> int | None:
    """Procura um microfone cujo nome contenha `pedaco`. None = o padrao.

    `avisar=False` para as checagens periodicas da supervisao, que perguntam
    o tempo todo se o preferido ja apareceu e encheriam o log de avisos.
    """
    if not pedaco:
        return None
    alvo = pedaco.lower()
    for indice, info in enumerate(sd.query_devices()):
        if info["max_input_channels"] > 0 and alvo in info["name"].lower():
            if avisar:
                log.info("microfone: %s", info["name"])
            return indice
    if avisar:
        log.warning("microfone %r nao encontrado; usando o padrao do Windows", pedaco)
    return None


def listar_microfones() -> list[tuple[int, str]]:
    return [
        (i, d["name"])
        for i, d in enumerate(sd.query_devices())
        if d["max_input_channels"] > 0
    ]


def rms(bloco: np.ndarray) -> float:
    """Volume medio do bloco. E o que decide se voce esta falando ou nao."""
    if bloco.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(bloco, dtype=np.float64))))


class ControleDeGanho:
    """Traz a sua voz para o volume que o resto do sistema espera ouvir.

    Sem isto voce precisa gritar, e a razao e menos obvia do que parece: nao e
    so que o sinal fica "fraco". O detector de wake word foi treinado com
    clipes normalizados entre 0,25 e 0,95 de pico. Uma fala que chega a 0,02
    nao e uma versao baixinha do que ele conhece -- e um ponto fora da
    distribuicao inteira de treino. Por isso falar baixo nao degrada aos
    poucos, simplesmente nao funciona.

    A regra que evita o efeito colateral classico (amplificar o silencio ate
    virar chiado, e o chiado disparar o detector): so aplica ganho quando o
    bloco esta claramente acima do ruido de fundo. Em silencio o ganho volta
    para 1 e o mundo fica quieto de novo.
    """

    def __init__(self, alvo: float = 0.14, ganho_maximo: float = 30.0) -> None:
        self.alvo = alvo
        self.ganho_maximo = ganho_maximo
        self.ganho = 1.0
        self.ruido = 0.002        # estimativa do piso de ruido da sala
        self.ultimo_ganho_util = 1.0

    def aplicar(self, bloco: np.ndarray) -> np.ndarray:
        nivel = rms(bloco)

        # O piso de ruido desce depressa e sobe devagar: assim uma tosse nao
        # o levanta, mas mudar de sala (ou ligar o ventilador) e acompanhado.
        if nivel < self.ruido:
            self.ruido += (nivel - self.ruido) * 0.25
        else:
            self.ruido += (nivel - self.ruido) * 0.0015
        self.ruido = max(self.ruido, 1e-5)

        tem_fala = nivel > self.ruido * 2.5 and nivel > 1e-4
        if tem_fala:
            desejado = min(self.ganho_maximo, self.alvo / max(nivel, 1e-6))
            # ataque rapido: a primeira silaba de "Orion" ja sai no volume certo
            self.ganho += (desejado - self.ganho) * 0.35
            self.ultimo_ganho_util = self.ganho
        else:
            # solta devagar, para nao cortar o fim das palavras nas pausas
            self.ganho += (1.0 - self.ganho) * 0.05

        self.ganho = float(np.clip(self.ganho, 1.0, self.ganho_maximo))
        return np.clip(bloco * self.ganho, -1.0, 1.0).astype(np.float32)


class Ouvido:
    def __init__(self) -> None:
        self._fila: "queue.Queue[np.ndarray]" = queue.Queue(maxsize=200)
        self._stream: sd.InputStream | None = None
        self._mudo = threading.Event()   # ligado enquanto o Orion fala
        self.nivel = 0.0                 # ultimo RMS, para a esfera
        # Quando chegou o ultimo bloco. E o unico jeito honesto de saber se o
        # microfone ainda esta vivo: um stream cujo dispositivo sumiu continua
        # "aberto" e nunca levanta erro -- so para de chamar o callback. Sem
        # este carimbo, o Orion ficaria surdo em silencio pelo resto do dia.
        self.ultimo_bloco = 0.0
        self.dispositivo = ""
        self._trava_abertura = threading.Lock()
        self.ganho = ControleDeGanho(alvo=config.GANHO_ALVO,
                                     ganho_maximo=config.GANHO_MAXIMO)

    # --------------------------------------------------------------- ciclo
    def abrir(self) -> None:
        with self._trava_abertura:
            if self._stream is not None:
                return
            indice = _achar_dispositivo(config.MICROFONE)
            self._stream = sd.InputStream(
                samplerate=config.TAXA_AMOSTRAGEM,
                blocksize=config.BLOCO_AUDIO,
                channels=1,
                dtype="float32",
                device=indice,
                callback=self._callback,
            )
            self._stream.start()
            self.ultimo_bloco = time.time()
            try:
                self.dispositivo = sd.query_devices(
                    indice if indice is not None else sd.default.device[0])["name"]
            except Exception:  # noqa: BLE001
                self.dispositivo = "padrao do Windows"
            log.info("microfone aberto a %d Hz", config.TAXA_AMOSTRAGEM)

    def fechar(self) -> None:
        with self._trava_abertura:
            if self._stream is None:
                return
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:  # noqa: BLE001
                log.debug("erro fechando o microfone", exc_info=True)
            self._stream = None

    def mudo_ha(self) -> float:
        """Segundos desde o ultimo bloco de audio. Cresce = ficou surdo."""
        return time.time() - self.ultimo_bloco if self.ultimo_bloco else 0.0

    def usando_preferido(self) -> bool:
        """Se o microfone aberto e o que voce escolheu no .env."""
        if not config.MICROFONE:
            return True
        return config.MICROFONE.lower() in (self.dispositivo or "").lower()

    @staticmethod
    def redetectar() -> None:
        """Faz o PortAudio enxergar aparelhos plugados depois do arranque.

        Sem isto, plugar o headset com o Orion ja rodando nao adianta: a lista
        de dispositivos e montada uma vez, na inicializacao da biblioteca, e
        nunca mais muda. E exatamente o caso de quem liga o computador, o Orion
        sobe sozinho, e so depois voce pluga o fone.
        """
        try:
            sd._terminate()
            sd._initialize()
        except Exception:  # noqa: BLE001
            log.debug("nao consegui reinicializar o PortAudio", exc_info=True)

    def preferido_apareceu(self) -> bool:
        """True quando o microfone do .env existe mas nao e o que esta aberto."""
        if not config.MICROFONE or self.usando_preferido():
            return False
        self.redetectar()
        return _achar_dispositivo(config.MICROFONE, avisar=False) is not None

    def reabrir(self, motivo: str) -> bool:
        """Fecha e abre de novo, redetectando o dispositivo.

        Chamado pela supervisao quando o audio para de chegar -- e tambem
        quando o microfone preferido reaparece (voce plugou o headset).
        """
        log.warning("reabrindo o microfone: %s", motivo)
        self.fechar()
        time.sleep(0.4)
        self.redetectar()   # sem isto, um aparelho plugado agora nao aparece
        try:
            self.abrir()
            self.limpar()
            log.info("microfone de volta: %s", self.dispositivo)
            return True
        except Exception as erro:  # noqa: BLE001
            log.error("nao consegui reabrir o microfone: %s", erro)
            return False

    def _callback(self, dados, quadros, tempo, status) -> None:  # noqa: ANN001, ARG002
        if status:
            log.debug("status do stream: %s", status)
        self.ultimo_bloco = time.time()
        bloco = dados[:, 0].copy()
        if config.GANHO_AUTOMATICO:
            bloco = self.ganho.aplicar(bloco)
        # o nivel publicado ja e o corrigido: e o que o detector e o gravador
        # veem, entao e o que a esfera deve desenhar
        self.nivel = rms(bloco)
        if self._mudo.is_set():
            return  # nao enfileira nada enquanto ele fala: evita se ouvir
        try:
            self._fila.put_nowait(bloco)
        except queue.Full:
            # consumidor atrasado: descarta o mais velho e segue
            try:
                self._fila.get_nowait()
                self._fila.put_nowait(bloco)
            except queue.Empty:
                pass

    # ------------------------------------------------------------- consumo
    def limpar(self) -> None:
        """Joga fora o audio acumulado. Usar antes de comecar a gravar."""
        while not self._fila.empty():
            try:
                self._fila.get_nowait()
            except queue.Empty:
                break

    def blocos(self, timeout: float = 1.0) -> Iterator[np.ndarray]:
        while True:
            try:
                yield self._fila.get(timeout=timeout)
            except queue.Empty:
                return

    def surdo(self, ligado: bool) -> None:
        """Tapa o ouvido enquanto o Orion fala, senao ele transcreve a si mesmo."""
        self._mudo.set() if ligado else self._mudo.clear()
        if not ligado:
            self.limpar()

    # ------------------------------------------------------------- gravacao
    def esvaziar_para_pre_roll(self, segundos: float = 1.5) -> list[np.ndarray]:
        """Tira da fila o que chegou enquanto ninguem estava lendo.

        Entre o vigia ouvir o nome e o gravador comecar a ler, passa meio
        segundo: subir a thread, e a conferencia do Whisper quando ligada.
        Esse meio segundo continua entrando na fila e era JOGADO FORA -- que e
        exatamente onde mora o "abre o" de "Taylor, abre o Discord" dito num
        folego so. Aqui ele e recuperado em vez de descartado.

        O teto existe porque a fila guarda ate 16 s: se o consumidor atrasou
        muito, o inicio dela e audio velho e sem relacao com o chamado.
        """
        blocos: list[np.ndarray] = []
        while True:
            try:
                blocos.append(self._fila.get_nowait())
            except queue.Empty:
                break
        cabe = max(1, int(segundos * config.TAXA_AMOSTRAGEM / config.BLOCO_AUDIO))
        return blocos[-cabe:]

    def gravar_fala(self, ao_nivel=None, espera: float | None = None,
                    aproveitar_fila: bool = False) -> np.ndarray | None:
        """Grava do inicio da fala ate voce parar. None se voce nao falou nada.

        Quem decide o que e fala aqui e o VAD, nao o volume. A diferenca
        aparece nos dois extremos, medidos com fala real nesta maquina:

            voce falando baixo      RMS 0,0034  -> volume diz silencio
                                                   VAD diz fala em 85% dos blocos
            ventilador ou musica    RMS 0,1499  -> volume diz FALA
                                                   VAD diz fala em 0% dos blocos

        Sao os dois sintomas que voce sente: ser cortado no meio da frase
        quando fala baixo, e ele gravar vinte segundos de nada quando tem
        barulho na sala. Sem VAD (modelo ausente ou VAD_LIGADO=false) o
        criterio volta a ser o volume, que e pior mas nunca deixa ele mudo.

        `ao_nivel(0..1)` alimenta a esfera a cada bloco.
        `espera` sobrescreve quanto tempo aguardar voce COMECAR a falar.
        `aproveitar_fila` usa o audio que ficou na fila desde o chamado em vez
        de descarta-lo. E o que salva o comeco do pedido quando o nome e a
        frase saem num folego so ("Taylor, abre o Discord").
        """
        import collections

        detector = None
        if config.VAD_LIGADO:
            from . import vad as _vad

            detector = _vad.obter()
            if detector is not None:
                detector.reiniciar()

        atrasados = self.esvaziar_para_pre_roll() if aproveitar_fila else []
        if not aproveitar_fila:
            self.limpar()
        agora = time.time()
        limite_inicio = agora + (config.ESPERA_FALA if espera is None else espera)
        # O silencio que ENCERRA e medido em audio, nao no relogio. Parece
        # detalhe e nao e: o Whisper e o Claude rodam nas outras threads desta
        # mesma maquina, e quando um deles segura a CPU por um segundo, o
        # relogio anda mas o audio nao. Contado pelo relogio, esse engasgo
        # vira "ele parou de falar" e a sua frase e cortada no meio.
        # Ja a espera do INICIO segue no relogio, porque ali a promessa e de
        # tempo real: "espero voce comecar por quatro segundos".
        por_bloco = config.BLOCO_AUDIO / config.TAXA_AMOSTRAGEM
        calado = 0.0
        gravado = 0.0
        voz_seguida = 0.0

        # Sobra guardada ANTES do inicio da fala. Sem ela o primeiro fonema se
        # perde: quando o detector percebe que voce comecou, voce ja falou uns
        # 100 ms -- e "abre" transcrito sem o "a" vira outra palavra.
        #
        # Ela precisa caber os 0,4 s de sobra MAIS o pedaco de fala exigido
        # para abrir a gravacao. Se coubesse so a sobra, o proprio trecho que
        # comprova que voce falou empurraria o comeco para fora da janela --
        # exatamente o que ela existe para nao deixar acontecer.
        sobra = 0.4 + config.VAD_MINIMO_FALA
        antes = collections.deque(
            maxlen=max(1, int(sobra * config.TAXA_AMOSTRAGEM / config.BLOCO_AUDIO)))

        pedacos: list[np.ndarray] = []
        falou = False

        # O que ficou na fila entra pelo mesmo caminho dos blocos novos: assim
        # o VAD ve o audio na ordem em que aconteceu, sem buraco na memoria
        # dele, e a fala que ja comecou continua sendo uma fala que comecou.
        def fluxo():
            for antigo_ in atrasados:
                yield antigo_
            yield from self.blocos(timeout=0.5)

        for bloco in fluxo():
            agora = time.time()
            volume = rms(bloco)
            if ao_nivel:
                # 0.14 de RMS ja e fala alta; acima disso satura em 1.0
                ao_nivel(min(1.0, volume / 0.14))

            if detector is not None:
                detector.alimentar(bloco)
                tem_voz = detector.falando
            else:
                tem_voz = volume >= config.LIMIAR_VOZ

            if gravado > config.GRAVACAO_MAXIMA:
                log.info("teto de %.0f s atingido", config.GRAVACAO_MAXIMA)
                break

            if not falou:
                # Um lampejo de voz nao abre gravacao. O VAD acerta o formato
                # do som, mas um estalo ou um trecho de ruido de banda larga
                # ainda pinta como fala por uma ou duas janelas de 32 ms --
                # visto num teste, ruido branco a RMS 0,15 rendeu 1,4 s de
                # gravacao. Exigir um pedaco continuo de fala custa nada: a
                # sobra de 0,4 s guardada em `antes` devolve o comeco inteiro.
                if tem_voz:
                    voz_seguida += por_bloco
                else:
                    voz_seguida = 0.0
                antes.append(bloco)
                if voz_seguida >= config.VAD_MINIMO_FALA:
                    falou = True
                    pedacos.extend(antes)
                elif agora > limite_inicio:
                    log.info("ninguem falou nada")
                    return None
                continue

            pedacos.append(bloco)
            gravado += por_bloco
            if not tem_voz:
                calado += por_bloco
                if calado >= config.SILENCIO_FIM:
                    break
            else:
                calado = 0.0

        if not pedacos:
            return None
        audio = np.concatenate(pedacos)
        duracao = len(audio) / config.TAXA_AMOSTRAGEM
        log.info("gravado: %.1f s%s", duracao,
                 "" if detector is not None else " (por volume, sem VAD)")
        # menos de meio segundo quase sempre e tosse, clique ou estalo
        return audio if duracao >= 0.45 else None
