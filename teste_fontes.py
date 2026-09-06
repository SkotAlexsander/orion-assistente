"""Nenhum arquivo do projeto tem escape comido.

Este teste existe por causa de um erro que se repetiu CINCO vezes aqui, e que
não dá erro nenhum: escrever código por heredoc do shell come uma barra
invertida, e `\\b` numa regex vira o caractere 0x08 — um backspace de verdade
dentro da string.

O efeito é sempre o mesmo e sempre silencioso:

    r"\\b(quais|minhas)\\b.*\\brotinas?\\b"     vira    r"\x08(quais|minhas)\x08.*"

A regex compila. O programa roda. Ela simplesmente nunca casa, e o comando de
voz deixa de existir sem uma linha no log. Foi assim que "abre o painel" ficou
quebrado desde o dia em que foi escrito — e eu "verifiquei" digitando a regex
de novo no terminal em vez de ler a do arquivo, então o teste passou testando
uma cópia.

Backspace, form feed, vertical tab e bell não têm uso legítimo em código-fonte
Python. Se um deles aparece, foi escape comido.

    .venv/Scripts/python.exe teste_fontes.py
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent

# Nome do caractere -> como ele provavelmente deveria estar escrito
SUSPEITOS = {
    8: ("backspace", "fronteira de palavra"),
    12: ("form feed", "quebra de página"),
    11: ("vertical tab", "tabulação vertical"),
    7: ("bell", "alerta sonoro"),
    0: ("nulo", "nulo"),
}


def fontes() -> list[Path]:
    saida: list[Path] = []
    for pasta in ("orion", "treinar_wake", "ui"):
        p = RAIZ / pasta
        if p.is_dir():
            saida += [f for f in p.rglob("*")
                      if f.suffix in (".py", ".html", ".js", ".css")
                      and "__pycache__" not in str(f)]
    saida += list(RAIZ.glob("*.py"))
    return sorted(set(saida))


def main() -> int:
    arquivos = fontes()
    problemas: list[str] = []

    for arquivo in arquivos:
        dados = arquivo.read_bytes()
        for codigo, (nome, esperado) in SUSPEITOS.items():
            if bytes([codigo]) not in dados:
                continue
            quantos = dados.count(bytes([codigo]))
            # a linha ajuda a achar sem abrir o arquivo
            linha = dados[:dados.index(bytes([codigo]))].count(b"\n") + 1
            rel = arquivo.relative_to(RAIZ)
            problemas.append(
                f"{rel}:{linha}  {quantos}x {nome} (0x{codigo:02x}) "
                f"— provavelmente era {esperado}")

    print(f"\n  {len(arquivos)} arquivos varridos\n")
    for p in problemas:
        print(f"  FALHA  {p}")
    if not problemas:
        print("  ok    nenhum escape comido")
    print(f"\n  {'tudo passou' if not problemas else str(len(problemas)) + ' arquivo(s) corrompido(s)'}\n")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
