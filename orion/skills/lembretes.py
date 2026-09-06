"""Lembretes e temporizadores.

"me lembra em dez minutos de tirar o bolo" e o tipo de coisa que nao vale
acordar um modelo de linguagem para resolver: e uma conta de somar e um
despertador. Fica tudo aqui, local e instantaneo.

Os lembretes vivem so enquanto o Orion estiver aberto -- e proposital. Um
lembrete que sobrevive a reinicializacao vira agenda, e agenda tem calendario
para isso.
"""
from __future__ import annotations

import datetime as dt
import logging
import re
import threading
import unicodedata
from dataclasses import dataclass, field
from typing import Callable

log = logging.getLogger("orion.lembretes")

# ------------------------------------------------------------------ tempo
UNIDADES = {
    "segundo": 1, "segundos": 1, "seg": 1, "segs": 1,
    "segundinho": 1, "segundinhos": 1,
    "minuto": 60, "minutos": 60, "min": 60, "mins": 60,
    # o diminutivo e como se fala de verdade: "me da um minutinho"
    "minutinho": 60, "minutinhos": 60,
    "hora": 3600, "horas": 3600, "h": 3600,
    "horinha": 3600, "horinhas": 3600,
}

NUMEROS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4,
    "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10,
    "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14,
    "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18,
    "dezenove": 19, "vinte": 20, "trinta": 30, "quarenta": 40,
    "quarenta e cinco": 45, "cinquenta": 50, "sessenta": 60, "noventa": 90,
}


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto)
                   if unicodedata.category(c) != "Mn")


def interpretar_duracao(texto: str) -> int | None:
    """Le "10 minutos", "meia hora", "uma hora e meia" e devolve segundos.

    A estrategia e reduzir tudo a um caminho so: primeiro os numeros por
    extenso viram digitos, depois so existe "<numero> <unidade>" para casar.
    Tentar casar palavra e digito no mesmo passe foi o que me fez perder a
    meia hora de "uma hora e meia" na primeira versao.

    None quando nao ha duracao nenhuma -- e assim que quem chama descobre que
    o pedido nao era de lembrete.
    """
    t = _sem_acento(texto.lower())

    # numeros por extenso -> digitos. Do maior para o menor, senao "quarenta"
    # comeria o "quarenta e cinco".
    for palavra in sorted(NUMEROS, key=len, reverse=True):
        t = re.sub(rf"\b{re.escape(palavra)}\b", str(NUMEROS[palavra]), t)

    total = 0
    achou = False

    # "meia hora" antes de tudo, senao o 30 nem existe para ser somado
    t = re.sub(r"\bmeia\s+horinha\b|\bmeia\s+hora\b", "30 minutos", t)

    # "1 hora e meia" -> 90 minutos. Consome o trecho para nao contar de novo.
    meia = re.search(r"\b(\d{1,3})\s*horas?\s+e\s+meia\b", t)
    if meia:
        total += int(meia.group(1)) * 3600 + 1800
        achou = True
        t = t[:meia.start()] + " " + t[meia.end():]

    for valor, unidade in re.findall(r"(\d{1,4})\s*([a-z]+)", t):
        segundos = UNIDADES.get(unidade)
        if segundos:
            total += int(valor) * segundos
            achou = True

    return total if achou and total > 0 else None


def falar_duracao(segundos: int) -> str:
    """Segundos -> "uma hora e vinte minutos", para ele repetir de volta."""
    if segundos < 60:
        return f"{segundos} segundos"
    minutos, resto_seg = divmod(segundos, 60)
    horas, minutos = divmod(minutos, 60)
    partes = []
    if horas:
        partes.append("uma hora" if horas == 1 else f"{horas} horas")
    if minutos:
        partes.append("um minuto" if minutos == 1 else f"{minutos} minutos")
    if not partes and resto_seg:
        partes.append(f"{resto_seg} segundos")
    return " e ".join(partes)


# --------------------------------------------------------------- a agenda
@dataclass
class Lembrete:
    quando: dt.datetime
    texto: str
    e_temporizador: bool = False
    _timer: threading.Timer | None = field(default=None, repr=False)

    def faltam(self) -> int:
        return max(0, int((self.quando - dt.datetime.now()).total_seconds()))


class Agenda:
    """Guarda os lembretes e dispara `ao_disparar(lembrete)` na hora certa."""

    def __init__(self, ao_disparar: Callable[[Lembrete], None]) -> None:
        self._ao_disparar = ao_disparar
        self._itens: list[Lembrete] = []
        self._trava = threading.Lock()

    def marcar(self, segundos: int, texto: str, temporizador: bool = False) -> Lembrete:
        item = Lembrete(
            quando=dt.datetime.now() + dt.timedelta(seconds=segundos),
            texto=texto.strip(),
            e_temporizador=temporizador,
        )
        timer = threading.Timer(segundos, self._disparar, args=(item,))
        timer.daemon = True
        item._timer = timer
        with self._trava:
            self._itens.append(item)
        timer.start()
        log.info("lembrete em %ds: %s", segundos, texto or "(temporizador)")
        return item

    def _disparar(self, item: Lembrete) -> None:
        with self._trava:
            if item in self._itens:
                self._itens.remove(item)
        try:
            self._ao_disparar(item)
        except Exception:  # noqa: BLE001
            log.exception("falhei ao disparar o lembrete")

    def listar(self) -> list[Lembrete]:
        with self._trava:
            return sorted(self._itens, key=lambda i: i.quando)

    def cancelar_todos(self) -> int:
        with self._trava:
            quantos = len(self._itens)
            for item in self._itens:
                if item._timer:
                    item._timer.cancel()
            self._itens.clear()
        return quantos
