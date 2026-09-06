"""Testa o que virou conversa: lembretes, memoria e continuidade.

Nao usa microfone nem Claude: troca a boca por um gravador de texto e o
cerebro por um duble. O que se testa aqui e o roteamento -- quem atende o
que, e o que ele responde.

    .venv\\Scripts\\python.exe teste_dialogo.py
"""
from __future__ import annotations

import time

from orion.app import Orion
from orion.skills import sistema

# nada de mexer no volume da maquina durante o teste
sistema.play_pause = lambda: True
sistema.proxima_faixa = lambda: True
sistema.faixa_anterior = lambda: True

dito: list[str] = []

orion = Orion(com_janela=False)
orion._vivo.set()
orion.falar = lambda texto: (dito.append(texto), setattr(orion, "ultima_fala", texto))[0]
# o cerebro nao entra neste teste: qualquer coisa que chegue nele e falha
orion._tarefa_longa = lambda texto: (dito.append(f"<<CLAUDE: {texto}>>"), True)[1]


def falar(pedido: str) -> str:
    dito.clear()
    orion.responder(pedido)
    return dito[-1] if dito else "(nada)"


falhas = 0


def conferir_variante(rotulo: str, obtido: str, chave: str) -> None:
    """Aceita QUALQUER uma das formas cadastradas para `chave`.

    Fixar o teste numa frase so seria fixar o Orion nela tambem -- e a
    variedade e justamente o que estamos testando.
    """
    from orion import falas as f

    ok = obtido in f.FORMAS[chave]
    global falhas
    falhas += not ok
    print(f"  {'ok  ' if ok else 'ERRO'}  {rotulo:<44} {obtido[:60]}")


def conferir(rotulo: str, obtido: str, deve_conter: str | None = None,
             nao_pode_conter: str | None = None) -> None:
    global falhas
    ok = True
    if deve_conter is not None:
        ok = ok and deve_conter.lower() in obtido.lower()
    if nao_pode_conter is not None:
        ok = ok and nao_pode_conter.lower() not in obtido.lower()
    falhas += not ok
    print(f"  {'ok  ' if ok else 'ERRO'}  {rotulo:<44} {obtido[:60]}")


print("\n--- lembretes ---")
conferir("me lembra em 10 minutos de tirar o bolo",
         falar("me lembra em 10 minutos de tirar o bolo"), "10 minutos")
conferir("  ...e o assunto ficou guardado?",
         orion.agenda.listar()[0].texto, "tirar o bolo")
conferir("temporizador de meia hora",
         falar("temporizador de meia hora"), "30 minutos")
conferir("quais lembretes eu tenho",
         falar("quais lembretes eu tenho"), "tirar o bolo")
conferir_variante("cancela os lembretes",
                  falar("cancela os lembretes"), "lembretes_cancelados")
conferir("  ...a agenda esvaziou?", str(len(orion.agenda.listar())), "0")
conferir_variante("quais lembretes (vazio)",
                  falar("quais lembretes eu tenho"), "sem_lembretes")

print("\n--- o lembrete dispara sozinho ---")
dito.clear()
orion.agenda.marcar(1, "beber agua")
time.sleep(1.6)
conferir("disparou e falou", dito[-1] if dito else "(nada)", "beber agua")

print("\n--- memoria: repete ---")
falar("que horas sao")
horas = orion.ultima_fala
conferir("repete", falar("repete"), horas)

print("\n--- o que NAO e lembrete tem que ir pro Claude ---")
conferir("me lembra de comprar pao (sem tempo)",
         falar("me lembra de comprar pao"), "CLAUDE")
conferir("conta uma piada",
         falar("conta uma piada"), "CLAUDE")

print("\n--- pedidos destrutivos passam por confirmacao ---")
conferir("apaga os temporarios -> e destrutivo",
         str(orion._e_destrutivo("apaga os arquivos temporarios")), "apagar")
conferir("organiza a pasta -> nao e destrutivo",
         str(orion._e_destrutivo("organiza minha pasta de downloads")), "None")

# respondendo NAO, o pedido nao pode chegar ao Claude
orion._confirmar = lambda pergunta: False
conferir("  recusado nao vai para o Claude",
         falar("apaga todos os prints antigos"), nao_pode_conter="CLAUDE")

# respondendo SIM, tem que seguir
orion._confirmar = lambda pergunta: True
conferir("  confirmado segue para o Claude",
         falar("apaga todos os prints antigos"), "CLAUDE")

print("\n--- continuidade: responder devolve se a conversa segue ---")
conferir("pergunta comum mantem a conversa", str(orion.responder("que horas sao")), "True")
conferir("tchau encerra a conversa", str(orion.responder("tchau")), "False")

print()
print("--- fala adiantada: o que ainda falta dizer ---")
# Ela comeca a falar antes de a resposta terminar de ser escrita. O risco mora
# aqui: errar esta conta faz ela repetir um pedaco ou -- pior -- nunca dizer a
# resposta.
_falta = Orion._que_falta
for _rot, _resp, _ditas, _esp in [
    ("nada foi falado ainda",
     "Abri o Discord e entrei na call.", [],
     "Abri o Discord e entrei na call."),
    ("falou tudo menos a ultima frase",
     "Primeira frase aqui. Segunda frase aqui. Terceira e ultima.",
     ["Primeira frase aqui.", "Segunda frase aqui."], "Terceira e ultima."),
    ("ja falou a resposta inteira",
     "So uma frase. E outra.", ["So uma frase. E outra."], ""),
    ("espaco a mais nao atrapalha",
     "Uma  frase.   Outra frase.", ["Uma frase."], "Outra frase."),
]:
    conferir(_rot, repr(_falta(_resp, _ditas)), repr(_esp))

# Divergiu: o que foi falado nao e o comeco da resposta. Tem de devolver None
# para quem chamou decidir -- e a decisao la e repetir, nunca emudecer.
conferir("divergencia devolve None",
         str(_falta("A resposta certa e esta.", ["Vou verificar isso."])), "None")

print(f"\n{'tudo passou' if not falhas else f'{falhas} falha(s)'}\n")
raise SystemExit(1 if falhas else 0)
