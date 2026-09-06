"""O controle remoto da tela, para o Claude usar.

O Claude Code roda como um processo separado e tem Bash. Entao, em vez de eu
tentar adivinhar todo comando de GUI que voce pode querer, dou a ele estas
pecas e deixo ele montar a sequencia:

    python -m orion.controle tela          captura e diz o tamanho
    python -m orion.controle janelas       o que esta aberto
    python -m orion.controle focar Discord
    python -m orion.controle atalho discord mutar
    python -m orion.controle clique 0.42 0.61      <- FRACAO da tela
    python -m orion.controle teclas ctrl+shift+m
    python -m orion.controle escrever "texto"
    python -m orion.controle rolar -3
    python -m orion.controle cursor        onde o mouse esta
    python -m orion.controle arrastar 0.2 0.3 0.7 0.3

E assim "abre o Discord e entra na call do fulano" vira: olhar a tela, achar o
canal, clicar. Sem eu precisar ter previsto "entrar em call" no codigo.

POR QUE FRACAO E NAO PIXEL: a captura de uma tela ultrawide chega ao modelo
redimensionada, e uma coordenada em pixel medida na imagem reduzida aponta
para o lugar errado na tela real. Fracao (0 a 1) sobrevive a qualquer
redimensionamento.
"""
from __future__ import annotations

import sys

from . import tela as captura_tela
from .skills import gui

# O console do Windows abre em cp1252, e titulo de janela tem emoji e acento
# o tempo todo (Discord, WhatsApp, YouTube). Sem isto, listar as janelas
# quebra com UnicodeEncodeError -- justamente quando o Claude precisa ler a
# lista para saber o que esta aberto.
for _fluxo in (sys.stdout, sys.stderr):
    try:
        _fluxo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def _assumir_dpi() -> None:
    """Diz ao Windows que aqui as coordenadas sao em pixel de verdade.

    Um processo que nao declara isso recebe medidas VIRTUALIZADAS quando a
    escala do monitor nao e 100%: o GetSystemMetrics devolve uma tela menor do
    que a real, enquanto o SetCursorPos continua em pixel fisico. Ai clicar em
    0.5, 0.5 mira o centro de uma tela que nao existe, e erra por 25% ou 50%
    conforme a escala -- sem erro nenhum aparecendo.

    Medido nesta maquina hoje, com a escala em 100%: as duas leituras batem,
    3926x1080 dos dois jeitos. Ou seja isto NAO conserta nada agora. Esta aqui
    porque custa uma linha e o dia em que a escala mudar -- monitor novo,
    notebook acoplado -- o sintoma seria "ela clica no lugar errado", que e
    horrivel de diagnosticar.

    So neste processo, que e curto e existe para clicar. Declarar isso no
    programa principal mexeria com o desenho da janela da esfera.
    """
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # por monitor
    except Exception:  # noqa: BLE001 -- Windows antigo nao tem shcore
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


_assumir_dpi()


def _clique_fracao(fx: float, fy: float, botao: str, duplo: bool) -> int:
    largura, altura = gui.tamanho_tela()
    if not (0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0):
        print(f"fracao fora de 0..1: {fx}, {fy}")
        return 2
    x, y = int(fx * largura), int(fy * altura)
    ok = gui.clicar(x, y, botao=botao, duplo=duplo)
    print(f"{'cliquei' if ok else 'falhei'} em {x},{y} "
          f"(tela {largura}x{altura})")
    return 0 if ok else 1


def principal(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print(__doc__)
        return 0

    comando, resto = argv[0].lower(), argv[1:]

    if comando == "tela":
        caminho = captura_tela.capturar()
        if caminho is None:
            print("nao consegui capturar")
            return 1
        largura, altura = gui.tamanho_tela()
        print(f"{caminho}")
        print(f"tamanho real da tela: {largura}x{altura}")
        print("Leia a imagem e use FRACAO (0 a 1) para clicar, nunca pixel.")
        return 0

    if comando == "janelas":
        for _, titulo in gui.listar_janelas():
            print(titulo)
        return 0

    if comando == "focar":
        if not resto:
            print("uso: focar <parte do titulo>")
            return 2
        titulo = gui.focar(" ".join(resto))
        print(f"foquei: {titulo}" if titulo else "nao achei essa janela")
        return 0 if titulo else 1

    if comando == "atalho":
        if len(resto) < 2:
            print("uso: atalho <programa> <acao>")
            print("disponiveis:")
            for programa, acoes in gui.ATALHOS.items():
                print(f"  {programa}: {', '.join(acoes)}")
            return 2
        programa, acao = resto[0], " ".join(resto[1:])
        combinacao = gui.atalho_de(programa, acao)
        if combinacao is None:
            print(f"nao conheco '{acao}' em '{programa}'")
            return 1
        ok = gui.teclar(combinacao)
        print(f"{'mandei' if ok else 'falhei'}: {combinacao}")
        return 0 if ok else 1

    if comando in ("clique", "clicar"):
        if len(resto) < 2:
            print("uso: clique <fracao_x> <fracao_y> [direito|duplo]")
            return 2
        try:
            fx, fy = float(resto[0]), float(resto[1])
        except ValueError:
            print("as coordenadas precisam ser numeros entre 0 e 1")
            return 2
        extras = [e.lower() for e in resto[2:]]
        botao = "direito" if "direito" in extras else "esquerdo"
        return _clique_fracao(fx, fy, botao, "duplo" in extras)

    if comando in ("teclas", "teclar"):
        if not resto:
            print("uso: teclas ctrl+shift+m")
            return 2
        ok = gui.teclar(" ".join(resto))
        return 0 if ok else 1

    if comando in ("escrever", "digitar"):
        if not resto:
            print("uso: escrever \"texto\"")
            return 2
        ok = gui.digitar(" ".join(resto))
        return 0 if ok else 1

    if comando == "cursor":
        x, y = gui.onde_esta()
        largura, altura = gui.tamanho_tela()
        print(f"cursor em {x},{y}  (fracao {x/largura:.3f} {y/altura:.3f})")
        return 0

    if comando == "arrastar":
        if len(resto) < 4:
            print("uso: arrastar <fx1> <fy1> <fx2> <fy2>   (fracoes de 0 a 1)")
            return 2
        try:
            f = [float(v) for v in resto[:4]]
        except ValueError:
            print("as quatro coordenadas precisam ser numeros entre 0 e 1")
            return 2
        largura, altura = gui.tamanho_tela()
        ok = gui.arrastar(int(f[0] * largura), int(f[1] * altura),
                          int(f[2] * largura), int(f[3] * altura))
        print("arrastei" if ok else "falhei ao arrastar")
        return 0 if ok else 1

    if comando == "rolar":
        try:
            quanto = int(resto[0]) if resto else -3
        except ValueError:
            quanto = -3
        gui.rolar(quanto)
        print(f"rolei {quanto}")
        return 0

    print(f"comando desconhecido: {comando}")
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(principal())
