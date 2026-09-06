"""Porta de entrada.

    python -m orion                 tudo ligado: esfera, voz e wake word
    python -m orion --oculto        so na bandeja (o modo de segundo plano)
    python -m orion --sem-janela    sem a esfera, so voz (leve)
    python -m orion --texto         voce digita, ele responde falando
    python -m orion --microfones    lista os microfones
    python -m orion --escolher-microfone   testa todos e escolhe o melhor
    python -m orion --nivel         medidor ao vivo, para achar o plugue certo
    python -m orion --me-conhecer   a sessao unica: ela aprende a te ouvir
                                    chamando E aprende a sua voz
    python -m orion --voz-dela      ouve as vozes femininas e escolhe uma
    python -m orion --cadastrar-voz    so a voz (dentro de --me-conhecer)
    python -m orion --cadastrar-rosto  ensina o seu rosto
    python -m orion --aprender      o que voce mais pede, e o que custa
    python -m orion --calibrar      mede o silencio da sua sala
    python -m orion --vozes         ouve as vozes e escolhe a dele
    python -m orion --vozes --eleven   a biblioteca da ElevenLabs (femininas)
"""
from __future__ import annotations

import argparse
import logging
import sys

from . import config


def _logs(verboso: bool) -> None:
    # O console do Windows abre em cp1252, e o Orion loga titulo de janela --
    # que tem emoji e acento o tempo todo (Discord, WhatsApp, YouTube). Sem
    # isto, um unico titulo com emoji derruba o log com UnicodeEncodeError.
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    formato = "%(asctime)s %(levelname)-7s %(name)-18s %(message)s"
    saidas: list[logging.Handler] = [
        logging.FileHandler(config.PASTA_LOGS / "orion.log", encoding="utf-8")
    ]
    # Rodando pelo pythonw.exe (atalho sem console) nao existe stdout, e um
    # StreamHandler nele quebraria o programa no primeiro log.
    if sys.stdout is not None:
        saidas.insert(0, logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.DEBUG if verboso else logging.INFO,
        format=formato,
        datefmt="%H:%M:%S",
        handlers=saidas,
    )
    # o faster-whisper e o comtypes falam demais
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)
    logging.getLogger("comtypes").setLevel(logging.WARNING)


def _listar_microfones() -> None:
    from .audio.ouvido import listar_microfones

    print("\nMicrofones disponiveis:\n")
    for indice, nome in listar_microfones():
        print(f"  [{indice:2d}]  {nome}")
    print("\nColoque um pedaco do nome em ORION_MICROFONE no .env")
    print("Ex:  ORION_MICROFONE=C270\n")


def _calibrar() -> None:
    """Mede o ruido de fundo e sugere o limiar de voz.

    Vale rodar uma vez na sua sala: se o ventilador ou o ar-condicionado
    passarem do limiar padrao, o Orion grava silencio achando que e fala.
    """
    import time

    import numpy as np

    from .audio.ouvido import Ouvido, rms

    ouvido = Ouvido()
    ouvido.abrir()
    try:
        print("\nFique em SILENCIO por 4 segundos...")
        time.sleep(0.6)
        ouvido.limpar()
        fundo = []
        fim = time.time() + 4
        for bloco in ouvido.blocos(timeout=0.5):
            fundo.append(rms(bloco))
            if time.time() > fim:
                break

        print("Agora FALE normalmente por 4 segundos...")
        ouvido.limpar()
        fala = []
        fim = time.time() + 4
        for bloco in ouvido.blocos(timeout=0.5):
            fala.append(rms(bloco))
            if time.time() > fim:
                break
    finally:
        ouvido.fechar()

    if not fundo or not fala:
        print("Nao consegui capturar audio. O microfone esta ligado?")
        return

    silencio = float(np.percentile(fundo, 95))
    voz_medida = float(np.percentile(fala, 60))
    sugestao = (silencio + voz_medida) / 2

    print(f"\n  ruido de fundo (p95): {silencio:.4f}")
    print(f"  sua voz      (p60): {voz_medida:.4f}")
    print(f"  limiar atual      : {config.LIMIAR_VOZ:.4f}")
    if voz_medida < silencio * 1.8:
        print("\n  Sua voz mal se destaca do ruido. Aproxime o microfone.")
    else:
        print(f"\n  Coloque no .env:  ORION_LIMIAR_VOZ={sugestao:.4f}\n")


