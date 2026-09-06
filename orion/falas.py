"""O jeito de falar do Orion.

Timbre bom nao salva um assistente que responde "Abrindo YouTube." identico
pela quinquagesima vez -- e exatamente essa repeticao que denuncia a maquina.
Aqui cada resposta tem varias formas, e ele nao repete a ultima que usou.

O sorteio evita a anterior de proposito: sortear puro repete com frequencia
alta demais para quem usa o dia inteiro.

Tres coisas moram aqui:
  FORMAS      as varias maneiras de dizer a mesma coisa
  saudacao()  o cumprimento que depende da hora
  frase()     o sorteio, com os campos preenchidos
"""
from __future__ import annotations

import datetime as dt
import random

# chave -> formas de dizer a mesma coisa. {alvo}, {n} e {resto} sao
# preenchidos na hora da chamada.
FORMAS: dict[str, list[str]] = {
    # ------------------------------------------------------------ navegacao
    "abrindo": [
        "Abrindo {alvo}.",
        "{alvo}, na tela.",
        "Pode deixar.",
        "Abrindo.",
        "La vai.",
        "Ja abri.",
        "Ta aberto.",
        "Feito, {alvo} aberto.",
        "Abrindo aqui.",
    ],
    "buscando": [
        "Buscando {alvo}.",
        "Procurando por {alvo}.",
        "Ja pesquisei {alvo}.",
        "Olha ai o resultado.",
        "Buscando.",
        "Deixa eu ver o que tem sobre {alvo}.",
        "Achei uns resultados.",
    ],
    "buscando_youtube": [
        "Procurando {alvo} no YouTube.",
        "{alvo}, no YouTube.",
        "Achei uns resultados de {alvo}.",
        "Olha ai.",
        "Ta na tela.",
    ],
    "tocando": [
        "Tocando {alvo}.",
        "Colocando {alvo}.",
        "{alvo}, saindo.",
        "Boa escolha.",
        "Ja vai tocar.",
        "Botei pra tocar.",
    ],

    # --------------------------------------------------------------- sistema
    "volume": [
        "Volume em {n}.",
        "{n}.",
        "Pronto, {n}.",
        "Ajustado.",
        "Ta em {n} agora.",
    ],
    "mudo": [
        "Mudo.",
        "Silencio.",
        "Cortei o som.",
        "Sem som.",
    ],
    "som_de_volta": [
        "Som de volta.",
        "Voltou.",
        "Pronto, com som.",
        "Ligado de novo.",
    ],
    "fechei": [
        "Fechei {alvo}.",
        "{alvo} fechado.",
        "Pronto, fechei.",
        "Ja era.",
        "Fechado.",
    ],
    "nao_achei": [
        "Nao achei nada chamado {alvo} aberto.",
        "Nao tem nenhum {alvo} rodando aqui.",
        "Nao encontrei {alvo}.",
        "{alvo}? Nao vejo isso aberto.",
    ],
    "print": [
        "Print salvo como {alvo}.",
        "Capturei a tela.",
        "Print feito.",
        "Ta salvo.",
    ],
    "midia": [
        "Feito.",
        "Pronto.",
        "Ok.",
        "",           # as vezes o certo e nao falar nada: voce ja ouviu mudar
        "",
    ],

    # -------------------------------------------------------------- conversa
    "presente": [
        "Estou aqui, {alvo}.",
        "Pois nao.",
        "Oi, {alvo}.",
        "Aqui.",
        "Diga.",
        "Estou ouvindo.",
        "Oi.",
        "Fala.",
        "Oi, {alvo}. Pode falar.",
        "To aqui.",
        "Sim?",
        "Que que foi?",
        "Escutando.",
    ],
    "tchau": [
        "Ate mais.",
        "Ate logo, {alvo}.",
        "Falou.",
        "Ate.",
        "Ate mais, {alvo}.",
        "Qualquer coisa e so chamar.",
    ],
    "de_nada": [
        "De nada.",
        "Imagina.",
        "Disponha.",
        "Tranquilo.",
        "Por nada.",
        "Sempre que precisar.",
    ],
    "nada_ouvido": [
        "Nao entendi.",
        "Nao peguei.",
        "Como?",
        "Repete?",
        "Nao consegui entender.",
        "Fala de novo?",
        "Nao consegui te ouvir direito.",
        "Perdi o que voce falou.",
        "Diz de novo?",
    ],
    "nao_e_voce": [
        "Essa voz nao e a sua.",
        "So obedeco ao {alvo}.",
        "Nao reconheci a voz.",
        "Voce nao e o {alvo}.",
    ],
    "nao_te_vejo": [
        "Nao estou te vendo na camera.",
        "Nao vejo voce ai, {alvo}.",
        "So atendo quando te vejo.",
    ],
    "guardei": [
        "Anotado.",
        "Guardei.",
        "Vou lembrar disso.",
        "Ta anotado.",
        "Certo, memorizei.",
    ],
    "olhando": [
        "Deixa eu ver a tela.",
        "Olhando aqui.",
        "Ja vejo.",
        "Peraí, vou olhar.",
        "Deixa eu dar uma olhada.",
    ],
    "cancelado": [
        "Ok, nao fiz nada.",
        "Cancelado.",
        "Deixa quieto entao.",
        "Nao mexi em nada.",
        "Tudo bem, parei.",
    ],
    "erro": [
        "Alguma coisa quebrou aqui dentro.",
        "Deu ruim de um jeito que eu nao previ.",
        "Falhei nessa. O log deve dizer o porque.",
        "Isso ai quebrou. Da uma olhada no log.",
    ],

    # ---------------------------------------------------------- tarefa longa
    # Dito NA HORA, antes de mandar para o Claude. Sem isso, ficam 2 ou 3
    # segundos de silencio total entre voce falar e ele responder -- e nesse
    # vazio a gente sempre acha que o assistente nao ouviu.
    "pensando": [
        "Deixa eu ver.",
        "Um segundo.",
        "Ja vejo isso.",
        "Peraí.",
        "Deixa comigo.",
        "Certo, vendo aqui.",
        "Um instante.",
        "Ta.",
        "So um momento.",
        "Ja te falo.",
        "Deixa eu olhar isso.",
        "Certo.",
    ],
    "aguarde": [
        "Isso vai demorar um pouco. Te aviso quando terminar.",
        "E mais longo do que parecia. Eu te chamo no fim.",
        "Pode ir fazendo outra coisa, eu aviso.",
        "Vou trabalhar nisso. Te aviso quando acabar.",
        "Beleza, isso leva um tempo. Ja volto.",
    ],
    "terminei": [
        "Terminei aquilo.",
        "Pronto, acabei.",
        "Aquela tarefa terminou.",
        "Ficou pronto.",
        "Acabei o que voce pediu.",
    ],

    # ------------------------------------------------------------- lembretes
    "lembrete_marcado": [
        "Marcado para daqui a {alvo}.",
        "Combinado, te aviso em {alvo}.",
        "Ta anotado. {alvo}.",
        "Daqui a {alvo}, eu chamo.",
    ],
    "lembrete_disparou": [
        "Lembrete: {alvo}.",
        "Voce pediu para eu lembrar: {alvo}.",
        "Ta na hora de {alvo}.",
        "Olha o lembrete: {alvo}.",
    ],
    "tempo_acabou": [
        "Acabou o tempo.",
        "Deu o tempo.",
        "Os {alvo} acabaram.",
        "Terminou.",
    ],
    "sem_lembretes": [
        "Nao tem nenhum lembrete marcado.",
        "Nada marcado.",
        "Sua agenda comigo esta vazia.",
    ],
    "lembretes_cancelados": [
        "Cancelei tudo.",
        "Apaguei os lembretes.",
        "Pronto, nada mais marcado.",
    ],

    # ---------------------------------------------------------------- estado
    # Ela fala de si no FEMININO. Trocar a voz para masculina exige mexer
    # aqui tambem -- "Taylor pronto" com voz de mulher e o tipo de detalhe
    # que quebra a ilusao no primeiro segundo do dia.
    "online": [
        "{alvo} online.",
        "{alvo} de pe.",
        "Prontinha, {alvo} aqui.",
        "{alvo} no ar.",
        "{alvo} pronta.",
        "Bom, estou aqui.",
        "No ar.",
    ],
}

