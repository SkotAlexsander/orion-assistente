"""Passa frases de verdade pelos reflexos, com os efeitos colaterais falsos.

Sem isso, testar "abre o youtube" abriria o YouTube -- e testar 30 frases
abriria 30 abas. Aqui trocamos as acoes por gravadores.

    .venv\\Scripts\\python.exe teste_reflexos.py
"""
from __future__ import annotations

from orion.brain import reflexos
from orion.skills import sistema, web

feito: list[str] = []

# ------------------------------------------------------- dubles de acao
web.abrir = lambda url: feito.append(f"abrir:{url}")
web.buscar_google = lambda t: feito.append(f"google:{t}")
web.buscar_youtube = lambda t: feito.append(f"youtube:{t}")
web.tocar_youtube = lambda t: feito.append(f"tocar:{t}")
sistema.definir_volume = lambda n: (feito.append(f"volume={n}"), max(0, min(100, n)))[1]
sistema.volume_atual = lambda: 50
sistema.ajustar_volume = lambda d: sistema.definir_volume(50 + d)
sistema.mudo = lambda x=None: (feito.append(f"mudo={x}"), bool(x))[1]
sistema.abrir_programa = lambda n: (feito.append(f"programa:{n}"),
                                    n.lower() in sistema.PROGRAMAS)[1]
sistema.fechar_programa = lambda n: (feito.append(f"fechar:{n}"), True)[1]
sistema.print_da_tela = lambda p: (feito.append("print"), p)[1]
sistema.bloquear_tela = lambda: feito.append("bloquear")
sistema.play_pause = lambda: (feito.append("play_pause"), True)[1]
sistema.proxima_faixa = lambda: (feito.append("proxima"), True)[1]
sistema.faixa_anterior = lambda: (feito.append("anterior"), True)[1]

# ------------------------------------------------------------- casos
# (frase, o que espero que aconteca ou None se deve ir para o Claude)
CASOS: list[tuple[str, str | None]] = [
    ("Abre o YouTube.",                    "abrir:https://www.youtube.com"),
    ("taylor, abre o gmail",               "abrir:https://mail.google.com"),
    ("entra no github",                    "abrir:https://github.com"),
    ("abre o mercado livre",               "abrir:https://www.mercadolivre.com.br"),
    ("abre o bloco de notas",              "programa:bloco de notas"),
    ("Pesquisa receita de bolo no Google", "google:receita de bolo"),
    ("procura gato engracado no youtube",  "youtube:gato engracado"),
    ("busca preco do dolar",               "google:preco do dolar"),
    ("toca Legiao Urbana",                 "tocar:Legiao Urbana"),
    ("aumenta o volume",                   "volume=65"),
    ("diminui o som",                      "volume=35"),
    ("volume para 30",                     "volume=30"),
    ("bota o volume no maximo",            "volume=100"),
    ("tira o som",                         "mudo=True"),
    ("fecha o spotify",                    "fechar:spotify"),
    ("tira um print da tela",              "print"),
    ("bloqueia a tela",                    "bloquear"),
    # midia -- tem que vir antes das buscas
    ("pausa",                              "play_pause"),
    ("pausa a musica",                     "play_pause"),
    ("continua",                           "play_pause"),
    ("toca de novo",                       "play_pause"),
    ("proxima musica",                     "proxima"),
    ("pula essa",                          "proxima"),
    ("volta a musica",                     "anterior"),
    ("que horas sao",                      None),   # responde, nao age
    ("que dia e hoje",                     None),
    ("oi",                                 None),
    ("obrigado",                           None),
    ("valeu",                              None),
    ("bom dia",                            None),
    ("boa noite",                          None),
    # estes TEM que cair no Claude -- sao tarefas, nao reflexos
    ("organiza minha pasta de downloads por tipo de arquivo", "CLAUDE"),
    ("resume o que eu escrevi no relatorio de ontem",         "CLAUDE"),
    ("cria um script que renomeia as fotos pela data",        "CLAUDE"),
    ("me explica o que e uma junction no windows",            "CLAUDE"),
]

FALAM = {"que horas sao", "que dia e hoje", "oi"}

print()
erros = 0
for frase, esperado in CASOS:
    feito.clear()
    resposta = reflexos.tentar(frase)

    if esperado == "CLAUDE":
        ok = resposta is None
        obtido = "-> Claude" if ok else f"reflexo: {feito or resposta.fala}"
    elif esperado is None:
        ok = resposta is not None and bool(resposta.fala) and not feito
        obtido = resposta.fala if resposta else "nao casou"
    else:
        ok = esperado in feito
        obtido = str(feito) if feito else ("nao casou" if resposta is None
                                           else f"falou: {resposta.fala}")

    erros += not ok
    print(f"  {'ok  ' if ok else 'ERRO'}  {frase:<52} {obtido}")

print(f"\n{len(CASOS) - erros}/{len(CASOS)} passaram\n")

# ------------------------------------------- despedir-se nao e desligar
# Isto derrubou o assistente duas vezes num mesmo dia. Um unico padrao juntava
# "tchau" com "desliga", e as duas coisas fechavam o PROGRAMA. Dizer tchau
# matava o atalho de teclado junto -- e no modo em que ela so atende pela
# tecla, uma despedida educada fazia o assistente inteiro desaparecer. Pior:
# o padrao aceitava "desliga" solto, que e o comeco de "desliga o som".
print("--- despedida acaba a conversa; so pedido explicito fecha o programa ---")
DESPEDIDAS = ["tchau", "ate mais", "falou", "era so isso", "pode ir"]
DESLIGAR = ["desliga voce", "pode desligar voce", "encerra o programa",
            "fecha o assistente", "sai de vez", "desligue voce"]
NEM_UM_NEM_OUTRO = ["desliga o som", "desliga o audio", "abaixa o volume",
                    "fecha o discord", "valeu", "obrigado"]

for frase in DESPEDIDAS:
    r = reflexos.tentar(frase)
    ok = r is not None and r.fim_de_conversa and not r.encerrar
    erros += not ok
    print(f"  {'ok  ' if ok else 'ERRO'}  {frase:<28} acaba a conversa")

for frase in DESLIGAR:
    r = reflexos.tentar(frase)
    ok = r is not None and r.encerrar
    erros += not ok
    print(f"  {'ok  ' if ok else 'ERRO'}  {frase:<28} fecha o programa")

for frase in NEM_UM_NEM_OUTRO:
    feito.clear()
    r = reflexos.tentar(frase)
    ok = r is None or (not r.encerrar and not r.fim_de_conversa)
    erros += not ok
    print(f"  {'ok  ' if ok else 'ERRO'}  {frase:<28} segue viva  {','.join(feito)}")

print(f"\n{'tudo passou' if not erros else str(erros) + ' erro(s)'}\n")
raise SystemExit(1 if erros else 0)