def _modo_texto() -> None:
    """Sem microfone: voce digita, ele responde falando. Otimo para testar
    reflexos e o cerebro sem depender do Whisper."""
    from .app import Orion

    orion = Orion(com_janela=False)
    orion._vivo.set()
    from . import voz

    voz.iniciar()
    print(f"\n{config.NOME} em modo texto. Linha vazia ou 'sair' encerra.\n")
    while True:
        try:
            pedido = input("voce> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not pedido or pedido.lower() in {"sair", "exit", "quit"}:
            break
        orion.responder(pedido)
    print("ate mais.")


def principal() -> None:
    ap = argparse.ArgumentParser(prog="orion", description="Assistente pessoal")
    ap.add_argument("--sem-janela", action="store_true", help="roda sem a esfera")
    ap.add_argument("--texto", action="store_true", help="digitar em vez de falar")
    ap.add_argument("--microfones", action="store_true", help="lista os microfones")
    ap.add_argument("--calibrar", action="store_true", help="mede o ruido da sala")
    ap.add_argument("--escolher-microfone", action="store_true",
                    help="ouve todos os microfones e escolhe o melhor")
    ap.add_argument("--nivel", action="store_true",
                    help="medidor ao vivo de todos os microfones")
    ap.add_argument("--me-conhecer", action="store_true",
                    help="sessao unica: ela aprende a te ouvir chamando "
                         "e aprende a sua voz")
    ap.add_argument("--voz-dela", action="store_true",
                    help="ouve as candidatas a voz e mostra como trocar")
    ap.add_argument("--cadastrar-voz", action="store_true",
                    help="ensina a SUA voz, para ela obedecer so voce")
    ap.add_argument("--cadastrar-rosto", action="store_true",
                    help="ensina o SEU rosto pela camera")
    ap.add_argument("--aprender", action="store_true",
                    help="le o historico e mostra o que vale virar reflexo")
    ap.add_argument("--vozes", action="store_true", help="ouve as vozes e escolhe uma")
    ap.add_argument("--todas", action="store_true",
                    help="com --vozes: inclui as multilingues")
    ap.add_argument("--eleven", action="store_true",
                    help="com --vozes: ouve a biblioteca da ElevenLabs")
    ap.add_argument("--genero", default="female", choices=["female", "male"],
                    help="com --eleven: quais vozes buscar")
    ap.add_argument("--oculto", action="store_true",
                    help="comeca escondido, so na bandeja (modo segundo plano)")
    ap.add_argument("-v", "--verboso", action="store_true", help="logs detalhados")
    args = ap.parse_args()

    _logs(args.verboso)

    if args.microfones:
        return _listar_microfones()
    if args.aprender:
        from .aprender import relatorio

        relatorio()
        return None
    if args.me_conhecer:
        from .me_conhecer import principal as ritual

        ritual()
        return None
    if args.voz_dela:
        from .audicao import audicionar_femininas

        audicionar_femininas()
        return None
    if args.cadastrar_voz:
        from .cadastro import cadastrar_voz

        cadastrar_voz()
        return None
    if args.cadastrar_rosto:
        from .cadastro import cadastrar_rosto

        cadastrar_rosto()
        return None
    if args.nivel:
        from .microfone import medidor

        medidor()
        return None
    if args.escolher_microfone:
        from .microfone import escolher

        escolher()
        return None
    if args.calibrar:
        return _calibrar()
    if args.vozes:
        if args.eleven:
            from .audicao import audicionar_eleven

            return audicionar_eleven(genero=args.genero)
        from .audicao import audicionar

        return audicionar(so_br=not args.todas)
    if args.texto:
        return _modo_texto()

    # Daqui para baixo o microfone e aberto. Duas copias disputando o
    # dispositivo fazem cada uma ouvir metade das frases -- sintoma horrivel
    # de diagnosticar, e facil de causar quando ele sobe sozinho com o Windows.
    from . import instancia

    if not instancia.unica():
        print(f"\n  Ja existe um {config.NOME} rodando.")
        print("  Procure o icone na bandeja, ao lado do relogio.\n")
        return

    if args.oculto:
        config.JANELA_INICIAR_ESCONDIDA = True

    from .app import Orion

    orion = Orion(com_janela=not args.sem_janela)
    try:
        orion.rodar()
    except KeyboardInterrupt:
        pass
    finally:
        orion.encerrar()
        instancia.liberar()


if __name__ == "__main__":
    principal()
