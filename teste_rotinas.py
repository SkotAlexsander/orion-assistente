"""As rotinas disparam na hora certa, uma vez só, e esperam você aparecer.

Data e hora é onde bug se esconde: a rotina que dispara duas vezes, a das
8 da noite que roda às 8 da manhã, a que fala para uma sala vazia. Nenhuma
dessas aparece testando à mão — você espera um dia e descobre.

    .venv/Scripts/python.exe teste_rotinas.py
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from orion.rotinas import Rotina, Rotinas, interpretar  # noqa: E402

falhas = 0


def conferir(rotulo: str, obtido, esperado) -> None:
    global falhas
    ok = obtido == esperado
    falhas += not ok
    print(f"  {'ok  ' if ok else 'FALHA'}  {rotulo:<52} {obtido}")
    if not ok:
        print(f"          esperava {esperado!r}")


def em(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


print("\n--- entender o que foi falado ---")
# O PEDIDO fica como foi falado: "me diga o resumo" é um prompt melhor para o
# cérebro do que "o resumo". Quem perde o encosto é o NOME da rotina.
casos = [
    ("todo dia as 8 me diga o resumo das noticias", "08:00", "me diga o resumo das noticias"),
    ("todo dia as 8:30 da manha me diz o que mudou", "08:30", "me diz o que mudou"),
    ("todo dia as 8 da noite me lembra de fechar tudo", "20:00", "me lembra de fechar tudo"),
    ("todo dia as 7 da tarde me avisa", "19:00", "me avisa"),
    ("toda segunda as 9 me diga o que ficou pendente", "09:00@0", "me diga o que ficou pendente"),
    ("todas as sextas as 18 faz o backup", "18:00@4", "faz o backup"),
    ("a cada 2 horas me lembra de levantar", "@120min", "me lembra de levantar"),
    ("a cada 30 minutos confere o email", "@30min", "confere o email"),
]
for frase, quando, pedido in casos:
    r = interpretar(frase)
    conferir(frase[:50], r.quando if r else None, quando)
    if r:
        conferir("   -> pedido", r.pedido, pedido)

print("\n--- o que NAO e rotina tem de passar direto ---")
for frase in ["abre o youtube", "que horas sao", "me lembra em dez minutos de tomar agua",
              "toca uma musica"]:
    conferir(frase, interpretar(frase), None)

print("\n--- o nome perde o 'me diga'; o pedido não ---")
_r = interpretar("todo dia as 8 me diga o resumo das noticias")
conferir("nome curto", _r.nome, "resumo das noticias")
conferir("pedido como falado", _r.pedido, "me diga o resumo das noticias")

print("\n--- a tarde vai até as sete ---")
conferir("6 da tarde", interpretar("todo dia as 6 da tarde x").quando, "18:00")
conferir("7 da tarde (ninguém diz 'dezenove')",
         interpretar("todo dia as 7 da tarde x").quando, "19:00")
conferir("8 da manha continua 8", interpretar("todo dia as 8 da manha x").quando, "08:00")

print("\n--- intervalo minimo: nada de metralhadora ---")
r = interpretar("a cada 1 minuto me avisa")
conferir("'a cada 1 minuto' vira 5", r.quando if r else None, "@5min")

print("\n--- dispara na hora, e SO UMA VEZ ---")
r = Rotina(nome="manha", pedido="resumo", quando="08:00")
conferir("07:59 ainda nao", r.devida(em("2026-09-07T07:59:00")), False)
conferir("08:00 dispara", r.devida(em("2026-09-07T08:00:00")), True)
conferir("08:45 ainda vale (PC ligou tarde)", r.devida(em("2026-09-07T08:45:00")), True)
conferir("09:30 ja passou da janela", r.devida(em("2026-09-07T09:30:00")), False)

r.ultima = "2026-09-07T08:00:00"
conferir("ja rodou hoje: nao repete", r.devida(em("2026-09-07T08:20:00")), False)
conferir("no dia seguinte volta a valer", r.devida(em("2026-09-08T08:00:00")), True)

print("\n--- dia da semana ---")
r = Rotina(nome="semana", pedido="pendencias", quando="09:00@0")   # segunda
conferir("segunda 09:00 dispara", r.devida(em("2026-09-07T09:00:00")), True)
conferir("terca 09:00 nao", r.devida(em("2026-09-08T09:00:00")), False)

print("\n--- intervalo ---")
r = Rotina(nome="postura", pedido="levanta", quando="@30min")
conferir("nunca rodou: dispara", r.devida(em("2026-09-07T10:00:00")), True)
r.ultima = "2026-09-07T10:00:00"
conferir("29 min depois, ainda nao", r.devida(em("2026-09-07T10:29:00")), False)
conferir("30 min depois, dispara", r.devida(em("2026-09-07T10:30:00")), True)

print("\n--- desligada nao dispara ---")
r = Rotina(nome="x", pedido="y", quando="08:00", ligada=False)
conferir("rotina desligada", r.devida(em("2026-09-07T08:00:00")), False)

print("\n--- espera voce aparecer antes de falar para a sala vazia ---")
disparadas: list[str] = []
presente = {"sim": False}
agenda = Rotinas(ao_disparar=lambda r: disparadas.append(r.nome),
                 esta_presente=lambda: presente["sim"])
agenda.lista = [Rotina(nome="manha", pedido="resumo", quando="08:00",
                       so_comigo_aqui=True)]
agenda.salvar = lambda: None      # nao escrever no disco durante o teste

agenda._uma_volta(em("2026-09-07T08:00:00"))
conferir("sala vazia: segura", len(disparadas), 0)
conferir("  mas ficou esperando", "manha" in agenda._esperando, True)

presente["sim"] = True
agenda._uma_volta(em("2026-09-07T08:05:00"))
import time as _t
_t.sleep(0.3)
conferir("voce apareceu: dispara", disparadas, ["manha"])

print("\n--- 'nao sei se tem alguem' conta como tem ---")
disparadas.clear()
agenda2 = Rotinas(ao_disparar=lambda r: disparadas.append(r.nome),
                  esta_presente=lambda: None)
agenda2.lista = [Rotina(nome="z", pedido="w", quando="08:00")]
agenda2.salvar = lambda: None
agenda2._uma_volta(em("2026-09-07T08:00:00"))
_t.sleep(0.3)
conferir("sem camera, nao emudece", disparadas, ["z"])

print("\n--- descrever em portugues falavel ---")
conferir("diaria", Rotina("a", "b", "08:00").descrever(), "todo dia às 08:00")
conferir("dia da semana", Rotina("a", "b", "09:00@0").descrever(), "segunda às 09:00")
conferir("intervalo em horas", Rotina("a", "b", "@120min").descrever(), "a cada 2 horas")
conferir("intervalo em minutos", Rotina("a", "b", "@30min").descrever(), "a cada 30 minutos")

print(f"\n  {'tudo passou' if not falhas else str(falhas) + ' falha(s)'}\n")
raise SystemExit(1 if falhas else 0)
