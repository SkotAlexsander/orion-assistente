"""O que ele sabe sobre voce, e que sobrevive a reiniciar.

Sem isto o Taylor e um executor com amnesia: recicla o cerebro a cada 30
minutos e volta sem saber quem voce e, onde ficam suas coisas, como voce gosta
das respostas. Voce reexplica o mesmo contexto todo dia.

O arquivo e markdown simples, em assets/memoria.md, e vai inteiro no prompt de
CADA pedido -- e por isso ele tem teto. Memoria grande nao e memoria melhor:
e um custo fixo somado a toda pergunta, e um monte de detalhe irrelevante
competindo com o que importa. Quando estoura, as linhas mais antigas saem.

    "Taylor, lembra que eu prefiro respostas curtas"
    "o que voce sabe sobre mim?"
    "esquece o que eu falei sobre o projeto lotus"
"""
from __future__ import annotations

import logging
import re
from datetime import date
from pathlib import Path

from . import config

log = logging.getLogger("orion.memoria")

ARQUIVO = Path(__file__).resolve().parent.parent / "assets" / "memoria.md"
# Cabe bastante coisa util e ainda e barato de mandar em todo turno.
TETO = 4000

CABECALHO = f"""# O que eu sei sobre o {config.DONO}

Cada linha e um fato. Pode editar este arquivo a mao.
"""


def ler() -> str:
    if not ARQUIVO.exists():
        return ""
    try:
        return ARQUIVO.read_text(encoding="utf-8")
    except OSError:
        log.warning("nao consegui ler a memoria")
        return ""


def fatos() -> list[str]:
    return [l.strip() for l in ler().splitlines()
            if l.strip().startswith("- ")]


def _escrever(linhas: list[str]) -> None:
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    corpo = CABECALHO + "\n" + "\n".join(linhas) + "\n"

    # Poda pelo comeco: o mais antigo e o que menos falta faz, e um teto que
    # so avisa em vez de podar vira um prompt que cresce para sempre.
    while len(corpo) > TETO and len(linhas) > 3:
        removida = linhas.pop(0)
        log.info("memoria cheia; esqueci a mais antiga: %s", removida[:60])
        corpo = CABECALHO + "\n" + "\n".join(linhas) + "\n"

    ARQUIVO.write_text(corpo, encoding="utf-8")


def lembrar(fato: str) -> bool:
    """Guarda um fato novo. False se ja souber algo praticamente igual."""
    fato = re.sub(r"\s+", " ", fato).strip(" .,;:")
    if len(fato) < 3:
        return False
    linha = f"- {fato}  _(desde {date.today().isoformat()})_"

    existentes = fatos()
    alvo = fato.lower()
    for velha in existentes:
        # comparacao boba de proposito: pegar duplicata exata ja evita a
        # maior parte da repeticao, e adivinhar sinonimo apagaria coisa certa
        limpa = re.sub(r"\s+_\(desde.*?\)_", "", velha[2:]).strip().lower()
        if limpa == alvo:
            return False
    _escrever(existentes + [linha])
    log.info("guardei: %s", fato[:70])
    return True


# Palavras que aparecem em qualquer frase e nao dizem sobre o que ela e.
_VAZIAS = {
    "que", "eu", "voce", "meu", "minha", "sobre", "falei", "disse", "coisa",
    "para", "pra", "com", "por", "dos", "das", "uma", "uns", "umas", "isso",
    "aquilo", "aquele", "aquela", "tudo", "nada", "mais", "menos", "ontem",
    "hoje", "amanha", "quando", "onde", "como", "todo", "toda", "nao",
}


def esquecer(assunto: str) -> int:
    """Apaga os fatos que falam de `assunto`. Devolve quantos sairam.

    Procurar a frase inteira nao funciona: voce diz "esquece o que eu falei
    sobre projetos" e o fato guardado e "meus projetos ficam em A:\\Claude" --
    nenhuma frase contem a outra. Entao quebramos o pedido em palavras com
    peso e apagamos o que mencionar qualquer uma delas.
    """
    palavras = {p for p in re.findall(r"[a-z0-9]{4,}", assunto.lower())
                if p not in _VAZIAS}
    if not palavras:
        # sem palavra com peso, cai para a busca literal -- melhor apagar
        # nada do que apagar a memoria inteira por causa de um "isso"
        alvo = assunto.strip().lower()
        palavras = {alvo} if len(alvo) >= 4 else set()
    if not palavras:
        return 0

    ficam, saem = [], 0
    for linha in fatos():
        texto = linha.lower()
        if any(p in texto for p in palavras):
            saem += 1
            log.info("esqueci: %s", linha[:60])
        else:
            ficam.append(linha)
    if saem:
        _escrever(ficam)
    return saem


def para_o_prompt() -> str:
    """O bloco que entra no prompt do Claude. Vazio quando nao ha nada."""
    linhas = fatos()
    if not linhas:
        return ""
    limpas = [re.sub(r"\s+_\(desde.*?\)_", "", l) for l in linhas]
    return (
        f"\n\nO QUE VOCE JA SABE SOBRE O {config.DONO.upper()}\n"
        "(memoria acumulada; use quando for relevante, ignore quando nao for)\n"
        + "\n".join(limpas)
    )
