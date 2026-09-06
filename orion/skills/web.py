"""Abrir sites e buscar. Usa o navegador padrao do Windows de proposito:
assim voce cai nas suas sessoes ja logadas, sem perfil separado.
"""
from __future__ import annotations

import logging
import re
import webbrowser
from urllib.parse import quote_plus

log = logging.getLogger("orion.web")

# Apelidos que voce fala em voz alta -> endereco de verdade.
SITES: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "email": "https://mail.google.com",
    "drive": "https://drive.google.com",
    "agenda": "https://calendar.google.com",
    "calendario": "https://calendar.google.com",
    "maps": "https://maps.google.com",
    "mapas": "https://maps.google.com",
    "whatsapp": "https://web.whatsapp.com",
    "zap": "https://web.whatsapp.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "netflix": "https://www.netflix.com",
    "prime": "https://www.primevideo.com",
    "disney": "https://www.disneyplus.com",
    "spotify": "https://open.spotify.com",
    "instagram": "https://www.instagram.com",
    "insta": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "twitter": "https://x.com",
    "linkedin": "https://www.linkedin.com",
    "reddit": "https://www.reddit.com",
    "mercado livre": "https://www.mercadolivre.com.br",
    "amazon": "https://www.amazon.com.br",
    "shopee": "https://shopee.com.br",
    "banco do brasil": "https://www.bb.com.br",
    "nubank": "https://app.nubank.com.br",
    "correios": "https://www.correios.com.br",
    "globo": "https://www.globo.com",
    "g1": "https://g1.globo.com",
    "uol": "https://www.uol.com.br",
    "twitch": "https://www.twitch.tv",
}

# alguem falando "ponto com br" ou digitando um dominio direto
_DOMINIO = re.compile(r"^[\w-]+(\.[\w-]+)+(/\S*)?$", re.IGNORECASE)


def abrir(endereco: str) -> None:
    log.info("abrindo %s", endereco)
    webbrowser.open(endereco, new=2)


def resolver(nome: str) -> str | None:
    """Transforma 'youtube', 'o youtube' ou 'exemplo.com.br' num endereco."""
    limpo = nome.strip().lower()
    limpo = re.sub(r"^(o|a|os|as|no|na|meu|minha)\s+", "", limpo)
    limpo = limpo.rstrip(" .,!?")
    if not limpo:
        return None
    if limpo in SITES:
        return SITES[limpo]
    # tolera "you tube", "insta gram" que o Whisper as vezes separa
    junto = limpo.replace(" ", "")
    for apelido, url in SITES.items():
        if apelido.replace(" ", "") == junto:
            return url
    limpo = limpo.replace(" ponto ", ".").replace(" barra ", "/")
    if _DOMINIO.match(limpo):
        return f"https://{limpo}"
    if limpo.startswith(("http://", "https://")):
        return limpo
    return None


def buscar_google(termo: str) -> None:
    abrir(f"https://www.google.com/search?q={quote_plus(termo)}")


def buscar_youtube(termo: str) -> None:
    abrir(f"https://www.youtube.com/results?search_query={quote_plus(termo)}")


def tocar_youtube(termo: str) -> None:
    """Abre o YouTube ja tocando o primeiro resultado da busca."""
    abrir(f"https://www.youtube.com/results?search_query={quote_plus(termo)}")
