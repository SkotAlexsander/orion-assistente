"""O Orion: junta ouvido, cerebro, boca e esfera num programa so.

Fluxo de um pedido:

    chamado    ->  grava ate voce parar de falar  ->  Whisper transcreve
               ->  e lembrete? reflexo? resolve na hora e fala
               ->  senao, Claude Code executa  ->  fala o resultado
                                               ->  e notifica, se demorou
               ->  continua ouvindo alguns segundos: a conversa segue
                   sem voce precisar chamar de novo

Threads em jogo:
    principal   o loop da janela (o pywebview exige a thread principal)
    vigia       le o microfone o tempo todo esperando o nome dele
    atendente   um por pedido; e quem grava, transcreve e responde
    voz         a fila de fala
"""
from __future__ import annotations

import json
import logging
import queue
import re
import threading
import time
from datetime import datetime

from . import config, falas, memoria, notificar, percepcao, rotinas, tela, voz
from .audio import transcricao
from .audio.locutor import Porteiro
from .audio.ouvido import Ouvido
from .camera import Presenca
from .audio import wake as wake_fabrica
from .brain import reflexos
from .brain.claude import Cerebro
from .skills import lembretes as interpretar
from .skills.lembretes import Agenda, Lembrete
from .interface import Interface, InterfaceMuda

log = logging.getLogger("orion")

# Se o Claude passar disso, o Orion avisa que vai demorar e devolve o
# microfone para voce em vez de deixar voce esperando calado.
PACIENCIA = 7.0
# Quanto de silencio a gente aguenta antes de achar que o outro nao ouviu.
# Passou disso, ele diz alguma coisa ("um segundo") enquanto o Claude trabalha.
RESPIRO = 1.1

_REPETIR = re.compile(r"^(repete|repetir|repita|de novo|como e que (foi|era)|"
                      r"o que voce disse|nao ouvi)\b")


