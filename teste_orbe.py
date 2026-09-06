"""Abre so a esfera e passeia pelos estados. Serve para ver a cara do Orion
sem ligar microfone, Whisper nem Claude.

    .venv\\Scripts\\python.exe teste_orbe.py
"""
import math
import time

from orion.interface import Interface

ui = Interface()


def roteiro() -> None:
    time.sleep(1.5)
    passos = [
        ("repouso", "Esfera em repouso: respiracao lenta.", 3),
        ("ouvindo", "Ouvindo voce. A superficie reage a voz.", 5),
        ("pensando", "Processando o pedido...", 4),
        ("falando", "Respondendo. Note a ondulacao.", 5),
        ("erro", "Assim ele mostra que algo falhou.", 2.5),
        ("repouso", "", 3),
    ]
    inicio = time.time()
    for estado, legenda, duracao in passos:
        ui.estado(estado)
        if legenda:
            ui.legenda(legenda, "orion")
        fim = time.time() + duracao
        while time.time() < fim:
            t = time.time() - inicio
            # simula amplitude de voz nos estados que reagem ao audio
            if estado in ("ouvindo", "falando"):
                v = abs(math.sin(t * 3.1)) * 0.55 + abs(math.sin(t * 7.7)) * 0.3
            else:
                v = 0.0
            ui.nivel(v)
            time.sleep(0.05)
    ui.encerrar()


ui.criar(ao_acordar=lambda: print("clique na esfera"))
ui.rodar(roteiro)
