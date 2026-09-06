"""Reflexos: o que o Orion resolve sozinho, em milissegundos.

A ideia e simples e vale muito na pratica: "abre o YouTube" nao merece uma
chamada de modelo de linguagem. Aqui ficam os pedidos frequentes, resolvidos
por expressao regular. O que nao casar com nada aqui desce para o Claude.

Cada tratador devolve o que o Orion deve FALAR, ou None se nao for o caso.
"""
from __future__ import annotations

import logging
import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Callable

from .. import config
from .. import falas
from ..skills import sistema, web

log = logging.getLogger("orion.reflexos")


@dataclass
class Resposta:
    fala: str
    # Fecha o PROGRAMA. Reservado para quem pede isso com todas as letras.
    encerrar: bool = False
    # Fecha so a CONVERSA: ela para de escutar e volta a esperar ser chamada.
    # A separacao entre os dois nao e detalhe. Enquanto "tchau" fechava o
    # programa, dizer tchau matava o atalho de teclado junto -- e no modo em
    # que ela so atende pela tecla, isso e o assistente inteiro desaparecendo
    # por causa de uma despedida educada.
    fim_de_conversa: bool = False
    calar: bool = False


def _sem_acento(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )


# "Taylor, abre o youtube" -> "abre o youtube". O nome sai do config para nao
# ficar preso ao que ele se chamava quando isto foi escrito -- ja trocou duas
# vezes, e a proxima troca deve custar so uma linha no .env.
NOME_SIMPLES = _sem_acento(config.NOME.lower())
_PREFIXO = re.compile(
    rf"^(ei\s+|hey\s+|oi\s+)?{re.escape(NOME_SIMPLES)}[,\s]+", re.IGNORECASE)


def normalizar(texto: str) -> str:
    """minusculas, sem acento, sem pontuacao das pontas, espacos colapsados.

    O Whisper as vezes devolve "Abre o YouTube." e as vezes "abre o youtube",
    com ou sem acento. Normalizar aqui evita repetir variacoes em cada regex.
    """
    return _sem_acento(re.sub(r"\s+", " ", texto.lower()).strip(" .,!?;:"))


def preparar(texto: str) -> tuple[str, str]:
    """Devolve (chave, original) alinhados caractere a caractere.

    As regex casam na `chave` (minuscula e sem acento), mas o termo de busca sai
    do `original` -- senao "toca Legiao Urbana" viraria "legiao urbana" e voce
    perderia acento e maiuscula justamente no que vai ser pesquisado.

    A deacentuacao mantem o comprimento (um caractere acentuado vira um
    caractere base), entao os indices batem. Se por algum motivo nao baterem,
    caimos para a chave: pior busca, mas nunca um recorte errado.
    """
    original = re.sub(r"\s+", " ", texto).strip(" .,!?;:")
    original = _PREFIXO.sub("", original).strip()
    chave = _sem_acento(original.lower())
    if len(chave) != len(original):
        return chave, chave
    return chave, original


def _fatia(m: re.Match, original: str, grupo: str) -> str:
    """Pega o trecho do texto ORIGINAL correspondente a um grupo da regex."""
    try:
        inicio, fim = m.span(grupo)
    except (IndexError, re.error):
        return ""
    if inicio < 0:
        return ""
    return original[inicio:fim].strip(" .,!?;:")