class Orion:
    def __init__(self, com_janela: bool = True) -> None:
        self.ui = Interface() if com_janela else InterfaceMuda()
        self.ouvido = Ouvido()
        self.cerebro = Cerebro()
        self.vigia = None
        self.agenda = Agenda(self._lembrete_disparou)
        self.porteiro = Porteiro()      # so a sua voz
        self.presenca = Presenca()      # voce esta na frente do PC?
        # O que ela ouve e ve sem ninguem ter chamado. Entra como CONTEXTO;
        # nada daqui executa coisa nenhuma -- ver orion/percepcao.py.
        self.percepcao = percepcao.Percepcao(ocupado=self._atendendo_agora)
        # Coisas que ela faz sozinha, na hora certa. Diferente dos lembretes:
        # aquilo e pontual e vive na memoria; isto e recorrente e fica em disco.
        self.rotinas = rotinas.Rotinas(ao_disparar=self._rotina_disparou,
                                       esta_presente=self._tem_alguem_aqui)
        self.ultima_fala = ""      # para o "repete"
        self._ultimo_uso = time.time()
        self.ultimo_pedido = ""
        self._atendendo = threading.Lock()
        self._vivo = threading.Event()

    def _tem_alguem_aqui(self) -> bool | None:
        """Para as rotinas: vale a pena falar agora? None = nao sei."""
        if not self.percepcao.visao.ligada:
            return None
        return self.percepcao.visao.presente

    def _rotina_disparou(self, rotina) -> None:  # noqa: ANN001
        """Chegou a hora de uma rotina. Executa e conta o resultado.

        Um lembrete puro ("me lembra de levantar") e so falado -- mandar isso
        para o cerebro gastaria dinheiro para ele repetir a frase de volta, e
        pior: passando pelo caminho normal, "me lembra de X" seria entendido
        como um pedido para CRIAR um lembrete, e a rotina viraria uma fabrica
        de lembretes.
        """
        while self._atendendo.locked():
            time.sleep(0.5)

        so_lembrete = re.match(
            r"^(me\s+)?(lembra|lembre|avisa|avise)\s+(me\s+)?(de\s+|que\s+)?"
            r"(?P<alvo>.+)$", reflexos.normalizar(rotina.pedido))
        if so_lembrete:
            alvo = so_lembrete.group("alvo").strip()
            notificar.avisar(alvo, titulo=f"{config.NOME}")
            self.ui.auto_mostrar()
            self.falar(falas.frase("lembrete_disparou", alvo=alvo))
            self._anotar(rotina.pedido, alvo, "rotina")
            self.ui.auto_esconder()
            return

        self.ui.auto_mostrar()
        self._tarefa_longa(rotina.pedido)
        self.ui.auto_esconder()

    def abrir_painel(self) -> bool:
        """Abre a janela do painel. Nao mexe em nada do que ja roda.

        Precisa acontecer na thread do webview -- criar janela de outra thread
        e o jeito classico de travar o processo inteiro sem erro nenhum.
        """
        from . import painel

        try:
            return painel.abrir(self)
        except Exception:  # noqa: BLE001
            log.exception("nao consegui abrir o painel")
            return False

    def _atendendo_agora(self) -> bool:
        """True enquanto ha um pedido em curso.

        A escuta de ambiente consulta isto para sair da frente: as duas
        transcricoes usam a mesma CPU, e a que voce esta esperando ganha.
        """
        return self._atendendo.locked()

    # ------------------------------------------------------------------ fala
    def falar(self, texto: str) -> None:
        """Fala e espera terminar, com o microfone tapado e a esfera reagindo."""
        if not texto:
            return
        self.ultima_fala = texto
        self.ui.legenda(texto, "orion")
        self.ui.estado("falando")
        self.ouvido.surdo(True)
        try:
            voz.falar_e_esperar(texto)
        finally:
            self.ouvido.surdo(False)
            self.ui.nivel(0.0)
            self.ui.estado("repouso")
            # O detector guarda estado entre as janelas de audio. Sem zerar
            # aqui, o rabo da propria fala dele pode sobrar no buffer e ser
            # lido como se alguem o tivesse chamado.
            if self.vigia:
                self.vigia.reiniciar()

    # -------------------------------------------------------------- registro
    def _anotar(self, pedido: str, resposta: str, tipo: str) -> None:
        """Guarda a conversa em JSONL. Serve para depurar e para ver o que
        voce pede de verdade -- e o que merece virar reflexo."""
        try:
            with config.HISTORICO.open("a", encoding="utf-8") as arq:
                arq.write(json.dumps({
                    "quando": datetime.now().isoformat(timespec="seconds"),
                    "tipo": tipo,
                    "pedido": pedido,
                    "resposta": resposta,
                }, ensure_ascii=False) + "\n")
        except OSError:
            log.debug("nao consegui gravar o historico")

    # ------------------------------------------------------------ atendimento
    def atender(self) -> None:
        """A conversa inteira, nao so um turno.

        Depois de responder ele continua ouvindo por CONVERSA_JANELA segundos.
        Se voce emendar outra frase, ela e atendida sem precisar do nome de
        novo -- e isso que separa "assistente de comando" de conversa. Se voce
        ficar quieto, ele volta a dormir sozinho.
        """
        if not self._atendendo.acquire(blocking=False):
            log.info("ja estou atendendo; ignorando o disparo")
            return
        try:
            voz.calar()  # se ele estava falando, para e escuta
            self.ui.auto_mostrar()

            # No modo "so pelo atalho" o microfone fica FECHADO ate aqui. E o
            # que separa "ela nao esta escutando" de "ela escuta e ignora": o
            # dispositivo nem esta em uso enquanto voce nao chama.
            if config.MICROFONE_SOB_DEMANDA:
                try:
                    self.ouvido.abrir()
                    time.sleep(0.25)   # o dispositivo precisa de um respiro
                except Exception:  # noqa: BLE001
                    log.exception("nao consegui abrir o microfone")
                    self.falar("Nao consegui abrir o microfone.")
                    return

            if config.EXIGIR_ROSTO and self.presenca.ativo:
                # o cache evita religar a camera a cada frase da conversa
                visto, nota = self.presenca.voce_esta_ai(cache=config.ROSTO_CACHE)
                if not visto:
                    log.info("recusado: nao vi voce na camera (%.2f)", nota)
                    self.falar(falas.frase("nao_te_vejo", alvo=config.DONO))
                    self.ui.auto_esconder()
                    return
            turno = 0
            espera = None  # o primeiro turno usa a espera cheia do config
            while self._vivo.is_set() and turno < config.CONVERSA_MAX_TURNOS:
                turno += 1
                self.ui.estado("ouvindo")
                if turno == 1:
                    self.ui.legenda("", "usuario")

                # No PRIMEIRO turno aproveitamos o audio que ficou na fila
                # desde o chamado: e onde esta o resto da frase quando o nome
                # e o pedido saem juntos ("Taylor, abre o Discord"). Nos
                # turnos seguintes nao -- ali a fila so teria a resposta que
                # ele acabou de falar.
                audio = self.ouvido.gravar_fala(ao_nivel=self.ui.nivel, espera=espera,
                                                aproveitar_fila=(turno == 1))
                self.ui.nivel(0.0)
                if audio is None:
                    break  # ninguem falou: fim da conversa

                # Quem falou? Isto vem ANTES de transcrever: se nao e voce,
                # nem vale gastar o Whisper -- e nem registrar o que foi dito.
                seu, parecenca = self.porteiro.e_voce(audio)
                if not seu:
                    log.info("voz recusada (parecenca %.2f)", parecenca)
                    if turno == 1:
                        self.falar(falas.frase("nao_e_voce", alvo=config.DONO))
                    break

                self.ui.estado("pensando")
                texto = transcricao.transcrever(audio)
                if not texto or len(texto) < 2:
                    # No primeiro turno vale avisar que nao entendeu; nos
                    # seguintes o silencio e mais educado do que um "como?"
                    # disparado por um ruido qualquer da sala.
                    if turno == 1:
                        self.falar(falas.frase("nada_ouvido"))
                    break
                self.ui.legenda(texto, "usuario")

                if not self.responder(texto):
                    break  # ele saiu de cena (tchau, ou tarefa em segundo plano)

                if not config.CONVERSA_LIGADA:
                    break
                espera = config.CONVERSA_JANELA
            self.ui.estado("repouso")
            self.ui.auto_esconder()
        except Exception:  # noqa: BLE001
            log.exception("falhei no atendimento")
            self.ui.estado("erro")
            self.falar(falas.frase("erro"))
        finally:
            if self.vigia:
                self.vigia.reiniciar()
            # Acabou a conversa: solta o microfone. A luz do headset apaga e
            # o dispositivo volta a ficar livre para outro programa.
            if config.MICROFONE_SOB_DEMANDA:
                self.ouvido.fechar()
                log.info("microfone fechado")
            self._atendendo.release()

    # ---------------------------------------------------------- confirmacao
    def _confirmar(self, pergunta: str) -> bool:
        """Le o pedido de volta e espera um sim.

        A janela de resposta e curta e o silencio conta como NAO: se voce nao
        pediu aquilo -- porque foi um ruido, ou um video tocando na caixa de
        som -- a coisa certa a acontecer e nada.
        """
        self.falar(pergunta)

        if self.ouvido._stream is None:
            # modo texto: nao ha microfone aberto, e esperar por voz aqui
            # cancelaria tudo em silencio
            try:
                resposta = reflexos.normalizar(input("  confirma? (s/n) "))
            except (EOFError, KeyboardInterrupt):
                return False
        else:
            self.ui.estado("ouvindo")
            audio = self.ouvido.gravar_fala(ao_nivel=self.ui.nivel, espera=5.0)
            self.ui.nivel(0.0)
            if audio is None:
                log.info("confirmacao: ninguem respondeu")
                return False
            resposta = reflexos.normalizar(transcricao.transcrever(audio))
        log.info("confirmacao: %r", resposta)
        if not resposta:
            return False
        if re.search(r"\b(nao|para|cancela|deixa|esquece|negativo)\b", resposta):
            return False
        return bool(re.search(r"\b(sim|isso|pode|confirmo|confirma|manda|"
                              r"vai|claro|positivo|aham|uhum|ok|beleza)\b", resposta))

    def _e_destrutivo(self, texto: str) -> str | None:
        """Devolve o que o pedido parece querer destruir, ou None.

        Peca larga de proposito: e melhor confirmar uma vez a mais do que
        deixar passar um "apaga tudo" que voce nunca disse.
        """
        if not config.CONFIRMAR_DESTRUTIVO:
            return None
        chave = reflexos.normalizar(texto)
        gatilhos = [
            (r"\b(apag|delet|remov|exclu|destro|zera|limpa)\w*", "apagar"),
            (r"\bformata\w*", "formatar"),
            (r"\b(desinstala|remove)\w*\s+(o\s+|a\s+)?program", "desinstalar"),
            (r"\bmove\w*\s+(tudo|todos|toda)\b", "mover tudo"),
            (r"\brenomeia\w*\s+(tudo|todos|toda)\b", "renomear tudo"),
            (r"\b(mata|encerra|finaliza)\w*\s+(todos|tudo)\b", "encerrar tudo"),
            (r"\bsobrescrev\w*", "sobrescrever"),
            (r"\bgit\s+(reset|clean|push\s+--?force)\b", "desfazer no git"),
        ]
        for padrao, rotulo in gatilhos:
            if re.search(padrao, chave):
                return rotulo
        return None

    # -------------------------------------------------------------- memoria
    def _tentar_memoria(self, texto: str) -> bool:
        """"lembra que...", "esquece...", "o que voce sabe sobre mim"."""
        chave, original = reflexos.preparar(texto)

        m = re.search(r"^(lembra|anota|guarda|memoriza)\w*\s+(que\s+|de\s+)?"
                      r"(?P<fato>.+)$", chave)
        if m:
            fato = original[m.start("fato"):m.end("fato")].strip()
            if memoria.lembrar(fato):
                self.falar(falas.frase("guardei"))
            else:
                self.falar("Isso eu ja sabia.")
            return True

        m = re.search(r"^(esquec\w+|apaga da memoria|nao lembra mais)\s+"
                      r"(que\s+|o que\s+|sobre\s+|do\s+|da\s+)?(?P<assunto>.+)$",
                      chave)
        if m:
            assunto = original[m.start("assunto"):m.end("assunto")].strip()
            quantos = memoria.esquecer(assunto)
            self.falar(f"Esqueci {quantos} coisa." if quantos == 1
                       else f"Esqueci {quantos} coisas." if quantos
                       else "Nao tinha nada sobre isso.")
            return True

        if re.search(r"\bo que voce sabe\b|\bsua memoria\b|"
                     r"\bo que voce lembra\b|\bquem sou eu\b", chave):
            lista = memoria.fatos()
            if not lista:
                self.falar("Ainda nao sei nada sobre voce. "
                           "E so dizer: lembra que...")
            else:
                limpos = [re.sub(r"\s+_\(desde.*?\)_", "", f[2:]) for f in lista]
                quantas = ("Sei uma coisa" if len(limpos) == 1
                           else f"Sei {len(limpos)} coisas")
                self.falar(f"{quantas}. " + ". ".join(limpos[:5])
                           + ("." if len(limpos) <= 5 else ", entre outras."))
            return True
        return False

    # -------------------------------------------------------------- rotinas
    def _tentar_rotina(self, texto: str) -> bool:
        """Criar, listar e cancelar rotinas pela voz.

        Vem ANTES dos lembretes de proposito: "a cada duas horas me lembra de
        levantar" tem "me lembra" dentro, e o interpretador de lembrete
        pegaria a frase primeiro, transformando uma rotina recorrente num
        aviso unico que nunca mais volta.
        """
        chave = reflexos.normalizar(texto)

        if re.search(r"\b(quais|que|quantas|minhas|listar?|tem alguma)\b.*"
                     r"\brotinas?\b", chave):
            lista = [r for r in self.rotinas.listar() if r.ligada]
            if not lista:
                self.falar("Voce nao tem nenhuma rotina marcada.")
            elif len(lista) == 1:
                r = lista[0]
                self.falar(f"Uma so: {r.nome}, {r.descrever()}.")
            else:
                partes = [f"{r.nome}, {r.descrever()}" for r in lista[:3]]
                resto = "" if len(lista) <= 3 else f", e mais {len(lista) - 3}"
                self.falar(f"Voce tem {len(lista)}: " + "; ".join(partes) + resto + ".")
            return True

        # "cancela todas as rotinas" -- a frase acaba em "rotinas", sem alvo
        # nenhum depois. Precisa de padrão próprio: o de baixo exige um alvo,
        # e por isso engolia esta frase em silêncio.
        if re.search(r"\b(cancela|apaga|remove|tira|para)\w*\s+"
                     r"(todas\s+as\s+|todas\s+|as\s+|minhas\s+)?rotinas?\s*$", chave):
            quantas = len(self.rotinas.listar())
            self.rotinas.lista = []
            self.rotinas.salvar()
            self.falar("Voce nao tinha nenhuma rotina." if not quantas
                       else "Cancelei a rotina." if quantas == 1
                       else f"Cancelei as {quantas} rotinas.")
            return True

        m = re.search(r"\b(cancela|apaga|remove|tira|para)\w*\s+"
                      r"(a\s+|as\s+)?rotinas?\s+(d[eoa]s?\s+)?(?P<alvo>.+)$", chave)
        if m:
            alvo = m.group("alvo").strip()
            saiu = self.rotinas.remover(alvo)
            self.falar(f"Cancelei {saiu} rotina{'s' if saiu != 1 else ''}."
                       if saiu else "Nao achei rotina com esse nome.")
            return True

        nova = rotinas.interpretar(texto)
        if nova is not None:
            self.rotinas.somar(nova)
            self.falar(f"Combinado: {nova.descrever()}, {nova.nome}.")
            self._anotar(texto, nova.descrever(), "rotina-criada")
            return True
        return False

    # ------------------------------------------------------------- lembretes
    def _lembrete_disparou(self, item: Lembrete) -> None:
        """Chamado pelo timer, na hora marcada."""
        chave = "tempo_acabou" if item.e_temporizador else "lembrete_disparou"
        aviso = falas.frase(chave, alvo=item.texto or "o tempo")
        notificar.avisar(item.texto or "Acabou o tempo.", titulo=f"{config.NOME}")
        # se voce estiver falando com ele agora, espera a vez
        while self._atendendo.locked():
            time.sleep(0.4)
        self.falar(aviso)

    def _tentar_lembrete(self, texto: str) -> bool:
        """Lembretes precisam da agenda, que e estado -- por isso nao estao
        junto dos reflexos, que sao funcoes puras sobre o texto."""
        chave = reflexos.normalizar(texto)

        if re.search(r"\b(cancela|apaga|limpa)\w*\s+(os\s+|todos os\s+)?"
                     r"(lembretes?|temporizador\w*|timers?|alarmes?)\b", chave):
            quantos = self.agenda.cancelar_todos()
            self.falar(falas.frase("lembretes_cancelados") if quantos
                       else falas.frase("sem_lembretes"))
            return True

        if re.search(r"\b(quais|quantos|tem algum|meus)\b.*\b(lembrete|temporizador|timer)",
                     chave):
            itens = self.agenda.listar()
            if not itens:
                self.falar(falas.frase("sem_lembretes"))
            elif len(itens) == 1:
                item = itens[0]
                falta = interpretar.falar_duracao(item.faltam())
                self.falar(f"Um so: {item.texto or 'temporizador'}, daqui a {falta}.")
            else:
                partes = [f"{i.texto or 'temporizador'} em "
                          f"{interpretar.falar_duracao(i.faltam())}" for i in itens[:3]]
                self.falar(f"Tenho {len(itens)}: " + "; ".join(partes) + ".")
            return True

        gatilho = re.search(
            r"\b(me lembr\w+|lembr[ae]|me avis\w+|temporizador|timer|alarme|"
            r"marca|conta|cronometr\w+)\b", chave)
        if not gatilho:
            return False
        segundos = interpretar.interpretar_duracao(chave)
        if not segundos:
            return False  # falou de lembrete mas sem tempo: deixa o Claude ver

        # o que lembrar: o que vem depois de "de"/"para"/"pra", ou nada
        assunto = ""
        alvo = re.search(r"\b(?:de|do|da|para|pra|que)\s+(?P<o_que>.+)$", chave)
        if alvo:
            bruto = alvo.group("o_que").strip()
            # nao confundir "em 10 minutos" que ficou depois do "de"
            if not interpretar.interpretar_duracao(bruto):
                assunto = bruto

        e_timer = bool(re.search(r"\b(temporizador|timer|cronometr|conta)\b", chave))
        self.agenda.marcar(segundos, assunto, temporizador=e_timer and not assunto)
        self.falar(falas.frase("lembrete_marcado",
                               alvo=interpretar.falar_duracao(segundos)))
        return True

    def responder(self, texto: str) -> bool:
        """Trata um pedido. False = a conversa acabou aqui."""
        self.ultimo_pedido = texto

        # "repete" precisa da memoria do proprio Orion, entao mora fora dos
        # reflexos, que sao funcoes puras sobre o texto.
        if _REPETIR.search(reflexos.normalizar(texto)):
            if self.ultima_fala:
                self.falar(self.ultima_fala)
            else:
                self.falar("Ainda nao falei nada.")
            return True

        chave_painel = reflexos.normalizar(texto)
        if re.search(r"\b(abr[ei]|mostra|ver)\b.*\bpainel\b", chave_painel):
            self.falar("Abrindo o painel." if self.abrir_painel()
                       else "Nao consegui abrir o painel.")
            return True

        # rotinas antes de lembretes: ver o porque em _tentar_rotina
        if self._tentar_rotina(texto):
            return True

        if self._tentar_lembrete(texto):
            return True

        if self._tentar_memoria(texto):
            return True

        reflexo = reflexos.tentar(texto)
        if reflexo is not None:
            if reflexo.calar:
                voz.calar()
                self.ui.estado("repouso")
            if reflexo.fala:
                self.falar(reflexo.fala)
            self._anotar(texto, reflexo.fala, "reflexo")
            if reflexo.encerrar:
                self.encerrar()          # fecha o programa
                return False
            if reflexo.fim_de_conversa:
                return False             # so acaba a conversa; ela continua viva
            return True

        # Perguntas sobre "isso" e "esse erro" so tem resposta se ele puder
        # ver o que voce esta vendo. A captura acontece agora, no instante da
        # pergunta -- nao ha camera de tela ligada.
        if config.VER_TELA and tela.pergunta_sobre_a_tela(reflexos.normalizar(texto)):
            self.falar(falas.frase("olhando"))
            caminho = tela.capturar()
            if caminho is None:
                self.falar("Nao consegui capturar a tela.")
                return True
            return self._tarefa_longa(tela.montar_pedido(texto, caminho))

        # Antes de mandar para quem tem acesso a maquina inteira, conferir se o
        # pedido apaga alguma coisa -- e, se apagar, ouvir voce dizer que sim.
        alvo = self._e_destrutivo(texto)
        if alvo:
            log.info("pedido destrutivo (%s); pedindo confirmacao", alvo)
            if not self._confirmar(f"Isso e para {alvo}. Entendi: {texto}."
                                   " Confirma?"):
                self.falar(falas.frase("cancelado"))
                self._anotar(texto, "cancelado na confirmacao", "recusado")
                return True

        return self._tarefa_longa(texto)

    @staticmethod
    def _que_falta(resposta: str, ja_ditas: list[str]) -> str | None:
        """O pedaco da resposta que ainda nao foi falado.

        Compara ignorando espaco, porque o que foi falado passou por strip e
        foi remontado. None quer dizer que o texto falado NAO e o comeco da
        resposta final -- e ai quem chamou decide, porque as duas saidas
        possiveis sao ruins de jeitos diferentes.
        """
        dito = re.sub(r"\s+", "", " ".join(ja_ditas))
        if not dito:
            return resposta
        corrido = re.sub(r"\s+", "", resposta)
        if not corrido.startswith(dito):
            return None
        contados = 0
        for i, ch in enumerate(resposta):
            if not ch.isspace():
                contados += 1
            if contados == len(dito):
                return resposta[i + 1:].strip()
        return ""

    def _tarefa_longa(self, texto: str) -> bool:
        """Manda para o Claude. Se demorar, devolve o microfone e avisa depois.

        Devolve False quando a tarefa foi para segundo plano -- ai a conversa
        encerra, porque ficar te ouvindo enquanto trabalha nao leva a nada.

        Ela comeca a FALAR antes de a resposta terminar de ser escrita. Medido
        com o cerebro quente, na mesma maquina:

            resposta de uma frase    nada muda (nao ha o que adiantar)
            de tres frases           comeca 1,07 s antes
            de cinco frases          comeca 2,46 s antes

        A ultima frase nunca e falada cedo -- so se entrega um pedaco quando
        ja chegou texto depois dele.
        """
        self.ui.estado("pensando")
        caixa: dict[str, str] = {}
        pronto = threading.Event()

        # A fala sai por uma thread propria. Falar dentro do callback travaria
        # o laco que le os eventos do Claude enquanto o audio toca, e ai os
        # proximos pedacos ficariam empilhados esperando a boca terminar.
        fila_fala: "queue.Queue[str | None]" = queue.Queue()
        ja_ditas: list[str] = []
        comecou_a_responder = threading.Event()

        def ao_frase(frase: str) -> None:
            comecou_a_responder.set()
            fila_fala.put(frase)

        def locutor() -> None:
            while True:
                frase = fila_fala.get()
                if frase is None:
                    return
                ja_ditas.append(frase)
                self.falar(frase)

        threading.Thread(target=locutor, name="locutor", daemon=True).start()

        # O que ela ouviu e viu vai JUNTO do pedido, e nao no prompt fixo:
        # muda a cada minuto, e o prompt fixo e reenviado sem mudar. Assim a
        # pergunta de agora carrega o estado de agora.
        ambiente = self.percepcao.para_o_prompt()
        pedido = texto + ambiente if ambiente else texto

        def trabalhar() -> None:
            try:
                caixa["resposta"] = self.cerebro.perguntar(pedido,
                                                           ao_frase=ao_frase)
            except Exception as erro:  # noqa: BLE001
                log.exception("cerebro falhou")
                caixa["resposta"] = f"Nao consegui: {erro}"
            finally:
                pronto.set()

        inicio = time.time()
        self._ultimo_uso = inicio
        threading.Thread(target=trabalhar, name="cerebro", daemon=True).start()

        # Uma batida de silencio e o que a gente aguenta antes de achar que o
        # outro nao ouviu. Se a resposta ja chegou, nao ha o que preencher --
        # e dizer "um segundo" para em seguida responder soaria bobo.
        if not pronto.wait(RESPIRO):
            self.falar(falas.frase("pensando"))
            self.ui.estado("pensando")

        restante = max(0.0, PACIENCIA - (time.time() - inicio))
        if not pronto.wait(restante) and not comecou_a_responder.is_set():
            # Vai demorar: libera voce e continua trabalhando em segundo plano.
            # Mas so se ela ainda nao comecou a responder -- dizer "isso vai
            # demorar" no meio da propria resposta seria absurdo.
            self.falar(falas.frase("aguarde"))
            self.ui.estado("pensando")
            threading.Thread(
                target=self._avisar_quando_pronto,
                args=(texto, caixa, pronto, inicio, ja_ditas, fila_fala),
                daemon=True,
            ).start()
            return False

        if not pronto.is_set():
            pronto.wait(config.CLAUDE_TIMEOUT + 30)

        fila_fala.put(None)              # encerra o locutor
        while ja_ditas and not fila_fala.empty():
            time.sleep(0.05)             # deixa terminar o que estava na fila
        resposta = caixa.get("resposta", "Feito.")

        falta = self._que_falta(resposta, ja_ditas)
        if falta is None:
            # O que ela falou nao e o comeco da resposta final. Nao deveria
            # acontecer, mas se acontecer as duas saidas sao ruins: repetir um
            # pedaco, ou nunca dizer a resposta. Repetir e o erro menor.
            log.warning("a fala adiantada divergiu da resposta final; "
                        "vou dizer a resposta inteira")
            falta = resposta
        if falta:
            self.falar(falta)
        # o "repete" tem de devolver a resposta toda, nao so o ultimo pedaco
        self.ultima_fala = resposta
        self._anotar(texto, resposta, "claude")
        return True

    def _avisar_quando_pronto(self, pedido: str, caixa: dict, pronto: threading.Event,
                              inicio: float, ja_ditas: list[str] | None = None,
                              fila_fala=None) -> None:
        """Espera a tarefa longa terminar e conta o resultado.

        `ja_ditas` NAO e opcional por elegancia. A tarefa foi para segundo
        plano, mas a fala adiantada continua rodando -- e ela vai dizendo as
        frases conforme ficam prontas. Sem saber disso, este metodo repetia a
        resposta inteira depois de ela ja ter sido falada. Apareceu no primeiro
        uso real: as duas primeiras frases saíram, e em seguida saiu tudo de
        novo desde o comeco.
        """
        pronto.wait(config.CLAUDE_TIMEOUT + 30)
        resposta = caixa.get("resposta", "Terminei, mas nao sei dizer o resultado.")
        levou = time.time() - inicio
        log.info("tarefa em segundo plano terminou em %.0f s", levou)

        if fila_fala is not None:
            fila_fala.put(None)          # encerra o locutor
            for _ in range(40):          # deixa terminar o que ficou na fila
                if fila_fala.empty():
                    break
                time.sleep(0.1)

        falta = self._que_falta(resposta, ja_ditas or [])
        if falta is None:
            log.warning("a fala adiantada divergiu; digo a resposta inteira")
            falta = resposta

        # A notificacao leva a resposta INTEIRA: quem nao estava ouvindo tem de
        # poder ler tudo, mesmo que a boca so va dizer o que faltava.
        notificar.avisar(resposta, titulo=f"{config.NOME}: terminei")
        # nao atropela se voce estiver falando com ela nesse instante
        while self._atendendo.locked():
            time.sleep(0.4)
        if falta:
            self.falar(falta)
        elif ja_ditas:
            # falou tudo enquanto escrevia; so marca que acabou
            self.falar(falas.frase("terminei"))
        self.ultima_fala = resposta
        self._anotar(pedido, resposta, "claude-longo")

    # -------------------------------------------------------------- vigilia
    def _preparar_vigia(self) -> bool:
        """Constroi o detector de wake word. Sozinho leva ~1,5 s.

        Isto roda ANTES do aquecimento de proposito. Quando estava junto, o
        Whisper carregando e o Claude subindo disputavam a GIL com esta thread
        e o vigia so ficava pronto 41 s depois de abrir o programa -- 41 s em
        que voce dizia "hey jarvis" e nada acontecia, sem nenhum aviso.
        """
        try:
            if config.WAKE_MOTOR == "proprio":
                from .audio.wake_proprio import VigiaProprio

                self.vigia = VigiaProprio()
            else:
                self.vigia = wake_fabrica.Vigia()
            return True
        except Exception:  # noqa: BLE001
            log.exception("wake word indisponivel; so o atalho vai funcionar")
            return False

    def _loop_vigia(self) -> None:
        if self.vigia is None:
            return
        palavra = getattr(self.vigia, "palavra", config.WAKE_MODELO)
        log.info("escutando por %r", palavra)
        while self._vivo.is_set():
            # So existe UMA fila de audio. Enquanto um atendimento esta em
            # curso, quem le e o gravador -- se o vigia continuasse lendo,
            # os dois roubariam blocos um do outro e a sua frase sairia
            # picotada. Entao aqui ele sai de cena e espera.
            if self._atendendo.locked():
                time.sleep(0.15)
                continue

            for bloco in self.ouvido.blocos(timeout=0.5):
                if not self._vivo.is_set():
                    return
                if self._atendendo.locked():
                    break  # alguem assumiu o microfone
                # respiracao suave na esfera enquanto ele esta so escutando
                if not voz.esta_falando():
                    self.ui.nivel(min(1.0, self.ouvido.nivel / 0.25) * 0.35)
                # O MESMO bloco vai para os dois. Uma segunda leitura da
                # fila faria cada consumidor pegar metade dos blocos, e os
                # dois funcionariam mal sem dar erro nenhum.
                self.percepcao.escuta.ouvir(bloco)
                if self.vigia.ouviu(bloco):
                    threading.Thread(target=self.atender, name="atendente",
                                     daemon=True).start()
                    break

    def _vigiar_microfone(self) -> None:
        """Garante que ele nunca fique surdo sem ninguem perceber.

        Sao dois problemas diferentes, e os dois acontecem de verdade:

        1. O DISPOSITIVO SUMIU. Voce tirou o fone, o driver reiniciou, o
           Windows trocou o padrao. O stream continua "aberto" e nao levanta
           erro nenhum -- simplesmente para de entregar audio. Do lado de fora
           parece que o Orion so nao esta sendo chamado. Por isso a checagem e
           por tempo desde o ultimo bloco, e nao por excecao.

        2. O MICROFONE CERTO APARECEU. Voce ligou o PC, o Orion subiu sozinho e
           so depois voce plugou o headset. Sem isto ele passaria o dia inteiro
           no microfone errado.
        """
        if config.MICROFONE_SOB_DEMANDA:
            # Nao ha stream para vigiar: o microfone so existe durante uma
            # conversa. Vigiar aqui abriria o dispositivo de tempos em tempos
            # -- ou seja, desfaria justamente o que o modo promete.
            log.info("supervisao do microfone dispensada (so pelo atalho)")
            return

        while self._vivo.is_set():
            time.sleep(config.MICROFONE_CHECAGEM)
            if not self._vivo.is_set():
                return
            # durante um atendimento o microfone esta em uso legitimo
            if self._atendendo.locked() or voz.esta_falando():
                continue
            try:
                parado = self.ouvido.mudo_ha()
                if parado > config.MICROFONE_SILENCIO_MAXIMO:
                    if self.ouvido.reabrir(f"sem audio ha {parado:.0f}s"):
                        self._recomecar_vigia()
                    continue
                if self.ouvido.preferido_apareceu():
                    if self.ouvido.reabrir("o microfone preferido apareceu"):
                        self._recomecar_vigia()
            except Exception:  # noqa: BLE001
                log.exception("falha na supervisao do microfone")

    def _recomecar_vigia(self) -> None:
        """Depois de trocar de microfone o detector precisa zerar: o buffer
        dele tem pedacos do aparelho antigo, com outro ganho e outro ruido."""
        if self.vigia:
            try:
                self.vigia.reiniciar()
            except Exception:  # noqa: BLE001
                pass

    def _reciclar_cerebro(self) -> None:
        """Derruba o Claude depois de um tempo parado.

        Vivendo ligado o dia inteiro, uma conversa unica cresceria sem parar --
        e como cada turno reenvia o historico, a pergunta das seis da tarde
        pagaria por tudo que voce falou de manha. Derrubar nao custa nada; a
        proxima pergunta paga a subida, e o "deixa eu ver" cobre a espera.
        """
        if config.CLAUDE_RECICLAR_APOS <= 0:
            return
        limite = config.CLAUDE_RECICLAR_APOS * 60
        while self._vivo.is_set():
            time.sleep(30)
            parado = time.time() - self._ultimo_uso
            if parado < limite or self._atendendo.locked():
                continue
            if self.cerebro._vivo():
                log.info("cerebro parado ha %.0f min; reciclando", parado / 60)
                self.cerebro.esquecer()
            self._ultimo_uso = time.time()  # so avisa de novo depois de usar

    def _aquecer(self) -> None:
        """Paga as esperas caras no arranque, e nao no seu primeiro pedido:
        o Whisper carregando (~10 s) e o Claude Code subindo (~13 s)."""
        try:
            transcricao.carregar()
        except Exception:  # noqa: BLE001
            log.exception("nao consegui carregar o Whisper")

        self.cerebro.aquecer()

    def _preparar_falas(self) -> None:
        """Sintetiza as frases fixas dele antes de precisarem ser ditas.

        Em thread propria, e nao junto do resto do aquecimento: a primeira
        montagem leva ~2 minutos de rede (104 frases), e ninguem deve esperar
        o cerebro subir por causa disso. Da segunda vez em diante e instantaneo,
        porque os arquivos ficam em .cache/falas/.
        """
        try:
            fixas = {f for formas in falas.FORMAS.values() for f in formas
                     if f and "{" not in f}
            voz.preparar_cache(sorted(fixas))
        except Exception:  # noqa: BLE001 -- cache e luxo, nunca obrigacao
            log.debug("cache de falas falhou", exc_info=True)

    # ----------------------------------------------------------------- vida
    def acordar_manual(self) -> None:
        """Atalho de teclado ou clique na esfera."""
        self.ui.auto_mostrar()
        threading.Thread(target=self.atender, name="atendente", daemon=True).start()

    def _atalho(self) -> None:
        try:
            from pynput import keyboard

            ouvinte = keyboard.GlobalHotKeys({config.ATALHO: self.acordar_manual})
            ouvinte.daemon = True
            ouvinte.start()
            log.info("atalho ativo: %s", config.ATALHO)
        except Exception:  # noqa: BLE001
            log.exception("nao consegui registrar o atalho %s", config.ATALHO)

    def _bandeja(self) -> None:
        try:
            import pystray
            from PIL import Image, ImageDraw

            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            desenho = ImageDraw.Draw(img)
            desenho.ellipse((6, 6, 58, 58), fill=(34, 211, 238, 255))
            desenho.ellipse((20, 20, 44, 44), fill=(5, 7, 13, 255))

            menu = pystray.Menu(
                pystray.MenuItem("Falar agora", lambda: self.acordar_manual()),
                pystray.MenuItem("Mostrar / esconder", lambda: self.ui.alternar()),
                pystray.MenuItem("Painel", lambda: self.abrir_painel()),
                pystray.MenuItem("Esquecer o contexto", lambda: self.cerebro.esquecer()),
                pystray.MenuItem("Sair", lambda: self.encerrar()),
            )
            icone = pystray.Icon(config.NOME, img, config.NOME, menu)
            threading.Thread(target=icone.run, name="bandeja", daemon=True).start()
            self._icone = icone
        except Exception:  # noqa: BLE001
            log.exception("bandeja indisponivel")

    def _viver(self) -> None:
        """O corpo do assistente. Roda em paralelo ao loop da janela."""
        self._vivo.set()
        voz.definir_medidor(self.ui.nivel)
        voz.iniciar()
        if not config.MICROFONE_SOB_DEMANDA:
            self.ouvido.abrir()
        else:
            log.info("modo so pelo atalho: microfone fechado ate voce chamar "
                     "com %s", config.ATALHO)
        self._atalho()
        self._bandeja()

        # Ordem importa: o ouvido fica pronto primeiro, o resto aquece depois.
        # Assim o "online" que ele fala e verdade -- a partir dali chamar
        # funciona. O Whisper e o Claude terminam de subir em segundo plano;
        # se voce falar antes, o pedido apenas espera eles.
        ouvindo = self._preparar_vigia() if config.WAKE_LIGADO else False
        if ouvindo:
            threading.Thread(target=self._loop_vigia, name="vigia", daemon=True).start()
        threading.Thread(target=self._aquecer, name="aquecimento", daemon=True).start()
        threading.Thread(target=self._reciclar_cerebro, name="reciclagem",
                         daemon=True).start()
        threading.Thread(target=self._vigiar_microfone, name="supervisao",
                         daemon=True).start()
        threading.Thread(target=self._preparar_falas, name="cache-falas",
                         daemon=True).start()
        # A percepcao sobe DEPOIS do vigia: abrir a camera leva quase dois
        # segundos, e nada disso pode atrasar o momento em que chamar funciona.
        threading.Thread(target=self.percepcao.comecar, name="percepcao",
                         daemon=True).start()
        self.rotinas.comecar()

        self.falar(falas.frase("online", alvo=config.NOME))
        while self._vivo.is_set():
            time.sleep(0.5)

    def encerrar(self) -> None:
        log.info("encerrando")
        self._vivo.clear()
        voz.calar()
        self.rotinas.parar()
        self.percepcao.parar()    # solta a camera; a luz apaga
        self.ouvido.fechar()
        self.cerebro.esquecer()   # derruba o processo do Claude junto
        icone = getattr(self, "_icone", None)
        if icone:
            try:
                icone.stop()
            except Exception:  # noqa: BLE001
                pass
        self.ui.encerrar()

    def rodar(self) -> None:
        self.ui.criar(ao_acordar=self.acordar_manual)
        self.ui.rodar(self._viver)
