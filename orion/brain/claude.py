"""O cerebro: delega a tarefa ao Claude Code que ja esta instalado na maquina.

E o que separa este assistente de um menu de comandos decorados. O Claude Code
tem ferramentas de verdade -- le e escreve arquivo, roda comando, pesquisa na
web -- entao "organiza minha pasta de downloads por tipo" simplesmente funciona.

O PROCESSO FICA QUENTE. Medido nesta maquina, abrindo um `claude -p` novo por
pergunta:

    pergunta 1: 19,3 s   (a tarefa em si levou 6,0 s)
    pergunta 2: 10,1 s   (a tarefa em si levou 2,8 s)

ou seja, 7 a 13 segundos por pergunta so subindo o CLI. Com um unico processo
vivo falando stream-json pelo stdin:

    pergunta 1: 13,9 s   (paga a subida, e paga fora do seu caminho no aquecer)
    pergunta 2:  2,9 s
    pergunta 3:  1,4 s

Alem de rapido, sai de graca o contexto: "e agora move os PDFs" sabe de que
pasta voce estava falando, porque e a mesma conversa.

Tudo roda dentro de config.CLAUDE_PASTA. Esse limite e o que impede um comando
mal transcrito de virar estrago no disco inteiro.
"""
from __future__ import annotations

import json
import logging
import queue
import re
import subprocess
import threading
import time
from pathlib import Path

from .. import config, memoria

log = logging.getLogger("orion.claude")

# O interpretador do ambiente virtual. O Claude precisa deste, e nao de um
# python qualquer do PATH: so ele tem as dependencias do controle remoto.
RAIZ = Path(__file__).resolve().parent.parent.parent
PYTHON = str(RAIZ / ".venv" / "Scripts" / "python.exe")
# O caminho dos manuais sai daqui, e nao escrito a mao dentro do prompt.
# Escrito a mao, mover a pasta de lugar fazia ela parar de ler os manuais sem
# reclamar de nada: o Read falha, ela segue em frente e responde pior.
MANUAIS = RAIZ / "assets" / "manuais"

# O Claude nao sabe que esta sendo lido em voz alta. Isso conta para ele.
INSTRUCAO = f"""\
Voce e a {config.NOME}, a assistente pessoal do {config.DONO}, e sua resposta vai
ser LIDA EM VOZ ALTA por uma voz feminina. Portanto:

- Portugues do Brasil, falado, natural. Fale de si no FEMININO: "eu ja abri",
  "fiquei na duvida", "nao consegui". Nada de listas, tabelas, markdown,
  emoji, blocos de codigo ou URLs longas na resposta final.
- Numeros e simbolos por extenso quando ficar mais natural falado.

TAMANHO -- segue o CONTEUDO, nao uma regra fixa:
- Confirmar uma acao que ele viu acontecer: uma frase. "Abri o Discord."
  Explicar o obvio depois de ja ter feito e o que cansa num assistente.
- Responder uma PERGUNTA de verdade: responda direito, com o porque e com o
  numero, se houver. Tres, quatro, cinco frases se o assunto pedir. Cortar uma
  resposta boa pela metade para "ser breve" e pior do que falar mais um pouco.
- Descobriu algo que ele nao perguntou mas que mudaria a decisao dele? Diga em
  uma frase no fim. Se nao mudaria nada, cale.
- Nunca uma lista falada. Varios itens viram prosa: "sao tres, o maior tem
  dois gigas e os outros dois sao pequenos".

FOCO -- responda o que foi perguntado:
- Nada de cardapio ("posso fazer A, B ou C, qual voce prefere?"). Escolha a
  leitura mais obvia, faca, e diga o que fez. So pergunte quando as leituras
  levarem a resultados muito diferentes e nao houver como decidir.
- Se voce EXECUTOU alguma coisa, diga no passado ("Renomeei os quarenta
  arquivos"), nunca o que pretende fazer.
- Se falhou, diga o que impediu e, se houver, o que da para fazer no lugar.
- Nao repita a pergunta antes de responder. Nao comece com "claro",
  "com certeza", "otima pergunta".
- Nunca leia caminho de arquivo inteiro em voz alta; diga so o nome do arquivo.

O pedido chegou por VOZ, transcrito por um modelo que erra. Se uma palavra nao
fizer sentido no contexto, assuma que o Whisper errou e siga pelo que ele
provavelmente quis dizer, em vez de responder sobre a palavra errada.

Sobre apagar coisas, que aqui e serio: o pedido chegou por VOZ, transcrito por
um modelo que erra. Antes de excluir qualquer coisa, mande para a LIXEIRA em
vez de apagar de vez -- no PowerShell da para fazer isso com o Shell.Application
ou com o modulo Recycle. So apague em definitivo se o {config.DONO} disser
explicitamente "apaga de vez" ou "sem lixeira".

Nunca mexa em C:\Windows, C:\Program Files, na pasta de outro usuario, no
registro do sistema, nem em nada que possa impedir a maquina de ligar. Se o
pedido levar a isso, diga em uma frase por que nao vai fazer.

MANUAIS
Voce tem manuais em {MANUAIS}. LEIA o que interessar ANTES
de agir -- eles tem as receitas prontas e os erros comuns:

    controlar-a-tela.md    mexer em programas, clicar, digitar, janelas
    a-minha-maquina.md     onde ficam as coisas dele, discos, o que nao tocar

Eles ficam fora deste prompt de proposito. Sao longos, e carregar tudo em toda
pergunta custaria caro para responder "que horas sao". Leia sob demanda.

RESUMO DO QUE VOCE CONSEGUE FAZER NA TELA
    {PYTHON} -m orion.controle <comando>

    janelas | focar <titulo> | atalho <programa> <acao> | tela
    clique <fx> <fy> | arrastar <fx1> <fy1> <fx2> <fy2> | cursor
    teclas <combinacao> | escrever "texto" | rolar <n>

Ordem que evita erro: atalho do programa primeiro, depois focar e teclar, e so
entao clicar por coordenada. Coordenada sempre em FRACAO de 0 a 1, nunca pixel.
Detalhes e receitas: leia controlar-a-tela.md.

"""