# --------------------------------------------------------------- tratadores
# Todo tratador recebe (casamento, texto_original) e devolve o que falar,
# ou None quando decide que o pedido nao era para ele.
def _parar(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return Resposta("", calar=True)


def _horas(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return Resposta(f"Sao {sistema.que_horas()}.")


def _dia(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return Resposta(f"Hoje e {sistema.que_dia()}.")


def _volume_absoluto(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    alvo = sistema.definir_volume(int(m.group("n")))
    return Resposta(falas.frase("volume", n=alvo))


def _volume_extremo(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    alvo = sistema.definir_volume(100 if "maxim" in m.group("extremo") else 0)
    return Resposta("No maximo." if alvo else "Zerado.")


def _volume_relativo(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    subir = bool(re.match(r"aument|sobe|levant|mais", m.group("verbo")))
    alvo = sistema.ajustar_volume(15 if subir else -15)
    return Resposta(falas.frase("volume", n=alvo))


def _mudo(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    agora = sistema.mudo(not bool(m.group("des")))
    return Resposta("Mudo." if agora else "Som de volta.")


def _buscar(m: re.Match, orig: str) -> Resposta:
    termo = _fatia(m, orig, "termo")
    onde = (m.group("onde") or "")
    # "pesquisa NO GOOGLE como fazer bolo": o lugar veio no meio da frase, e
    # nao no fim onde a regex o espera. Sem tirar daqui, a busca sairia com
    # "no Google" dentro do termo.
    inicio = re.match(r"^n[oa]\s+(google|youtube|you tube|yotube)\s+", termo,
                      re.IGNORECASE)
    if inicio:
        onde = onde or inicio.group(1)
        termo = termo[inicio.end():]
    if not termo:
        return Resposta("Buscar o que?")
    if "you" in onde or "tube" in onde:
        web.buscar_youtube(termo)
        return Resposta(falas.frase("buscando_youtube", alvo=termo))
    web.buscar_google(termo)
    return Resposta(falas.frase("buscando", alvo=termo))


def _tocar(m: re.Match, orig: str) -> Resposta:
    termo = _fatia(m, orig, "termo")
    if not termo:
        return Resposta("Tocar o que?")
    web.tocar_youtube(termo)
    return Resposta(falas.frase("tocando", alvo=termo))


def _abrir(m: re.Match, orig: str) -> Resposta | None:
    alvo = _fatia(m, orig, "alvo")
    endereco = web.resolver(alvo)
    if endereco:
        web.abrir(endereco)
        return Resposta(falas.frase("abrindo", alvo=alvo))
    if sistema.abrir_programa(alvo):
        return Resposta(falas.frase("abrindo", alvo=alvo))
    return None  # nao sei o que e isso: manda pro Claude


def _fechar(m: re.Match, orig: str) -> Resposta | None:
    alvo = _fatia(m, orig, "alvo")
    if sistema.fechar_programa(alvo):
        return Resposta(falas.frase("fechei", alvo=alvo))
    return Resposta(falas.frase("nao_achei", alvo=alvo))


def _print(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    nome = time.strftime("tela-%Y%m%d-%H%M%S.png")
    caminho = sistema.print_da_tela(config.PASTA_LOGS / "prints" / nome)
    if not caminho.exists():
        return Resposta("Nao consegui capturar a tela.")
    return Resposta(falas.frase("print", alvo=nome))


def _bloquear(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    sistema.bloquear_tela()
    return Resposta("")


def _tchau(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    """Despedida: acaba a conversa, e ela continua de pe esperando ser chamada."""
    return Resposta(falas.frase("tchau", alvo=config.DONO), fim_de_conversa=True)


def _desligar(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    """Fechar o programa de verdade. So com pedido explicito."""
    return Resposta("Ate mais. Estou saindo.", encerrar=True)


def _oi(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return Resposta(falas.frase("presente", alvo=config.DONO))


def _play_pause(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    sistema.play_pause()
    return Resposta(falas.frase("midia"))


def _proxima(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    sistema.proxima_faixa()
    return Resposta(falas.frase("midia"))


def _anterior(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    sistema.faixa_anterior()
    return Resposta(falas.frase("midia"))


def _acao_no_app(programa: str, acao: str, resposta: str) -> Resposta:
    """Foca o programa e manda o atalho dele.

    O foco e necessario: o Ctrl+Shift+M do Discord so vale com a janela em
    primeiro plano, a menos que voce tenha configurado um atalho GLOBAL nas
    opcoes dele. Se configurar, da para tirar o `focar` daqui e o mudo passa a
    ser instantaneo, sem tirar voce do que estava fazendo.
    """
    from ..skills import gui

    combinacao = gui.atalho_de(programa, acao)
    if combinacao is None:
        return Resposta(f"Nao sei fazer isso no {programa}.")
    if gui.focar(programa) is None:
        return Resposta(f"O {programa} nao esta aberto.")
    return Resposta(resposta if gui.teclar(combinacao)
                    else f"Nao consegui mexer no {programa}.")


def _mutar_discord(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return _acao_no_app("discord", "mutar", falas.frase("midia") or "Pronto.")


def _surdo_discord(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return _acao_no_app("discord", "surdo", "Ensurdecido.")


def _sair_call(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return _acao_no_app("discord", "desligar", "Sai da call.")


def _obrigado(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return Resposta(falas.frase("de_nada"))


def _saudacao(m: re.Match, orig: str) -> Resposta:  # noqa: ARG001
    return Resposta(falas.saudacao(config.DONO))


# ------------------------------------------------------------------- tabela
# A ORDEM IMPORTA: o primeiro que casar ganha. Buscas vem antes de "abrir"
# porque "procura gato no youtube" contem "youtube" e cairia no abrir.
REGRAS: list[tuple[re.Pattern, Callable[[re.Match, str], Resposta | None]]] = [
    (re.compile(r"^(para|pare|parar|chega|silencio|cala a boca|quieto|cancela\w*)$"), _parar),

    # FECHAR O PROGRAMA fica no topo e exige dizer com todas as letras.
    # Precisa vir antes de _fechar, senao "encerra o programa" e entendido
    # como "feche a janela chamada 'programa'". E o complemento e obrigatorio
    # de proposito: um padrao que aceitasse "desliga" solto pegaria o comeco
    # de "desliga o som" -- que foi exatamente o que aconteceu aqui, e dizer
    # tchau derrubava o assistente inteiro.
    (re.compile(r"^(pode\s+)?(se\s+)?(desliga|desligue|encerra|encerre|fecha|"
                r"feche|sai|saia)\w*\s+(voce|o programa|o assistente|de vez|"
                r"por hoje)\b"), _desligar),

    (re.compile(r"\bque horas\b|\bhoras sao\b|\bme (diz|da) as horas\b"), _horas),
    (re.compile(r"\bque dia (e|foi)\b|\bdata de hoje\b|\bhoje e que dia\b"), _dia),

    (re.compile(r"\bvolume\b.*?\b(pra|para|pro|em|no|a)\s+(?P<n>\d{1,3})\b"), _volume_absoluto),
    (re.compile(r"\b(?P<n>\d{1,3})\s*(por cento|%)\s*(de\s*)?volume\b"), _volume_absoluto),
    (re.compile(r"\b(volume|som|audio)\b[^\d]*\b(?P<extremo>maxim\w*|minim\w*)\b"),
     _volume_extremo),
    (re.compile(r"\b(?P<verbo>aument|sobe|levant|mais|diminu|abaix|baix|men)\w*\s+"
                r"(o\s+|um pouco o\s+)?(volume|som|audio)\b"), _volume_relativo),
    # O Discord vem ANTES do mudo do sistema: "muta" casaria com a regra de
    # volume abaixo e o pedido nunca chegaria aqui. Mesma armadilha de ordem
    # que "toca de novo" teve com a busca no YouTube.
    (re.compile(r"\b(mut[ae]|mutao|mute|desmut[ae]|desmutao|silencia|tira o mudo|abre o microfone|"
                r"fecha o microfone)\w*\s*(o\s+|no\s+|do\s+)?discord\b|"
                r"^(muta|desmuta|mute|tira o mudo)$|"
                r"\bmicrofone (no|do) discord\b"), _mutar_discord),
    (re.compile(r"\b(fica|fico|modo)\s+surdo\b|\bensurdec\w+\b|"
                r"\bnao quero ouvir ninguem\b"), _surdo_discord),
    (re.compile(r"\b(sai|sair|desliga|encerra|cai fora)\w*\s+(da|de|a)\s+"
                r"(call|chamada|ligacao|voz)\b"), _sair_call),

    # "desliga o som" entra aqui. Antes caia na regra de despedida, que
    # comecava com "desliga" solto -- e pedir silencio fechava o programa.
    (re.compile(r"\b(?P<des>des)?(muta|mudo|silencia)\w*\b|\bsem som\b|"
                r"\btira o som\b|\bdesliga\w*\s+(o\s+)?(som|audio)\b"), _mudo),

    # Midia vem antes das buscas: "toca de novo" cairia no _tocar e viraria
    # uma pesquisa por "de novo" no YouTube.
    (re.compile(r"^(pausa|pausar|pausae|despausa|continua|continuar|retoma|play)$|"
                r"\b(pausa|para|interrompe)\w*\s+(a\s+|o\s+)?(musica|video|som)\b|"
                r"\b(toca|continua|volta)\w*\s+de novo\b"), _play_pause),
    (re.compile(r"^(proxima|proximo|pula|avanca|pula essa|proxima ai)$|"
                r"\b(proxima|pula|passa|avanca)\w*\s+(a\s+|o\s+|essa\s*|esse\s*)?"
                r"(musica|faixa|video)?\b"), _proxima),
    (re.compile(r"\b(anterior|volta)\w*\s+(a\s+|para a\s+)?(musica|faixa)\b|"
                r"^(musica anterior|faixa anterior|volta uma)$"), _anterior),

    (re.compile(r"^(obrigad[oa]|valeu|vlw|brigad[oa]|agradecid[oa])\b"), _obrigado),

    (re.compile(r"\b(pesquis|pequis|procur|busc|busq)\w*\s+(por\s+)?(?P<termo>.+?)"
                r"(\s+n[oa]\s+(?P<onde>google|youtube|you tube|yotube))?$"), _buscar),
    (re.compile(r"\b(toca|toque|tocar|poe|ponha|bota|bote)\s+"
                r"(a musica\s+|o som\s+|o video\s+)?"
                r"(?P<termo>.+?)(\s+n[oa]\s+(youtube|you tube|spotify))?$"), _tocar),

    (re.compile(r"\b(abr[aei]r?|entra|entre|acessa|acesse|vai)\s+"
                r"(n[oa]\s+|em\s+|o\s+|a\s+)?(?P<alvo>.+)$"), _abrir),
    (re.compile(r"\b(fech[ae]|encerr[ae]|mat[ae])\w*\s+(o\s+|a\s+)?(?P<alvo>.+)$"), _fechar),

    (re.compile(r"\b(print|captura|foto)\b.*\btela\b|\btira um print\b"), _print),
    (re.compile(r"\bbloqueia\w*\s+(a\s+)?tela\b|\btranca\w*\s+(o\s+)?(pc|computador)\b"),
     _bloquear),

    (re.compile(r"^(tchau|ate mais|ate logo|ate depois|falou|"
                r"era so isso|so isso|pode ir|nada mais)\b"), _tchau),
    (re.compile(r"^(bom dia|boa tarde|boa noite|boa madrugada)\b"), _saudacao),
    (re.compile(rf"^(oi|ola|opa|e ai|fala|hey|"
                rf"{re.escape(NOME_SIMPLES)})$"), _oi),
]


def tentar(texto: str) -> Resposta | None:
    """Devolve a resposta se algum reflexo der conta; None manda para o Claude."""
    chave, original = preparar(texto)
    if not chave:
        return None
    for padrao, tratador in REGRAS:
        casou = padrao.search(chave)
        if not casou:
            continue
        try:
            resposta = tratador(casou, original)
        except Exception as erro:  # noqa: BLE001
            log.exception("reflexo %s explodiu", tratador.__name__)
            return Resposta(f"Tentei, mas deu erro: {erro}")
        if resposta is not None:
            log.info("reflexo: %s", tratador.__name__)
            return resposta
    return None