# Cumprimentos por faixa do dia. O nome dele responder "bom dia" as onze da
# noite e o tipo de detalhe que estraga a ilusao de estar falando com alguem.
SAUDACOES = {
    "madrugada": ["Boa madrugada.", "Ainda acordado?", "Boa noite.", "Oi."],
    "manha": ["Bom dia.", "Bom dia, {alvo}.", "Dia.", "Bom dia! Tudo certo?"],
    "tarde": ["Boa tarde.", "Boa tarde, {alvo}.", "Tarde.", "Boa tarde! Diga."],
    "noite": ["Boa noite.", "Boa noite, {alvo}.", "Noite.", "Boa noite! Fala."],
}

_ultima: dict[str, str] = {}


def _sortear(chave: str, opcoes: list[str]) -> str:
    """Sorteia evitando repetir o que saiu da ultima vez nesta mesma chave."""
    if len(opcoes) > 1:
        candidatas = [f for f in opcoes if f != _ultima.get(chave)] or opcoes
    else:
        candidatas = opcoes
    escolhida = random.choice(candidatas)
    _ultima[chave] = escolhida
    return escolhida


def periodo(agora: dt.datetime | None = None) -> str:
    hora = (agora or dt.datetime.now()).hour
    if hora < 5:
        return "madrugada"
    if hora < 12:
        return "manha"
    if hora < 18:
        return "tarde"
    return "noite"


def saudacao(nome_do_dono: str, agora: dt.datetime | None = None) -> str:
    faixa = periodo(agora)
    return _sortear(f"saudacao_{faixa}", SAUDACOES[faixa]).format(alvo=nome_do_dono)


def frase(chave: str, **campos: object) -> str:
    """Sorteia uma forma de dizer `chave`, evitando repetir a anterior."""
    formas = FORMAS.get(chave)
    if not formas:
        return ""
    escolhida = _sortear(chave, formas)
    try:
        return escolhida.format(**campos)
    except (KeyError, IndexError):
        # a forma sorteada pede um campo que nao veio: cai na primeira,
        # que por convencao usa todos os campos
        return formas[0].format(**campos)