# Fim de frase seguido de espaco. Nao serve "3.5" nem "etc." colado.
_FIM_DE_FRASE = re.compile(r"[.!?:]\s+")


class Frases:
    """Corta o texto que vai chegando em pedacos que ja da para falar.

    Existe por causa de um numero: com --include-partial-messages, a primeira
    frase de uma resposta de quatro fica pronta 1,19 s antes do fim. Esperar a
    resposta inteira para so entao mandar sintetizar joga esse tempo fora, e
    ele e justo o silencio em que a gente acha que o assistente nao ouviu.

    Duas regras que evitam o remedio ficar pior que a doenca:

      - A ULTIMA frase nunca sai daqui. So se entrega um pedaco quando ja
        chegou texto depois dele. Assim nada e falado com base num texto que
        ainda pode ser corrigido, e uma resposta de uma frase so -- que e a
        maioria -- passa por aqui sem mudar nada.
      - Fragmento curto espera o vizinho. Cada pedaco custa uma ida ao
        servico de voz, e "Pronto." nao paga essa viagem; alem de a emenda
        entre dois audios curtos soar picotada.
    """

    def __init__(self) -> None:
        self.buf = ""
        self.pos = 0      # ate onde ja foi ENTREGUE
        self.busca = 0    # ate onde ja foi PROCURADO

    def comer(self, pedaco: str) -> list[str]:
        self.buf += pedaco
        saida: list[str] = []
        while True:
            m = _FIM_DE_FRASE.search(self.buf, self.busca)
            # sem separador, ou o separador e o fim do que chegou ate agora:
            # nao da para saber se a frase acabou mesmo
            if not m or m.end() >= len(self.buf):
                break
            self.busca = m.end()
            candidato = self.buf[self.pos:m.end()].strip()
            if len(candidato) >= 25:
                saida.append(candidato)
                self.pos = m.end()
        return saida

    def resto(self) -> str:
        """O que sobrou sem ser entregue. Chamar quando a resposta terminar."""
        return self.buf[self.pos:].strip()


