"""Le o historico e mostra o que vale virar reflexo.

O Taylor grava tudo o que voce pede em logs/historico.jsonl, e ate agora esse
arquivo so crescia. Ele responde uma pergunta que ninguem mais consegue
responder: o que VOCE pede de verdade.

Isso importa por dinheiro e por tempo. Um pedido que cai no Claude custa uns
dez centavos e uns tres segundos; o mesmo pedido virando reflexo custa zero e
responde na hora. Se voce pede "abre o spotify" toda manha e isso esta indo
para o modelo, sao trinta centavos por semana pagos por uma linha de regex que
nao existe.

    python -m orion --aprender
"""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime

from . import config
from .brain import reflexos

# Palavras que aparecem em tudo e nao ajudam a agrupar pedidos parecidos.
_VAZIAS = {
    "o", "a", "os", "as", "de", "do", "da", "em", "no", "na", "um", "uma",
    "para", "pra", "por", "com", "que", "e", "eu", "me", "meu", "minha",
    "voce", "isso", "esse", "essa", "ai", "aqui", "la", "mais", "muito",
}


def _linhas() -> list[dict]:
    if not config.HISTORICO.exists():
        return []
    saida = []
    for linha in config.HISTORICO.read_text(encoding="utf-8").splitlines():
        try:
            saida.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return saida


def _assinatura(pedido: str) -> str:
    """Reduz o pedido ao seu esqueleto, para agrupar variacoes do mesmo pedido.

    "abre o spotify pra mim" e "abre o spotify agora" viram a mesma coisa. Sem
    isso, cada frase seria unica e nada apareceria como repetido.
    """
    chave = reflexos.normalizar(pedido)
    palavras = [p for p in re.findall(r"[a-z0-9]+", chave)
                if p not in _VAZIAS and len(p) > 1]
    return " ".join(palavras[:4])


def relatorio() -> None:
    registros = _linhas()
    if not registros:
        print("\n  Historico vazio. Use o Taylor um pouco e volte aqui.\n")
        return

    print("\n" + "=" * 66)
    print(f"  O QUE VOCE PEDE  ({len(registros)} pedidos registrados)")
    print("=" * 66)

    tipos = Counter(r.get("tipo", "?") for r in registros)
    total = sum(tipos.values())
    print("\n  Por onde os pedidos foram resolvidos:\n")
    for tipo, quantos in tipos.most_common():
        rotulo = {
            "reflexo": "reflexo local (gratis, instantaneo)",
            "claude": "Claude (uns 10 centavos cada)",
            "claude-longo": "Claude, em segundo plano",
            "recusado": "recusados na confirmacao",
        }.get(tipo, tipo)
        barra = "#" * int(quantos / total * 34)
        print(f"    {quantos:4d}  {barra:<34} {rotulo}")

    ao_claude = [r for r in registros
                 if r.get("tipo", "").startswith("claude")]
    if not ao_claude:
        print("\n  Nada foi para o Claude ainda.\n")
        return

    custo = len(ao_claude) * 0.10
    print(f"\n  {len(ao_claude)} pedidos foram ao Claude "
          f"(~US$ {custo:.2f}, a dez centavos cada).")

    repetidos = Counter(_assinatura(r.get("pedido", "")) for r in ao_claude)
    candidatos = [(a, n) for a, n in repetidos.most_common(12)
                  if n >= 2 and a.strip()]

    if not candidatos:
        print("\n  Nenhum pedido se repetiu ainda. Volte depois de usar mais:")
        print("  e a repeticao que revela o que vale virar reflexo.\n")
        return

    print("\n  Pedidos que voce REPETE e que ainda custam dinheiro:\n")
    for assinatura, quantas in candidatos:
        exemplo = next(r["pedido"] for r in ao_claude
                       if _assinatura(r.get("pedido", "")) == assinatura)
        print(f"    {quantas}x  \"{exemplo[:52]}\"")

    economia = sum(n - 1 for _, n in candidatos) * 0.10
    print(f"\n  Virando reflexo, isso ja teria economizado ~US$ {economia:.2f}")
    print("  e respondido na hora, em vez de esperar o modelo.")
    print("\n  Onde mexer:  orion/brain/reflexos.py")
    print("  A tabela REGRAS no fim do arquivo -- cada linha e um par de")
    print("  expressao regular e funcao. Copie o vizinho mais parecido.\n")

    primeiro = min(r.get("quando", "") for r in registros if r.get("quando"))
    if primeiro:
        try:
            dias = (datetime.now() - datetime.fromisoformat(primeiro)).days + 1
            print(f"  (dados de {dias} dia(s) de uso)\n")
        except ValueError:
            pass
