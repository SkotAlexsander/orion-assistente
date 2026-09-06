"""Configuracao central do Orion.

Tudo que voce pode querer mexer sem abrir o resto do codigo mora aqui.
Valores podem ser sobrescritos por variaveis de ambiente ou pelo arquivo .env.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


def _env(chave: str, padrao: str) -> str:
    return os.environ.get(chave, padrao)


def _env_float(chave: str, padrao: float) -> float:
    try:
        return float(os.environ.get(chave, padrao))
    except ValueError:
        return padrao


def _env_bool(chave: str, padrao: bool) -> bool:
    valor = os.environ.get(chave)
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "sim", "yes", "on"}


# ---------------------------------------------------------------- identidade
NOME = _env("ORION_NOME", "Taylor")
DONO = _env("ORION_DONO", "Alex")

# ------------------------------------------------------------------- ouvido
# Taxa que o openWakeWord e o Whisper esperam. Nao mude sem motivo.
TAXA_AMOSTRAGEM = 16_000
BLOCO_AUDIO = 1280  # 80 ms a 16 kHz — o tamanho que o openWakeWord consome

# Nome (ou parte do nome) do microfone. Vazio = dispositivo padrao do Windows.
# Descubra o seu de ouvido:  python -m orion --escolher-microfone
MICROFONE = _env("ORION_MICROFONE", "")

# Controle automatico de ganho: normaliza a sua voz para o volume que o
# detector e o Whisper esperam. E o que permite falar baixo sem ser ignorado.
GANHO_AUTOMATICO = _env_bool("ORION_GANHO_AUTOMATICO", True)
# RMS alvo da fala depois da correcao. 0.14 e um volume de conversa saudavel.
GANHO_ALVO = _env_float("ORION_GANHO_ALVO", 0.14)
# Teto de amplificacao. Alto demais transforma chiado em fala; baixo demais
# nao alcanca quem fala longe do microfone.
GANHO_MAXIMO = _env_float("ORION_GANHO_MAXIMO", 30.0)

# De quanto em quanto tempo conferir se o microfone ainda esta vivo.
MICROFONE_CHECAGEM = _env_float("ORION_MICROFONE_CHECAGEM", 8.0)
# Sem NENHUM bloco de audio por este tempo, o microfone morreu e sera reaberto.
# Em funcionamento normal chega um bloco a cada 80 ms, entao qualquer valor
# acima de um segundo ja e folga generosa.
MICROFONE_SILENCIO_MAXIMO = _env_float("ORION_MICROFONE_SILENCIO_MAXIMO", 6.0)

# Qual detector usar:
#   proprio        o modelo treinado por voce (treinar_wake/), atende por "Orion"
#   openwakeword   os modelos de fabrica: hey_jarvis, alexa, hey_mycroft...
WAKE_MOTOR = _env("ORION_WAKE_MOTOR", "proprio")

# Com WAKE_MOTOR=proprio, o nome do .joblib em assets/wakewords/.
# Com openwakeword, o nome do modelo de fabrica.
WAKE_MODELO = _env("ORION_WAKE_MODELO", "taylor")

# Quantas janelas SEGUIDAS precisam passar do limiar para valer um chamado.
# A palavra dura uns 0,6 s e cai em varias janelas em sequencia; um pico
# isolado e ruido. Exigir sequencia derruba o falso positivo sem custar nada.
WAKE_SEGUIDOS = int(_env("ORION_WAKE_SEGUIDOS", "2"))

# Depois de um candidato, o Whisper transcreve os ultimos 2 s e confirma que o
# nome esta mesmo la. So roda no disparo -- transcrever o tempo todo custaria
# 86% de um nucleo (medido), enquanto assim custa 1,3 s de vez em quando.
WAKE_CONFERIR = _env_bool("ORION_WAKE_CONFERIR", True)
# Limiar usado QUANDO a conferencia esta ligada. Bem mais baixo de proposito:
# com o Whisper filtrando depois, o erro caro deixa de ser o falso positivo
# (custa 410 ms) e passa a ser o falso negativo -- voce falar e nada acontecer.
WAKE_LIMIAR_CONFERIDO = _env_float("ORION_WAKE_LIMIAR_CONFERIDO", 0.45)
# Acima desta confianca o candidato passa DIRETO, sem conferencia. Existe por
# causa do que apareceu no log em uso real:
#     candidato a chamado (confianca 0.99) -> conferencia reprovou: 'Te-lo!'
#     candidato a chamado (confianca 0.86) -> conferencia reprovou: 'Talvez nao?'
# O classificador tinha certeza e quem errou foi o verificador: o Whisper
# "tiny" e ruim de nome proprio. Deixar a segunda etapa vetar a primeira
# quando a primeira esta convicta troca o erro barato (um "oi?" a toa) pelo
# unico erro que estraga o assistente -- voce falar e nada acontecer.
WAKE_CONFIANCA_DIRETA = _env_float("ORION_WAKE_CONFIANCA_DIRETA", 0.85)
# 0..1 — quanto menor, mais sensivel (e mais falso positivo).
# Zero significa "use o que o treino recomendou", gravado dentro do modelo.
WAKE_LIMIAR = _env_float("ORION_WAKE_LIMIAR", 0.0)
# Segundos de silencio depois de um disparo antes de voltar a escutar a palavra.
WAKE_DESCANSO = _env_float("ORION_WAKE_DESCANSO", 2.0)
WAKE_LIGADO = _env_bool("ORION_WAKE_LIGADO", True)

# Atalho global de teclado (sintaxe do pynput).
ATALHO = _env("ORION_ATALHO", "<ctrl>+<alt>+j")

# ------------------------------------------------------ so quando eu chamar
# Uma chave so, que desliga TUDO que escuta ou olha por conta propria:
# palavra de despertar, escuta de ambiente e camera. Ela passa a atender
# unicamente pelo atalho de teclado (ou pelo clique na esfera).
#
# O que faz isto ser de verdade e nao teatro: com ele ligado o microfone nem
# fica ABERTO. Desligar so o detector deixaria o dispositivo em uso, com a luz
# do headset acesa e o audio entrando numa fila que ninguem le -- "escutando e
# ignorando", que nao e o que alguem quer dizer quando pede para ela nao
# escutar. Aqui o microfone e aberto quando voce aperta a tecla e fechado
# quando a conversa acaba.
#
# O preco: a primeira meia palavra depois do atalho pode se perder, porque
# abrir o dispositivo leva uns 300 ms. Fale depois de ver a esfera acender.
SO_PELO_ATALHO = _env_bool("ORION_SO_PELO_ATALHO", False)

# --------------------------------------------------------------- transcricao
# tiny / base / small / medium / large-v3
# "small" e o ponto doce em CPU: entende PT-BR bem e responde em ~1-2 s.
WHISPER_MODELO = _env("ORION_WHISPER_MODELO", "small")
WHISPER_IDIOMA = _env("ORION_WHISPER_IDIOMA", "pt")
# int8 = rapido e leve na CPU. float16 so faz sentido com GPU NVIDIA.
WHISPER_PRECISAO = _env("ORION_WHISPER_PRECISAO", "int8")

# Contexto dado ao Whisper antes de transcrever (o "initial_prompt"). Enviesa
# o modelo para o vocabulario que voce usa de verdade -- sem isso o "small"
# transcreve "Taylor abre o Discord" como "Tem morabrio de escorde".
# E uma FRASE, nao uma lista: o Whisper espera a transcricao do trecho
# anterior, entao uma lista solta de palavras confunde mais do que ajuda.
# So os ultimos 224 tokens contam, e os do fim pesam mais -- por isso os
# nomes proprios ficam por ultimo.
WHISPER_CONTEXTO = _env("ORION_WHISPER_CONTEXTO", (
    "Estou falando com o meu assistente no computador. Peco para ele abrir "
    "programas, mexer no volume, marcar lembretes e procurar coisas. "
    "Uso o Discord, o Spotify, o Chrome, o WhatsApp, o YouTube, o Visual "
    "Studio Code e o GitHub. O nome do assistente e Taylor."
))

# ------------------------------------------------------------------ gravacao
# Quanto tempo esperar voce comecar a falar depois do "Orion".
ESPERA_FALA = _env_float("ORION_ESPERA_FALA", 4.0)
# Silencio que encerra a gravacao -- e o "finalizar quando eu parar de falar".
# Com o VAD decidindo, 0,8 s e o ponto: menos que isso corta voce numa pausa
# de pensamento ("abre o... Discord"), mais que isso e espera visivel entre
# voce calar e ele comecar a responder.
SILENCIO_FIM = _env_float("ORION_SILENCIO_FIM", 0.8)
# Teto de seguranca para nao gravar pra sempre.
GRAVACAO_MAXIMA = _env_float("ORION_GRAVACAO_MAXIMA", 20.0)
# Volume RMS que conta como fala. So vale quando o VAD esta DESLIGADO ou nao
# carregou. Calibravel com `python -m orion --calibrar`.
LIMIAR_VOZ = _env_float("ORION_LIMIAR_VOZ", 0.012)

# O VAD (silero, ja embutido no faster-whisper) decide o que e voz pelo
# FORMATO do som, nao pela energia. Medido com fala real aqui:
#     voce falando baixo    RMS 0,0034 -> por volume: silencio.  VAD: fala
#     ruido branco alto     RMS 0,1499 -> por volume: fala.      VAD: silencio
# Custa 4 ms por segundo de audio, menos de 1% de um nucleo.
VAD_LIGADO = _env_bool("ORION_VAD_LIGADO", True)
# Probabilidade para ENTRAR em fala e para SAIR. A folga entre as duas e o que
# impede o estado de piscar no meio de uma palavra.
VAD_ENTRAR = _env_float("ORION_VAD_ENTRAR", 0.5)
VAD_SAIR = _env_float("ORION_VAD_SAIR", 0.3)
# Quanto de fala CONTINUA e preciso para abrir uma gravacao. Um lampejo nao
# serve: o VAD acerta o formato do som, mas um estalo ou um trecho de ruido de
# banda larga ainda pinta como fala por uma ou duas janelas de 32 ms -- num
# teste, ruido branco a RMS 0,15 rendeu 1,4 s de gravacao. Exigir um pedaco
# continuo nao custa nada, porque a sobra guardada devolve o comeco inteiro.
VAD_MINIMO_FALA = _env_float("ORION_VAD_MINIMO_FALA", 0.3)

# ------------------------------------------------------------- quem e voce
# So obedece a voz cadastrada. Precisa do perfil: python -m orion --cadastrar-voz
SO_MINHA_VOZ = _env_bool("ORION_SO_MINHA_VOZ", False)
# Parecenca minima (cosseno) para aceitar a voz como sua. O cadastro mede e
# sugere um numero; abaixo dele o pedido e ignorado.
VOZ_LIMIAR = _env_float("ORION_VOZ_LIMIAR", 0.50)

# ------------------------------------------------------- ouvir e ver sempre
# ATENCAO, leia antes de ligar: com isto ela transcreve o que for falado perto
# do microfone mesmo sem ninguem ter chamado, e mantem a webcam aberta.
#
# O que entra por aqui NUNCA vira acao. Executar continua exigindo a palavra de
# despertar ou o Ctrl+Alt+J, que passam pela verificacao de voz e pela
# confirmacao de comando destrutivo. Ambiente e so CONTEXTO -- sem essa regra,
# uma televisao ligada mandaria na maquina.
#
# Quem mais fala perto do seu computador tambem e transcrito. Nao ha como
# separar: o microfone nao sabe de quem e a voz antes de transcrever. Pense
# nisso se houver outra pessoa na sala.
#
# Vem DESLIGADO no codigo de proposito -- ninguem deveria clonar este projeto e
# ganhar um gravador de sala sem ter pedido. Ligue no seu .env.
ESCUTA_SEMPRE = _env_bool("ORION_ESCUTA_SEMPRE", False)
# Quanto tempo de conversa fica guardado, em minutos. So na memoria do
# processo: fechou o programa, acabou.
ESCUTA_JANELA = _env_float("ORION_ESCUTA_JANELA", 12.0)
# Um trecho de fala continua e cortado neste tamanho, em segundos. Sem teto,
# uma conversa de dez minutos so seria transcrita quando terminasse.
ESCUTA_SEGMENTO_MAX = _env_float("ORION_ESCUTA_SEGMENTO_MAX", 18.0)
# Guardar em disco o que foi ouvido (logs/ouvido.jsonl). Desligado: a escuta
# vive so na memoria do processo, e fechar o programa apaga o que foi dito.
# Ligar e outra decisao -- vira um diario permanente de tudo o que se falou
# perto do computador, seu e de quem mais estiver na sala.
ESCUTA_REGISTRAR = _env_bool("ORION_ESCUTA_REGISTRAR", False)

# A camera fica ABERTA e a deteccao e que e espacada. Medido aqui:
#     abrir e fechar a cada olhada     1,8 s por olhada
#     aberta, olhando a cada 5 s       4,1% de um nucleo
#     aberta, olhando a cada 10 s      3,9% de um nucleo
# Pagar 1,8 s por checagem faria "voce esta ai?" ser lenta e sempre atrasada.
# E note os dois ultimos: dobrar o intervalo quase nao economiza, porque o
# gasto esta em manter o stream aberto e nao em detectar. Baixar este numero
# custa pouco; subir economiza pouco.
# O preco de manter aberta e a luz da webcam acesa enquanto o programa roda.
VISAO_SEMPRE = _env_bool("ORION_VISAO_SEMPRE", False)
VISAO_INTERVALO = _env_float("ORION_VISAO_INTERVALO", 5.0)
# Quantos segundos sem enxergar ninguem antes de dizer que a sala esvaziou.
# Sem essa inercia o estado pisca: virar a cabeca, cocar o rosto ou uma sombra
# ja fazem o detector perder voce, e o log vira "apareceu / ficou vazio /
# apareceu" a cada cinco segundos -- o que nao e informacao nenhuma. Aparecer
# e imediato; sumir precisa insistir.
VISAO_AUSENTE_APOS = _env_float("ORION_VISAO_AUSENTE_APOS", 40.0)

# --------------------------------------------------------------------- tela
# Deixa ele capturar a tela quando voce pergunta sobre ela ("que erro e esse?",
# "le isso pra mim"). A captura e pontual, no instante da pergunta.
VER_TELA = _env_bool("ORION_VER_TELA", True)

# ------------------------------------------------------------------- camera
# A camera NAO fica ligada: abre so quando ele e chamado e fecha em seguida.
CAMERA_LIGADA = _env_bool("ORION_CAMERA_LIGADA", False)
CAMERA_INDICE = int(_env("ORION_CAMERA_INDICE", "0"))
# Parecenca minima para dizer que o rosto e o seu. O cadastro mede e sugere.
ROSTO_LIMIAR = _env_float("ORION_ROSTO_LIMIAR", 0.363)   # padrao do SFace
# Segundos que a ultima olhada vale antes de ligar a camera de novo.
ROSTO_CACHE = _env_float("ORION_ROSTO_CACHE", 90.0)
# Se a camera nao te ver, o pedido e recusado. Desligado por padrao: a camera
# erra por motivos banais (voce esta olhando pro lado, a luz mudou) e trancar
# o assistente por isso irrita mais do que protege.
EXIGIR_ROSTO = _env_bool("ORION_EXIGIR_ROSTO", False)

# ------------------------------------------------------------------ conversa
# Depois de responder, ele continua ouvindo por alguns segundos SEM precisar
# do nome de novo. E o que transforma comando solto em conversa:
#     "Orion, que horas sao?"  ->  "Sao oito e meia."
#     "e amanha, tem feriado?" ->  (segue no mesmo assunto, sem repetir o nome)
CONVERSA_LIGADA = _env_bool("ORION_CONVERSA_LIGADA", True)
# Quanto tempo ele espera voce emendar a proxima frase.
CONVERSA_JANELA = _env_float("ORION_CONVERSA_JANELA", 4.5)
# Teto de turnos seguidos, para um radio ligado nao conversar sozinho com ele.
CONVERSA_MAX_TURNOS = int(_env("ORION_CONVERSA_MAX_TURNOS", "8"))

# ---------------------------------------------------------------------- boca
# Qual motor de voz usar:
#   edge        gratis, online, neural. 3 vozes pt-BR + 11 multilingues.
#   elevenlabs  a melhor qualidade que existe hoje, e a mais rapida.
#               Precisa de chave. O plano gratis da ~10 mil caracteres/mes,
#               que a esse tamanho de resposta sao umas 160 falas no mes.
#   sapi        a voz do Windows. Feia, mas offline e instantanea.
VOZ_MOTOR = _env("ORION_VOZ_MOTOR", "edge")

# O Edge tem exatamente tres vozes pt-BR: Antonio (masc), Francisca (fem) e
# Thalita (fem). A Thalita e da geracao multilingue, mais nova -- e a diferenca
# se ouve nas pausas e nas emendas, que e onde as vozes antigas soam locutor de
# aeroporto. Para ouvir as candidatas lado a lado:
#     python -m orion --voz-dela
VOZ = _env("ORION_VOZ", "pt-BR-ThalitaMultilingualNeural")

# --- ElevenLabs (so importa se VOZ_MOTOR=elevenlabs) ---
ELEVEN_CHAVE = _env("ELEVENLABS_API_KEY", "") or _env("ORION_ELEVEN_CHAVE", "")
# O id da voz, nao o nome. Pegue com `python -m orion --vozes`.
ELEVEN_VOZ = _env("ORION_ELEVEN_VOZ", "")
# flash_v2_5  = metade do custo, ~75 ms de latencia, 32 idiomas
# multilingual_v2 = um pouco melhor de prosodia, mais caro e mais lento
ELEVEN_MODELO = _env("ORION_ELEVEN_MODELO", "eleven_flash_v2_5")
ELEVEN_ESTABILIDADE = _env_float("ORION_ELEVEN_ESTABILIDADE", 0.45)
ELEVEN_SEMELHANCA = _env_float("ORION_ELEVEN_SEMELHANCA", 0.8)
# 0 = neutro. Acima disso ele "atua" mais, o que as vezes vira exagero.
ELEVEN_ESTILO = _env_float("ORION_ELEVEN_ESTILO", 0.15)
# A velocidade muda o carater da voz mais do que o timbre. A mesma Thalita a
# +12% soa apressada e a +0% soa calma -- e o primeiro ajuste a mexer se ela
# parecer atropelada. Numero negativo passa de calmo para arrastado depressa.
VOZ_VELOCIDADE = _env("ORION_VOZ_VELOCIDADE", "+0%")
VOZ_TOM = _env("ORION_VOZ_TOM", "+0Hz")
FALAR = _env_bool("ORION_FALAR", True)

# -------------------------------------------------------------------- cerebro
# Caminho do executavel do Claude Code.
CLAUDE_BIN = _env("ORION_CLAUDE_BIN", "claude")
# Pasta onde o Claude trabalha quando voce pede uma tarefa.
# Manter isso apontado para uma pasta especifica e o que impede o assistente
# de sair mexendo no disco inteiro por causa de um comando mal entendido.
CLAUDE_PASTA = Path(_env("ORION_CLAUDE_PASTA", str(RAIZ / "workspace")))
# Modo de permissao do Claude Code em modo nao-interativo.
#   acceptEdits       -> aceita edicoes de arquivo, mas trava em comandos de shell
#   bypassPermissions -> nao pergunta nada (e o que faz o assistente ser util,
#                        e tambem o que exige que CLAUDE_PASTA seja uma pasta
#                        que voce nao se importa de ver mexida)
CLAUDE_PERMISSAO = _env("ORION_CLAUDE_PERMISSAO", "bypassPermissions")

# Discos e pastas que ele pode alcancar, separados por ponto-e-virgula.
# Vazio = so a CLAUDE_PASTA. Com os discos aqui, ele mexe na maquina inteira.
CLAUDE_DISCOS = _env("ORION_CLAUDE_DISCOS", "")

# Pedidos destrutivos sao lidos de volta e confirmados por voz antes de rodar.
# Isto NAO limita o acesso -- so exige um "sim" quando o comando apaga coisas.
# Existe porque a entrada dele e um microfone: um ruido ja foi transcrito como
# "Ameca!" neste log, e um video tocando na caixa de som tambem vira texto.
CONFIRMAR_DESTRUTIVO = _env_bool("ORION_CONFIRMAR_DESTRUTIVO", True)
# Modo enxuto (--safe-mode): sobe o Claude SEM as suas 126 skills do perfil,
# sem CLAUDE.md, plugins, hooks, MCP e comandos custom.
# Medido nesta maquina, no mesmo par de perguntas:
#     completo   subida 9,4 s   US$ 0,24
#     enxuto     subida 6,0 s   US$ 0,10
# Para o que se pede falando -- arquivo, site, pergunta -- as skills nao entram
# em jogo e voce paga por elas em todo turno. Desligue se quiser as skills.
CLAUDE_ENXUTO = _env_bool("ORION_CLAUDE_ENXUTO", True)
# Minutos parado antes de derrubar o processo do Claude. Importa quando ele
# fica ligado o dia inteiro por dois motivos:
#   1. a conversa acumula. Cada turno reenvia o historico, entao depois de
#      cinquenta idas e vindas voce paga por todas elas em toda pergunta.
#   2. o processo segura RAM sem estar fazendo nada.
# Derrubar nao custa nada; a proxima pergunta paga ~14 s para subir de novo,
# e o "deixa eu ver" preenche essa espera. Zero desliga a reciclagem.
CLAUDE_RECICLAR_APOS = _env_float("ORION_CLAUDE_RECICLAR_APOS", 30.0)
# Segundos ate desistir de uma tarefa.
CLAUDE_TIMEOUT = _env_float("ORION_CLAUDE_TIMEOUT", 600.0)
CLAUDE_MODELO = _env("ORION_CLAUDE_MODELO", "")  # vazio = o padrao da sua conta

# ------------------------------------------------------------------- janela
JANELA_LARGURA = int(_env("ORION_JANELA_LARGURA", "360"))
JANELA_ALTURA = int(_env("ORION_JANELA_ALTURA", "460"))
# EXPERIMENTAL. Fundo transparente de verdade, so a esfera flutuando na area
# de trabalho. Testado aqui: o WebView2 do Windows 11 nao compoe o alfa direito
# e a janela inteira vira um bloco da cor do estado. Deixe desligado ate a
# Microsoft resolver; o painel escuro com cantos arredondados fica melhor.
JANELA_TRANSPARENTE = _env_bool("ORION_JANELA_TRANSPARENTE", False)
JANELA_SEMPRE_NO_TOPO = _env_bool("ORION_JANELA_TOPO", True)
# Vivendo em segundo plano o dia inteiro, uma esfera fixa na frente de tudo
# cansa. Com isto ligado ele fica so na bandeja e a esfera aparece quando ele
# acorda, sumindo de novo quando a conversa acaba.
JANELA_AUTO = _env_bool("ORION_JANELA_AUTO", True)
# Comeca escondido (o modo de quem sobe junto com o Windows).
JANELA_INICIAR_ESCONDIDA = _env_bool("ORION_JANELA_INICIAR_ESCONDIDA", False)

# ------------------------------------------------ o que SO_PELO_ATALHO desliga
# Aplicado aqui, depois de todo mundo existir, para nao depender da ordem das
# linhas acima. Sobrescreve mesmo o que estiver no .env: quem pediu para ela
# nao escutar nao quer descobrir que uma linha esquecida manteve a camera viva.
if SO_PELO_ATALHO:
    WAKE_LIGADO = False
    ESCUTA_SEMPRE = False
    VISAO_SEMPRE = False

# O microfone so e aberto quando preciso. Vale quando nada mais o consome de
# forma continua -- sem detector de nome e sem escuta de ambiente, um stream
# aberto o dia inteiro nao serve para nada e ainda segura o dispositivo.
MICROFONE_SOB_DEMANDA = not WAKE_LIGADO and not ESCUTA_SEMPRE

# ------------------------------------------------------------------- arquivos
PASTA_LOGS = RAIZ / "logs"
PASTA_TEMP = RAIZ / ".cache"
PASTA_NAVEGADOR = PASTA_TEMP / "chrome-orion"  # perfil do Playwright
HISTORICO = PASTA_LOGS / "historico.jsonl"

for _pasta in (PASTA_LOGS, PASTA_TEMP, CLAUDE_PASTA):
    _pasta.mkdir(parents=True, exist_ok=True)
