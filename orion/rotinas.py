"""Coisas que ela faz sozinha, na hora certa, sem ninguem pedir.

Os lembretes que ja existiam sao PONTUAIS e vivem na memoria do processo:
"me avisa em dez minutos". Fecha o programa, some tudo. Isso resolve um tipo
de pedido e nao resolve o outro -- "todo dia de manha me diz o que mudou no
projeto" nao e um lembrete, e uma rotina.

    todo dia as 8 da manha me diga o resumo das noticias
    toda segunda as 9 me diga o que ficou pendente da semana passada
    a cada 2 horas me lembra de levantar da cadeira

Tres coisas que aprendi a colocar aqui desde o comeco:

  - PRESENCA. Uma rotina que fala para uma sala vazia e pior que inutil: ela
    gasta dinheiro, some, e voce nunca soube que existiu. Por padrao a rotina
    ESPERA voce aparecer, e so desiste depois de algumas horas.
  - CUSTO. Cada rotina que acorda o cerebro custa. Uma rotina a cada 30 min
    que pergunta algo ao Claude sao 48 perguntas por dia. O painel mostra
    quantas vezes cada uma rodou, para esse numero nao crescer escondido.
  - IDEMPOTENCIA POR DIA. O relogio e conferido a cada meio minuto, entao sem
    marcar o que ja rodou a rotina das 8:00 dispararia varias vezes seguidas.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import unicodedata
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger("orion.rotinas")

ARQUIVO = Path(__file__).resolve().parent.parent / "assets" / "rotinas.json"

DIAS = {
    "segunda": 0, "seg": 0, "segundas": 0,
    "terca": 1, "ter": 1, "tercas": 1,
    "quarta": 2, "qua": 2, "quartas": 2,
    "quinta": 3, "qui": 3, "quintas": 3,
    "sexta": 4, "sex": 4, "sextas": 4,
    "sabado": 5, "sab": 5, "sabados": 5,
    "domingo": 6, "dom": 6, "domingos": 6,
}
NOME_DO_DIA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


@dataclass
class Rotina:
    nome: str
    pedido: str
    # "08:30" = todo dia; "08:30@0,2,4" = seg/qua/sex; "@30min" = a cada 30 min
    quando: str
    ligada: bool = True
    so_comigo_aqui: bool = True
    vezes: int = 0
    ultima: str = ""          # ISO da ultima vez que rodou

    # ------------------------------------------------------------- horario
    def _partes(self) -> tuple[str, str]:
        if "@" in self.quando:
            a, b = self.quando.split("@", 1)
            return a.strip(), b.strip()
        return self.quando.strip(), ""

    def e_intervalo(self) -> int | None:
        """Minutos entre execucoes, ou None se for por horario."""
        hora, extra = self._partes()
        if hora:
            return None
        m = re.match(r"^(\d+)\s*(min|h)$", extra)
        if not m:
            return None
        n = int(m.group(1))
        return n * 60 if m.group(2) == "h" else n

    def dias(self) -> set[int]:
        """Dias da semana em que vale. Vazio = todos."""
        _, extra = self._partes()
        if not extra or extra.endswith(("min", "h")):
            return set()
        try:
            return {int(x) for x in extra.split(",") if x != ""}
        except ValueError:
            return set()

    def horario(self) -> tuple[int, int] | None:
        hora, _ = self._partes()
        m = re.match(r"^(\d{1,2}):(\d{2})$", hora)
        if not m:
            return None
        return int(m.group(1)), int(m.group(2))

    # --------------------------------------------------------------- disparo
    def devida(self, agora: datetime) -> bool:
        """Chegou a hora? Nao considera presenca -- isso e do escalonador."""
        if not self.ligada:
            return False

        intervalo = self.e_intervalo()
        if intervalo is not None:
            if not self.ultima:
                return True
            try:
                passou = agora - datetime.fromisoformat(self.ultima)
            except ValueError:
                return True
            return passou >= timedelta(minutes=intervalo)

        alvo = self.horario()
        if alvo is None:
            return False
        dias = self.dias()
        if dias and agora.weekday() not in dias:
            return False
        # ja rodou hoje?
        if self.ultima[:10] == agora.date().isoformat():
            return False
        hora, minuto = alvo
        # Vale da hora marcada ate uma hora depois. A janela existe porque o
        # computador pode estar desligado as 8:00 em ponto -- ligando as 8:20,
        # a rotina da manha ainda faz sentido. Passou muito, nao faz mais.
        marcado = agora.replace(hour=hora, minute=minuto, second=0, microsecond=0)
        return marcado <= agora < marcado + timedelta(hours=1)

    def descrever(self) -> str:
        intervalo = self.e_intervalo()
        if intervalo is not None:
            if intervalo % 60 == 0 and intervalo >= 60:
                h = intervalo // 60
                return f"a cada {h} hora" + ("s" if h > 1 else "")
            return f"a cada {intervalo} minutos"
        alvo = self.horario()
        if alvo is None:
            return self.quando
        quando = f"{alvo[0]:02d}:{alvo[1]:02d}"
        dias = self.dias()
        if not dias:
            return f"todo dia às {quando}"
        nomes = [NOME_DO_DIA[d] for d in sorted(dias)]
        return f"{', '.join(nomes)} às {quando}"


class Rotinas:
    """Guarda as rotinas e dispara na hora. Nunca levanta excecao."""

    def __init__(self, ao_disparar=None, esta_presente=None) -> None:
        """`ao_disparar(rotina)` executa o pedido. `esta_presente()` diz se
        vale a pena falar agora -- None quer dizer "nao sei", e nao sei conta
        como presente: e melhor falar a toa do que emudecer por engano."""
        self._ao_disparar = ao_disparar
        self._esta_presente = esta_presente
        self.lista: list[Rotina] = []
        self._trava = threading.Lock()
        self._vivo = threading.Event()
        # Rotina que chegou a hora mas voce nao estava: nome -> quando venceu
        self._esperando: dict[str, float] = {}
        self.carregar()

    # ------------------------------------------------------------- arquivo
    def carregar(self) -> None:
        if not ARQUIVO.exists():
            return
        try:
            dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
            with self._trava:
                self.lista = [Rotina(**d) for d in dados]
            log.info("%d rotinas carregadas", len(self.lista))
        except Exception:  # noqa: BLE001
            log.warning("rotinas.json ilegivel; comecando vazio", exc_info=True)

    def salvar(self) -> None:
        try:
            ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
            with self._trava:
                dados = [asdict(r) for r in self.lista]
            ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False, indent=2),
                               encoding="utf-8")
        except OSError:
            log.warning("nao consegui salvar as rotinas")

    # -------------------------------------------------------------- edicao
    def somar(self, rotina: Rotina) -> Rotina:
        with self._trava:
            # mesmo nome substitui, em vez de duplicar
            self.lista = [r for r in self.lista if r.nome != rotina.nome]
            self.lista.append(rotina)
        self.salvar()
        log.info("rotina %r: %s", rotina.nome, rotina.descrever())
        return rotina

    def remover(self, pedaco: str) -> int:
        alvo = _sem_acento(pedaco)
        with self._trava:
            antes = len(self.lista)
            self.lista = [r for r in self.lista
                          if alvo not in _sem_acento(r.nome)
                          and alvo not in _sem_acento(r.pedido)]
            saiu = antes - len(self.lista)
        if saiu:
            self.salvar()
        return saiu

    def listar(self) -> list[Rotina]:
        with self._trava:
            return list(self.lista)

    # ------------------------------------------------------------ vigilancia
    def comecar(self) -> None:
        if self._vivo.is_set():
            return
        self._vivo.set()
        threading.Thread(target=self._laco, name="rotinas", daemon=True).start()
        log.info("escalonador de rotinas ligado (%d rotinas)", len(self.lista))

    def parar(self) -> None:
        self._vivo.clear()

    def _laco(self) -> None:
        while self._vivo.is_set():
            try:
                self._uma_volta(datetime.now())
            except Exception:  # noqa: BLE001 -- rotina nunca derruba o resto
                log.debug("falha no laco de rotinas", exc_info=True)
            for _ in range(60):        # meio minuto, saindo rapido se pedirem
                if not self._vivo.is_set():
                    return
                time.sleep(0.5)

    def _uma_volta(self, agora: datetime) -> None:
        for rotina in self.listar():
            venceu = rotina.devida(agora)
            if venceu:
                self._esperando.setdefault(rotina.nome, time.time())
            if rotina.nome not in self._esperando:
                continue

            if rotina.so_comigo_aqui and not self._tem_alguem():
                # Espera voce aparecer. Depois de PACIENCIA_PRESENCA horas a
                # rotina perde o sentido -- o resumo da manha as seis da tarde
                # nao serve para nada -- e ai ela e descartada em silencio.
                if time.time() - self._esperando[rotina.nome] > 3 * 3600:
                    log.info("rotina %r vencida sem voce aparecer; pulando",
                             rotina.nome)
                    self._esperando.pop(rotina.nome, None)
                    self._marcar(rotina, agora)
                continue

            self._esperando.pop(rotina.nome, None)
            self._marcar(rotina, agora)
            if self._ao_disparar:
                threading.Thread(target=self._disparar_seguro, args=(rotina,),
                                 daemon=True).start()

    def _disparar_seguro(self, rotina: Rotina) -> None:
        try:
            log.info("rotina %r disparou", rotina.nome)
            self._ao_disparar(rotina)
        except Exception:  # noqa: BLE001
            log.exception("rotina %r falhou", rotina.nome)

    def _marcar(self, rotina: Rotina, agora: datetime) -> None:
        with self._trava:
            for r in self.lista:
                if r.nome == rotina.nome:
                    r.ultima = agora.isoformat(timespec="seconds")
                    r.vezes += 1
        self.salvar()

    def _tem_alguem(self) -> bool:
        if self._esta_presente is None:
            return True
        try:
            resposta = self._esta_presente()
        except Exception:  # noqa: BLE001
            return True
        return True if resposta is None else bool(resposta)


# ------------------------------------------------------------- interpretacao
# "todo dia as 8 me diga o resumo" -> Rotina. Os padroes sao separados de
# proposito: um so, gigante, fica impossivel de ler e de consertar.
_TODO_DIA = re.compile(
    r"^(todo dia|todos os dias|diariamente|toda manha|toda noite|toda tarde)\s*"
    r"(,)?\s*(as|a|de)?\s*(?P<hora>\d{1,2})(:(?P<min>\d{2}))?\s*"
    r"(da manha|da tarde|da noite|horas?|h)?\s*[,:]?\s*(?P<pedido>.+)$")

_DIA_SEMANA = re.compile(
    r"^(toda|todas as|as)\s+(?P<dia>segundas?|tercas?|quartas?|quintas?|"
    r"sextas?|sabados?|domingos?)\s*(,)?\s*(as|a)?\s*"
    r"(?P<hora>\d{1,2})(:(?P<min>\d{2}))?\s*"
    r"(da manha|da tarde|da noite|horas?|h)?\s*[,:]?\s*(?P<pedido>.+)$")

_INTERVALO = re.compile(
    r"^(a cada|de)\s+(?P<n>\d+)\s*(?P<unidade>minutos?|min|horas?|h)\s*[,:]?\s*"
    r"(?P<pedido>.+)$")


def _ajustar_hora(hora: int, texto: str) -> int:
    """'as 8 da noite' e 20, nao 8. Sem o complemento, 8 e 8.

    A faixa da tarde vai ate SETE de proposito. No relogio a tarde acaba as
    18h, mas ninguem marca nada dizendo "as dezenove"; diz "sete da tarde", e
    quer dizer 19h. Cortar em seis fazia "as sete da tarde" virar sete da
    manha -- doze horas de erro, calado.
    """
    if "da tarde" in texto and 1 <= hora <= 7:
        return hora + 12
    if "da noite" in texto and 1 <= hora <= 11:
        return hora + 12
    return hora


# Como as pessoas encostam o pedido na rotina. Sai do NOME, fica no PEDIDO:
# "me diga o resumo" e um prompt melhor que "o resumo", mas e um nome pior.
_ENCOSTO = re.compile(
    r"^(me\s+)?(diga|diz|fala|fale|avisa|avise|lembra|lembre|mostra|mostre|"
    r"manda|mande|traz|traga)\s+(me\s+)?(de\s+|do\s+|da\s+|o\s+|a\s+)?")


def _nome_curto(pedido: str) -> str:
    """Um nome legivel para a rotina, sem o 'me diga' na frente."""
    limpo = _ENCOSTO.sub("", pedido).strip()
    return (limpo or pedido)[:40]


def interpretar(frase: str) -> Rotina | None:
    """Le uma frase falada e devolve a rotina, ou None se nao for uma."""
    chave = _sem_acento(re.sub(r"\s+", " ", frase).strip(" .,!?"))

    m = _INTERVALO.match(chave)
    if m:
        n = int(m.group("n"))
        minutos = n * 60 if m.group("unidade").startswith("h") else n
        if minutos < 5:
            minutos = 5      # abaixo disso vira metralhadora
        pedido = m.group("pedido").strip()
        return Rotina(nome=_nome_curto(pedido), pedido=pedido, quando=f"@{minutos}min")

    m = _DIA_SEMANA.match(chave)
    if m:
        dia = DIAS.get(m.group("dia"), DIAS.get(m.group("dia").rstrip("s")))
        if dia is None:
            return None
        hora = _ajustar_hora(int(m.group("hora")), chave)
        minuto = int(m.group("min") or 0)
        pedido = m.group("pedido").strip()
        return Rotina(nome=_nome_curto(pedido), pedido=pedido,
                      quando=f"{hora:02d}:{minuto:02d}@{dia}")

    m = _TODO_DIA.match(chave)
    if m:
        hora = _ajustar_hora(int(m.group("hora")), chave)
        minuto = int(m.group("min") or 0)
        pedido = m.group("pedido").strip()
        return Rotina(nome=_nome_curto(pedido), pedido=pedido,
                      quando=f"{hora:02d}:{minuto:02d}")

    return None
