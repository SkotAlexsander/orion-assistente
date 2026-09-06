"""O painel: uma janela que mostra o que ela e, e deixa mexer nisso.

A ideia veio do OpenJarvis, que organiza um assistente em agentes com tres
modos de execucao -- sob demanda, agendado e continuo -- e nao amarra tudo a
um unico modelo. As duas coisas ja existiam aqui espalhadas pelo codigo, sem
nome e sem lugar para olhar:

    sob demanda   reflexos, lembretes, memoria, tela, cerebro
    continuo      escuta de ambiente, visao pela camera
    agendado      lembretes (so pontuais; rotina de verdade ainda nao existe)

Entao este painel nao inventa mecanica nenhuma. Ele DA NOME ao que ja roda,
mostra quanto cada caminho custa, e deixa trocar o que da para trocar sem
abrir o .env e reiniciar.

O QUE ELE NAO E: um segundo assistente. A esfera continua sendo a cara dela --
aqui ela aparece no canto, no mesmo iframe do orbe.html, reagindo ao mesmo
estado. Nada foi tirado do que ja funcionava.

SOBRE "nao depender de uma IA so". O que da para fazer HOJE nesta maquina,
medido: a mesma pergunta trivial custa US$ 0,3684 no modelo padrao da conta e
US$ 0,0694 no haiku, com a mesma resposta e o mesmo tempo. Cinco vezes mais
barato. Nao ha Ollama instalado e sobram 2,8 GB de RAM com oito processos do
Claude ja abertos, entao manter dois cerebros quentes ao mesmo tempo esta fora
de questao -- o que da para dar e a escolha, visivel, com o preco ao lado.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from . import config

log = logging.getLogger("orion.painel")

PAGINA = Path(__file__).resolve().parent.parent / "ui" / "painel.html"

# Preco por pergunta medido nesta maquina, na mesma pergunta trivial, com o
# processo frio. O que importa aqui e a razao entre eles, nao o valor absoluto:
# o processo quente sai bem mais barato que qualquer um destes.
PRECOS = {
    "": {"rotulo": "padrao da conta", "medido": 0.3684},
    "opus": {"rotulo": "opus", "medido": 0.3684},
    "sonnet": {"rotulo": "sonnet", "medido": 0.2699},
    "haiku": {"rotulo": "haiku", "medido": 0.0694},
}


class PontePainel:
    """O que o JavaScript do painel pode chamar. Nunca levanta excecao.

    Uma ponte que estoura derruba a janela inteira e o erro aparece como uma
    tela morta, sem log nenhum -- entao aqui todo metodo se defende.
    """

    def __init__(self, orion) -> None:  # noqa: ANN001 -- evita import circular
        self._orion = orion

    # ------------------------------------------------------------- leitura
    def estado(self) -> dict:
        try:
            return self._montar()
        except Exception as erro:  # noqa: BLE001
            log.debug("falha montando o estado do painel", exc_info=True)
            return {"erro": str(erro)[:200]}

    def _montar(self) -> dict:
        o = self._orion
        p = o.percepcao
        cerebro = o.cerebro

        trechos = [
            {"quando": t.ha_quanto(), "texto": t.texto, "segundos": round(t.segundos, 1)}
            for t in p.escuta.recentes()[-12:]
        ]

        return {
            "nome": config.NOME,
            "dono": config.DONO,
            "estado": getattr(o.ui, "_estado", "repouso"),
            "atendendo": o._atendendo.locked(),

            "escuta": {
                "ligada": p.escuta.ligada,
                "janela_min": int(config.ESCUTA_JANELA),
                "registrando": config.ESCUTA_REGISTRAR,
                "trechos": trechos,
                "descartados": p.escuta.descartados,
            },
            "visao": {
                "ligada": p.visao.ligada,
                "presente": p.visao.presente,
                "rostos": p.visao.quantos_rostos,
                "e_voce": p.visao.e_voce,
                "resumo": p.visao.resumo(),
                "intervalo": config.VISAO_INTERVALO,
            },
            "cerebro": {
                "vivo": cerebro._vivo(),
                "modelo": config.CLAUDE_MODELO or "",
                "ultimo_custo": round(cerebro.ultimo_custo, 4),
                "gasto_sessao": round(getattr(cerebro, "gasto_sessao", 0.0), 4),
                "perguntas": getattr(cerebro, "perguntas_feitas", 0),
                "enxuto": config.CLAUDE_ENXUTO,
                "modelos": [
                    {"id": k, "rotulo": v["rotulo"], "medido": v["medido"]}
                    for k, v in PRECOS.items() if k != "opus"
                ],
            },
            "so_pelo_atalho": config.SO_PELO_ATALHO,
            "atalho": config.ATALHO,
            "microfone_aberto": o.ouvido._stream is not None,
            "wake": {
                "ligado": config.WAKE_LIGADO,
                "palavra": getattr(o.vigia, "palavra", config.WAKE_MODELO),
                "limiar": round(getattr(o.vigia, "limiar", 0.0), 2),
                "direta": config.WAKE_CONFIANCA_DIRETA,
            },
            "voz": {
                "motor": config.VOZ_MOTOR,
                "voz": config.VOZ,
                "velocidade": config.VOZ_VELOCIDADE,
            },
            "biometria": {
                "so_minha_voz": config.SO_MINHA_VOZ,
                "porteiro_ativo": o.porteiro.ativo,
                "rosto_cadastrado": p.visao._media is not None,
            },
            "rotas": self._rotas(),
            "rotinas": [
                {"nome": r.nome, "quando": r.descrever(), "pedido": r.pedido,
                 "ligada": r.ligada, "vezes": r.vezes,
                 "ultima": (r.ultima[11:16] + " de " + r.ultima[8:10] + "/"
                            + r.ultima[5:7]) if r.ultima else "nunca",
                 "so_comigo": r.so_comigo_aqui}
                for r in o.rotinas.listar()
            ],
            "historico": self._historico(),
        }

    def _rotas(self) -> list[dict]:
        """Os caminhos por onde um pedido pode sair. Os tres modos, nomeados."""
        o = self._orion
        p = o.percepcao
        return [
            {"nome": "Reflexos", "modo": "sob demanda", "ligado": True,
             "custo": "gratis, instantaneo",
             "descricao": "abrir site, volume, midia, hora, janelas -- resolve "
                          "sem acordar modelo nenhum"},
            {"nome": "Memoria", "modo": "sob demanda", "ligado": True,
             "custo": "gratis",
             "descricao": "'lembra que...' e 'o que voce sabe sobre mim'"},
            {"nome": "Lembretes", "modo": "agendado", "ligado": True,
             "custo": "gratis",
             "descricao": "avisa na hora marcada, mesmo se ninguem chamar"},
            {"nome": "Rotinas", "modo": "agendado",
             "ligado": bool(o.rotinas.listar()),
             "custo": f"{len(o.rotinas.listar())} marcada(s)",
             "descricao": "o que ela faz sozinha todo dia, e que espera voce "
                          "aparecer antes de falar"},
            {"nome": "Tela", "modo": "sob demanda", "ligado": config.VER_TELA,
             "custo": "~US$ 0,14 por olhada",
             "descricao": "captura no instante da pergunta e le o que esta ali"},
            {"nome": "Cerebro", "modo": "sob demanda",
             "ligado": o.cerebro._vivo(),
             "custo": f"modelo: {config.CLAUDE_MODELO or 'padrao da conta'}",
             "descricao": "Claude Code com ferramentas de verdade: arquivo, "
                          "comando, web, e a sua tela"},
            {"nome": "Escuta", "modo": "continuo", "ligado": p.escuta.ligada,
             "custo": "0,5% de um nucleo",
             "descricao": "ouve a sala e guarda como CONTEXTO -- nunca executa"},
            {"nome": "Visao", "modo": "continuo", "ligado": p.visao.ligada,
             "custo": "~4% de um nucleo",
             "descricao": "sabe se voce esta na frente do PC, e se e voce"},
        ]

    def _historico(self, quantos: int = 14) -> list[dict]:
        import json

        if not config.HISTORICO.exists():
            return []
        try:
            linhas = config.HISTORICO.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        saida = []
        for linha in linhas[-quantos:]:
            try:
                d = json.loads(linha)
            except json.JSONDecodeError:
                continue
            saida.append({"quando": d.get("quando", "")[11:16],
                          "tipo": d.get("tipo", ""),
                          "pedido": (d.get("pedido") or "")[:90],
                          "resposta": (d.get("resposta") or "")[:110]})
        return list(reversed(saida))

    # -------------------------------------------------------------- acoes
    def trocar_modelo(self, modelo: str) -> dict:
        """Troca o modelo do cerebro. Exige derrubar o processo.

        O modelo e escolhido quando o processo sobe, entao nao ha como trocar
        no meio. Derrubar aqui e o certo -- e a proxima pergunta paga a subida,
        que ja e o comportamento normal depois da reciclagem por ociosidade.
        """
        try:
            modelo = (modelo or "").strip()
            if modelo not in PRECOS:
                return {"ok": False, "erro": f"modelo desconhecido: {modelo}"}
            config.CLAUDE_MODELO = modelo
            self._orion.cerebro.esquecer()
            log.info("modelo trocado para %r; o cerebro sobe de novo na "
                     "proxima pergunta", modelo or "padrao da conta")
            return {"ok": True, "modelo": modelo}
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "erro": str(erro)[:200]}

    def alternar(self, chave: str) -> dict:
        """Liga e desliga o que da para ligar e desligar ao vivo."""
        try:
            p = self._orion.percepcao
            if chave == "escuta":
                if p.escuta.ligada:
                    p.escuta.parar()
                else:
                    config.ESCUTA_SEMPRE = True
                    p.escuta.comecar()
                return {"ok": True, "ligado": p.escuta.ligada}
            if chave == "visao":
                if p.visao.ligada:
                    p.visao.parar()
                else:
                    config.VISAO_SEMPRE = True
                    threading.Thread(target=p.visao.comecar, daemon=True).start()
                return {"ok": True, "ligado": True}
            if chave == "registrar":
                config.ESCUTA_REGISTRAR = not config.ESCUTA_REGISTRAR
                return {"ok": True, "ligado": config.ESCUTA_REGISTRAR}
            return {"ok": False, "erro": f"nao sei alternar {chave!r}"}
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "erro": str(erro)[:200]}

    def alternar_rotina(self, nome: str) -> dict:
        """Liga e desliga uma rotina sem apagar. Util para pausar a da manha
        numa semana de ferias sem ter de recriar depois."""
        try:
            for r in self._orion.rotinas.lista:
                if r.nome == nome:
                    r.ligada = not r.ligada
                    self._orion.rotinas.salvar()
                    return {"ok": True, "ligada": r.ligada}
            return {"ok": False, "erro": "nao achei essa rotina"}
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "erro": str(erro)[:200]}

    def apagar_rotina(self, nome: str) -> dict:
        try:
            saiu = self._orion.rotinas.remover(nome)
            return {"ok": True, "removidas": saiu}
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "erro": str(erro)[:200]}

    def esquecer(self) -> dict:
        try:
            self._orion.cerebro.esquecer()
            return {"ok": True}
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "erro": str(erro)[:200]}

    def perguntar(self, texto: str) -> dict:
        """Manda um pedido pelo painel, digitado.

        O mesmo caminho da voz, sem o microfone: passa por reflexo, memoria,
        lembrete e cerebro igual. Serve para testar e para quando falar em voz
        alta nao e uma opcao.
        """
        try:
            texto = (texto or "").strip()
            if not texto:
                return {"ok": False}
            threading.Thread(target=self._orion.responder, args=(texto,),
                             daemon=True).start()
            return {"ok": True}
        except Exception as erro:  # noqa: BLE001
            return {"ok": False, "erro": str(erro)[:200]}


_janela = None


def abrir(orion) -> bool:  # noqa: ANN001
    """Abre o painel. Chamar de novo com ele aberto so traz para a frente."""
    global _janela
    import webview

    if not PAGINA.exists():
        log.warning("pagina do painel nao encontrada: %s", PAGINA)
        return False
    try:
        if _janela is not None:
            try:
                _janela.show()
                return True
            except Exception:  # noqa: BLE001 -- foi fechada; abre outra
                _janela = None

        _janela = webview.create_window(
            title=f"{config.NOME} — painel",
            url=str(PAGINA),
            js_api=PontePainel(orion),
            width=1080, height=720, min_size=(760, 560),
            background_color="#05070d",
        )
        # A esfera flutuante fica sempre no topo e cobriria o painel. E ela
        # ja esta aqui dentro, no canto, reagindo ao mesmo estado -- deixar as
        # duas na tela e ter a mesma coisa duas vezes, com uma tapando a outra.
        try:
            orion.ui.esconder()
        except Exception:  # noqa: BLE001
            pass
        log.info("painel aberto")
        return True
    except Exception:  # noqa: BLE001
        log.exception("nao consegui abrir o painel")
        return False


def fechado() -> None:
    global _janela
    _janela = None
