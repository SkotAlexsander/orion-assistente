"""Conserta o que o Whisper quase acertou.

Transcrever comando de assistente e diferente de transcrever uma conversa: o
vocabulario e pequeno e conhecido. Voce fala "Discord", "Spotify", "Taylor" e
mais umas dezenas de termos -- e quando o modelo erra, erra PERTO: "escorde",
"Mutao", "Pequisa", "spotifai".

Um modelo maior resolveria, mas medi nesta CPU e o preco e alto demais:

    small           2,8 s por frase
    medium          8,6 s
    large-v3-turbo  12,6 s

Doze segundos para entender "muta o Discord" torna o assistente inutil. Entao
o caminho e o contrario: manter o modelo rapido e consertar a saida dele,
sabendo o que voce costuma dizer.

A regra que evita estragar o que estava certo: so troca palavra que esteja
MUITO perto de um termo conhecido (uma ou duas letras de diferenca) e que nao
seja, ela mesma, uma palavra comum do portugues.
"""
from __future__ import annotations

import logging
import re
import unicodedata

log = logging.getLogger("orion.correcao")

# O vocabulario que voce usa falando com ele. Quanto mais especifico o termo,
# mais vale estar aqui -- nomes proprios sao onde o Whisper mais erra.
VOCABULARIO = [
    # o nome dele
    "taylor",
    # programas
    "discord", "spotify", "chrome", "firefox", "edge", "whatsapp", "telegram",
    "youtube", "netflix", "steam", "obs", "photoshop", "premiere", "excel",
    "word", "outlook", "teams", "zoom", "notion", "figma", "github", "gmail",
    "instagram", "facebook", "twitch", "tiktok", "linkedin", "reddit",
    "windows", "explorer", "notepad", "powershell", "terminal",
    # termos do dia a dia com ele
    "microfone", "volume", "lembrete", "temporizador", "alarme", "pasta",
    "arquivo", "download", "downloads", "captura", "print", "tela", "janela",
    "navegador", "aba", "canal", "servidor", "chamada",
]

# Palavras comuns do portugues que nunca devem ser trocadas por parecenca --
# sem esta lista, "mudo" vira "mundo", "cala" vira "call", e por ai vai.
_PROTEGIDAS = {
    "muda", "mudo", "cala", "para", "parar", "pare", "tela", "tempo", "torna",
    "toca", "tocar", "conta", "contra", "porta", "certo", "perto", "aberto",
    "volta", "salta", "falta", "carta", "parte", "corte", "morte", "sorte",
    "canal", "casal", "final", "local", "total", "legal", "igual", "atual",
}


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


def _distancia(a: str, b: str) -> int:
    """Quantas edicoes separam duas palavras."""
    if abs(len(a) - len(b)) > 3:
        return 99
    anterior = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        atual = [i]
        for j, cb in enumerate(b, 1):
            atual.append(min(anterior[j] + 1, atual[j - 1] + 1,
                             anterior[j - 1] + (ca != cb)))
        anterior = atual
    return anterior[-1]


def _tolerancia(termo: str) -> int:
    """Quanto erro aceitar. Palavra curta erra pouco, senao vira outra coisa."""
    if len(termo) <= 4:
        return 0          # "obs", "word": qualquer troca ja e outra palavra
    if len(termo) <= 6:
        return 1
    return 2              # "spotify" tolera "spotifai"


def corrigir(texto: str) -> str:
    """Troca as palavras que sao quase um termo conhecido pelo termo certo."""
    if not texto:
        return texto

    trocas: list[tuple[str, str]] = []

    def uma(m: re.Match) -> str:
        palavra = m.group(0)
        chave = _sem_acento(palavra)
        if len(chave) < 4 or chave in _PROTEGIDAS:
            return palavra
        if chave in VOCABULARIO:
            return palavra          # ja esta certo; nao encostar

        # O MAIS PROXIMO, e nao o primeiro que couber na tolerancia. Sem isto,
        # "downloads" virava "download" -- porque "download" aparece antes na
        # lista e cabia na folga. Corrigir o que ja estava certo e o pior erro
        # que um corretor pode cometer.
        melhor, menor = None, 99
        for termo in VOCABULARIO:
            d = _distancia(chave, termo)
            if d < menor and d <= _tolerancia(termo):
                melhor, menor = termo, d
        if melhor is None:
            return palavra
        trocas.append((palavra, melhor))
        # preserva a inicial maiuscula que o Whisper costuma pontuar
        return melhor.capitalize() if palavra[:1].isupper() else melhor

    saida = re.sub(r"\b[\wÀ-ÿ]+\b", uma, texto)
    if trocas:
        log.info("corrigi: %s", ", ".join(f"{a}->{b}" for a, b in trocas[:5]))
    return saida