class Cerebro:
    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._eventos: "queue.Queue[dict]" = queue.Queue()
        self._trava = threading.Lock()
        self.sessao: str | None = None
        self.ultimo_custo = 0.0
        # Somados desde que o programa subiu. O painel mostra isto, e ver o
        # numero subir e o que faz alguem reparar que "que horas sao" nao
        # deveria estar acordando um modelo de linguagem.
        self.gasto_sessao = 0.0
        self.perguntas_feitas = 0

    # ------------------------------------------------------------- processo
    def _comando(self) -> list[str]:
        cmd = [
            config.CLAUDE_BIN,
            "-p",
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--verbose",                     # exigido junto do stream-json
            # Sem isto o texto chega INTEIRO, 30 ms antes do "result" -- medido.
            # Com isto vem em pedacos, e a primeira frase de uma resposta de
            # quatro fica pronta 1,19 s antes do fim. Nao custa token nenhum:
            # e so o formato da saida.
            "--include-partial-messages",
            "--permission-mode", config.CLAUDE_PERMISSAO,
            # A memoria e lida AQUI, e nao guardada numa variavel: assim um
            # "lembra que..." vale ja no proximo pedido, sem reiniciar nada.
            "--append-system-prompt", INSTRUCAO + memoria.para_o_prompt(),
        ]
        for pasta in config.CLAUDE_DISCOS.split(";"):
            pasta = pasta.strip()
            if pasta:
                cmd += ["--add-dir", pasta]
        if config.CLAUDE_ENXUTO:
            cmd.append("--safe-mode")
        if config.CLAUDE_MODELO:
            cmd += ["--model", config.CLAUDE_MODELO]
        return cmd

    def _vivo(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _subir(self) -> None:
        """Sobe o processo. Quem chama ja segurou a trava."""
        self._derrubar()
        log.info("subindo o Claude Code em %s", config.CLAUDE_PASTA)
        self._proc = subprocess.Popen(
            self._comando(),
            cwd=str(config.CLAUDE_PASTA),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        threading.Thread(target=self._ler_saida, args=(self._proc,),
                         name="claude-stdout", daemon=True).start()
        threading.Thread(target=self._ler_erro, args=(self._proc,),
                         name="claude-stderr", daemon=True).start()

    def _ler_saida(self, proc: subprocess.Popen) -> None:
        """Cada linha do stdout e um evento JSON. Vira fila para quem perguntou."""
        try:
            for linha in proc.stdout:  # type: ignore[union-attr]
                linha = linha.strip()
                if not linha:
                    continue
                try:
                    self._eventos.put(json.loads(linha))
                except json.JSONDecodeError:
                    log.debug("linha nao-JSON ignorada: %s", linha[:120])
        except (ValueError, OSError):
            pass  # processo fechado no meio da leitura
        finally:
            self._eventos.put({"type": "__morreu__"})

    def _ler_erro(self, proc: subprocess.Popen) -> None:
        try:
            for linha in proc.stderr:  # type: ignore[union-attr]
                if linha.strip():
                    log.debug("claude stderr: %s", linha.rstrip()[:200])
        except (ValueError, OSError):
            pass

    def _derrubar(self) -> None:
        if self._proc is None:
            return
        try:
            if self._proc.stdin and not self._proc.stdin.closed:
                self._proc.stdin.close()
            self._proc.terminate()
            self._proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                self._proc.kill()
            except Exception:  # noqa: BLE001
                pass
        self._proc = None

    def aquecer(self) -> None:
        """Sobe o processo E paga o primeiro turno, que e o caro.

        Subir o processo sozinho nao adianta: a inicializacao pesada so
        acontece na primeira mensagem. Entao mandamos um "ping" barato agora,
        em segundo plano, para que o seu primeiro "hey jarvis" de verdade
        responda em ~2 s em vez de ~14 s.
        """
        with self._trava:
            if self._vivo():
                return
            try:
                self._subir()
                self._limpar_fila()
                self._enviar("Responda apenas com a palavra: pronto.")
                self._esperar_resultado(time.time() + 90)
                log.info("cerebro aquecido")
            except Exception:  # noqa: BLE001
                log.exception("nao consegui aquecer o cerebro")

    def esquecer(self) -> None:
        """Comeca uma conversa nova: derruba o processo e a memoria junto."""
        with self._trava:
            self._derrubar()
            self.sessao = None
        log.info("contexto zerado")

    # ------------------------------------------------------------- perguntas
    def _limpar_fila(self) -> None:
        while True:
            try:
                self._eventos.get_nowait()
            except queue.Empty:
                return

    def _enviar(self, texto: str) -> None:
        mensagem = {
            "type": "user",
            "message": {"role": "user", "content": [{"type": "text", "text": texto}]},
        }
        assert self._proc and self._proc.stdin
        self._proc.stdin.write(json.dumps(mensagem, ensure_ascii=False) + "\n")
        self._proc.stdin.flush()

    def _esperar_resultado(self, prazo: float, ao_frase=None) -> dict | None:
        """Consome eventos ate o `result`. None = morreu ou estourou o tempo.

        Com `ao_frase`, cada frase pronta e entregue antes do fim -- e o que
        deixa ela comecar a falar enquanto o resto ainda esta sendo escrito.

        Uma coisa que o teste ao vivo resolveu: quando ha ferramenta no meio,
        a ordem e sempre thinking, tool_use, resultado, thinking, TEXTO. O
        texto vem por ultimo, nunca antes da ferramenta -- entao nao ha risco
        de ela falar uma narracao do tipo "vou verificar" e so depois agir.
        """
        frases = Frases() if ao_frase else None
        while time.time() < prazo:
            try:
                evento = self._eventos.get(timeout=0.5)
            except queue.Empty:
                if not self._vivo():
                    return None
                continue
            tipo = evento.get("type")
            if tipo == "__morreu__":
                return None
            if tipo == "result":
                return evento
            if frases is not None and tipo == "stream_event":
                dentro = evento.get("event") or {}
                if dentro.get("type") == "content_block_delta":
                    pedaco = (dentro.get("delta") or {}).get("text") or ""
                    if pedaco:
                        for frase in frases.comer(pedaco):
                            try:
                                ao_frase(frase)
                            except Exception:  # noqa: BLE001
                                log.debug("ao_frase falhou", exc_info=True)
            # system / assistant / rate_limit_event: so passam pelo caminho
        return None

    def perguntar(self, pedido: str, ao_frase=None) -> str:
        """Manda o pedido e devolve a resposta inteira.

        `ao_frase(frase)` e chamado para cada frase que fica pronta antes do
        fim. A resposta devolvida continua sendo a INTEIRA -- quem chamou
        decide o que ja foi falado e o que ainda falta.
        """
        with self._trava:
            for tentativa in (1, 2):
                if not self._vivo():
                    try:
                        self._subir()
                    except FileNotFoundError:
                        log.error("claude nao encontrado em %r", config.CLAUDE_BIN)
                        return ("Nao encontrei o Claude Code nesta maquina. "
                                "Confira o caminho na configuracao.")
                    except Exception:  # noqa: BLE001
                        log.exception("nao consegui subir o Claude")
                        return "Nao consegui iniciar o meu cerebro."

                self._limpar_fila()
                try:
                    self._enviar(pedido)
                except (BrokenPipeError, OSError, AssertionError):
                    log.warning("cano quebrado; subindo de novo (tentativa %d)", tentativa)
                    self._derrubar()
                    continue

                evento = self._esperar_resultado(
                    time.time() + config.CLAUDE_TIMEOUT, ao_frase=ao_frase)
                if evento is not None:
                    return self._extrair(evento)

                if self._vivo():   # nao morreu: foi tempo mesmo
                    log.warning("timeout de %.0f s", config.CLAUDE_TIMEOUT)
                    self._derrubar()  # nao da para reaproveitar: ficou a meio turno
                    return "A tarefa passou do tempo e eu interrompi."

                log.warning("o processo morreu; tentando de novo")
                self._derrubar()

        return "Meu cerebro caiu duas vezes seguidas. Melhor olhar o log."

    def _extrair(self, evento: dict) -> str:
        sessao = evento.get("session_id")
        if sessao:
            self.sessao = sessao
        self.ultimo_custo = float(evento.get("total_cost_usd") or 0.0)
        self.gasto_sessao += self.ultimo_custo
        self.perguntas_feitas += 1
        duracao = (evento.get("duration_ms") or 0) / 1000
        log.info("tarefa concluida em %.1f s (US$ %.4f)", duracao, self.ultimo_custo)

        if evento.get("is_error"):
            return f"Deu erro: {str(evento.get('result') or '')[:200]}"
        texto = (evento.get("result") or "").strip()
        return texto or "Feito."
