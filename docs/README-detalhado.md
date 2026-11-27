# Orion — assistente pessoal de voz para Windows

Uma esfera 3D que fica no canto da tela, escuta quando você chama, faz o que
você pede e avisa quando terminou.

Não é um menu de comandos decorados: o que não cai num reflexo local vai para o
**Claude Code que já está instalado nesta máquina**, com ferramentas de verdade
— ler e escrever arquivo, rodar comando, pesquisar na web. Por isso
"organiza minha pasta de downloads por tipo" simplesmente funciona.

---

## Instalar

Windows, Python 3.10+, e o [Claude Code](https://claude.com/claude-code) já
instalado e logado — é ele o cérebro.

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt

.venv\Scripts\python baixar_modelos.py          REM 64 MB de pesos de terceiros
copy .env.example .env                          REM e ajuste o que for seu
```

Faltam duas coisas que **não vêm no repositório porque dependem de você**:

```bat
REM 1. o detector do nome dela. ~10 min, e roda sozinho.
.venv\Scripts\python treinar_wake\gerar_vozes.py
.venv\Scripts\python treinar_wake\treinar_local.py --nome taylor

REM 2. a sua voz: para ela te atender e para obedecer só você. ~9 min.
.venv\Scripts\python -m orion --me-conhecer
```

O passo 1 treina com quatorze vozes sintetizadas e já funciona. O passo 2 é o
que faz diferença de verdade — **nenhuma daquelas vozes é a sua, nem o seu
microfone, nem a sua sala**, e para um detector que só precisa reconhecer uma
pessoa, algumas dezenas de amostras dessa pessoa valem mais que milhares de
vozes de outras.

Sem o passo 2 ela ainda atende pelo **Ctrl+Alt+J**, que nunca passa por
detector nenhum. Você nunca fica trancado do lado de fora.

---

## Rodar

```bat
Orion.bat
```

Ou, para ver os logs enquanto ele trabalha:

```bat
.venv\Scripts\python.exe -m orion
```

| Modo | Comando |
|---|---|
| Completo (esfera + voz + wake word) | `python -m orion` |
| **Segundo plano** (só bandeja) | `python -m orion --oculto` |
| Sem a janela, só voz | `python -m orion --sem-janela` |
| **Digitando** (ótimo para testar) | `python -m orion --texto` |
| Listar microfones | `python -m orion --microfones` |
| **Escolher o microfone de ouvido** | `python -m orion --escolher-microfone` |
| Medidor de nível ao vivo | `python -m orion --nivel` |
| Calibrar o limiar de voz | `python -m orion --calibrar` |
| **Ouvir as vozes femininas** | `python -m orion --voz-dela` |
| Ouvir todas as vozes | `python -m orion --vozes --todas` |
| **Ela te conhecer** (voz + wake word) | `python -m orion --me-conhecer` |
| Baixar os modelos | `python baixar_modelos.py` |
| Ver só a esfera | `python teste_orbe.py` |
| Testar os reflexos | `python teste_reflexos.py` |
| Testar lembretes e conversa | `python teste_dialogo.py` |
| **Testar a escuta** (VAD, corte, ruído) | `python teste_escuta.py` |
| **Abrir o painel** | bandeja → Painel, ou *"abre o painel"* |
| Testar as rotinas | `python teste_rotinas.py` |
| **Caçar escape comido** | `python teste_fontes.py` |
| **Testar o wake word ao vivo** | `python treinar_wake/testar.py` |

**Como chamar:** diga o nome dela, aperte **Ctrl+Alt+J**, ou clique na esfera.

---

## Vivendo em segundo plano

```bat
python instalar.py            REM sobe junto com o Windows
python instalar.py --status   REM confere como está
python instalar.py --remover  REM desfaz
```

Cria uma tarefa no Agendador do Windows, **sem pedir administrador**. Três
decisões que valem explicação:

**Sobe 40 segundos depois do logon.** Subir junto com tudo deixaria o Orion
disputando CPU e disco justamente quando precisa carregar o Whisper. Com o
atraso ele sobe numa máquina já calma — medido aqui: **8 segundos** do início
até estar 100% pronto, com os modelos em cache.

**Começa escondido.** Uma esfera fixa na frente de tudo o dia inteiro cansa.
Ele fica só no ícone da bandeja; a esfera **aparece quando ele acorda** e some
quando a conversa acaba. Se você abrir pela bandeja para olhar, ela fica
fixada e não some sozinha.

**Só existe um.** Um mutex nomeado do Windows impede a segunda cópia. Isso
deixa de ser detalhe no momento em que ele sobe sozinho: você esquece que ele
já está lá, clica no atalho, e as duas cópias disputam o microfone — cada uma
levando metade dos blocos de áudio. O sintoma (ele passa a ouvir metade das
frases) é horrível de diagnosticar.

### Nunca ficar surdo

"Sempre ativo" tem dois inimigos, e os dois acontecem de verdade:

**O microfone morre sem avisar.** Você tira o fone, o driver reinicia, o
Windows troca o padrão. O fluxo continua *aberto* e não levanta erro nenhum —
simplesmente para de entregar áudio. De fora parece que o Orion só não está
sendo chamado, e ele passaria o dia inteiro assim. Por isso a supervisão mede
**tempo desde o último bloco** em vez de esperar uma exceção: passou de 6
segundos sem áudio, ela fecha e reabre. Testado matando o fluxo por baixo —
recuperou em 4,5 segundos.

**O microfone certo aparece depois.** Você liga o PC, o Orion sobe sozinho, e
só então você pluga o headset. A supervisão percebe e troca — e para isso ela
reinicializa o PortAudio, porque a lista de dispositivos é montada uma única
vez, no arranque, e sem isso um aparelho plugado agora simplesmente não existe.

**E se o processo cair.** A tarefa do Agendador tem dois gatilhos: o logon, e
uma repetição a cada 15 minutos. Como a política é `IgnoreNew`, a repetição não
faz nada quando ele já está de pé — e o levanta quando não está. Por isso o
"Sair" da bandeja é temporário; para desligar de vez, `python instalar.py
--remover`.

E ele recicla o cérebro depois de **30 minutos parado**. Numa conversa única
que dura o dia inteiro, cada turno reenvia o histórico — a pergunta das seis da
tarde pagaria por tudo que você falou de manhã. Derrubar o processo não custa
nada; a próxima pergunta paga os ~14 s de subida, e o *"deixa eu ver"* cobre a
espera.

---

## O fluxo de um pedido

```
"Orion"       ──▶  grava até você parar de falar  ──▶  Whisper transcreve
              ──▶  é um reflexo?  ──sim──▶  faz e fala          (~0,2 s)
                        │
                        └──não──▶  Claude Code executa  ──▶  fala o resultado
                                                        ──▶  e notifica, se demorou
```

Se o Claude passar de **7 segundos**, o Orion fala *"deixa comigo, te aviso
quando terminar"*, devolve o microfone para você e continua trabalhando em
segundo plano. Quando termina, ele fala o resultado e dispara uma notificação
do Windows — que é o que serve para quando você já saiu da frente do PC.

---

## As peças

| Arquivo | O que faz |
|---|---|
| [ui/orbe.html](ui/orbe.html) | A esfera. Three.js, ruído simplex no vertex shader. |
| [orion/interface.py](../orion/interface.py) | A janela (WebView2) e a ponte com o JavaScript. |
| [orion/audio/ouvido.py](../orion/audio/ouvido.py) | Um único stream do microfone, compartilhado. |
| [orion/audio/wake.py](../orion/audio/wake.py) | O wake word — openWakeWord, offline. |
| [orion/audio/transcricao.py](../orion/audio/transcricao.py) | Whisper local (faster-whisper, CPU). |
| [orion/voz.py](../orion/voz.py) | A fala — edge-tts, com o Windows SAPI de reserva. |
| [orion/falas.py](../orion/falas.py) | As várias formas de dizer a mesma coisa. |
| [orion/audicao.py](../orion/audicao.py) | Toca todas as vozes para você escolher. |
| [orion/audio/wake_proprio.py](../orion/audio/wake_proprio.py) | O detector do nome, em duas etapas. |
| [treinar_wake/](../treinar_wake/) | Gera amostras, treina e testa o wake word. |
| [orion/instancia.py](../orion/instancia.py) | Impede a segunda cópia de disputar o microfone. |
| [instalar.py](../instalar.py) | Inicialização automática com o Windows. |
| [orion/brain/reflexos.py](../orion/brain/reflexos.py) | O que ele resolve sozinho, por regex. |
| [orion/brain/claude.py](../orion/brain/claude.py) | O cérebro — processo do Claude Code mantido quente. |
| [orion/skills/](../orion/skills/) | Sites, volume, programas, mídia, print, hora. |
| [orion/skills/lembretes.py](../orion/skills/lembretes.py) | Lembretes e temporizadores, com parser de "meia hora". |
| [orion/app.py](../orion/app.py) | Junta tudo e coordena as threads. |

---

## O que ele resolve sozinho

Sem gastar chamada ao modelo, resposta em milissegundos:

```
abre o youtube            entra no github           abre o bloco de notas
pesquisa X no google      procura Y no youtube      toca Legião Urbana
aumenta o volume          volume para 30            tira o som
fecha o spotify           tira um print da tela     bloqueia a tela
que horas são             que dia é hoje            para / cala a boca
```

Tudo o que não casar com esses padrões vira tarefa para o Claude. E é assim de
propósito: `_abrir` que não reconhece o alvo devolve `None` em vez de chutar, e
o pedido desce para quem sabe pensar.

O histórico fica em `logs/historico.jsonl` — vale olhar de vez em quando para
descobrir o que você pede sempre e que merece virar reflexo novo.

---

## Números medidos nesta máquina

O processo do Claude fica **vivo entre as perguntas**. A diferença é grande:

| | 1ª pergunta | 2ª | 3ª |
|---|---|---|---|
| Abrindo um `claude -p` por pergunta | 19,3 s | 10,1 s | — |
| Processo quente | 13,9 s | **2,9 s** | **1,4 s** |
| Processo quente + aquecido no arranque | **2,0 s** | 2,8 s | — |

Os 12,5 s de subida acontecem enquanto o programa carrega, não enquanto você
espera.

E o `--safe-mode` (ligado por padrão). Medi de novo, **três rodadas de cada
lado** com a mesma pergunta — a primeira medição que fiz foi de uma amostra só
e não se sustentou:

| | tempo | custo por pergunta |
|---|---|---|
| sem as skills do perfil | 2,9 s | **US$ 0,0917** |
| com as 126 skills | 3,1 s | US$ 0,1821 |

Ligar as skills **dobra o custo** e ganha 0,1 s. E elas são sobre programar —
`design-first-ui-prompting`, `prompt-engineering`, `context-budget` — não sobre
operar uma máquina por voz. Se quiser mesmo: `ORION_CLAUDE_ENXUTO=false`.

O conhecimento que ele realmente precisa está em
[assets/manuais/](../assets/manuais/), lidos sob demanda — veja abaixo.

---

## Ele conversa, não atende comando solto

Depois de responder, o Orion **continua ouvindo por 4,5 segundos** sem precisar
do nome de novo. Você emenda a próxima frase e ele entende — inclusive o
contexto, porque o Claude por trás é a mesma sessão:

```
você   Orion, que horas são?
Orion  São oito e trinta e nove.
você   e amanhã tem feriado?          ← sem repetir o nome
Orion  Não, amanhã é domingo comum.
você   então me lembra em 20 minutos de sair
Orion  Combinado, te aviso em 20 minutos.
```

Se você ficar quieto, ele volta a dormir sozinho. O teto de 8 turnos seguidos
existe para um rádio ligado não conversar sozinho com ele a noite inteira.

**Enquanto o Claude pensa, ele fala.** Passando de ~1 segundo de silêncio, sai
um *"deixa eu ver"* ou *"um segundo"* — porque é nesse vazio que a gente sempre
acha que o assistente não ouviu. Se a resposta chega antes disso, ele não diz
nada: anunciar que vai pensar e responder no mesmo fôlego soaria bobo.

E ele sabe que horas são: às 20h, "bom dia" é respondido com **"boa noite"**,
não com um "bom dia" papagaiado.

---

## O wake word "Orion", treinado aqui

Não existe modelo pronto para esse nome — conferi os 241 da coleção da
comunidade. E o caminho oficial (Colab com GPU) tem um problema para nós: o
gerador de amostras dele fala **inglês**, então "Orion" sairia como
*"uh-RYE-un"* e você fala *"o-ri-ÔN"*.

Treinei localmente, sem GPU e sem Colab, usando as **14 vozes neurais que já
falam português** para gerar as amostras. Levou 10 minutos.

Funciona em duas etapas, e as duas existem por um motivo medido:

**Etapa 1 — o classificador** (~3% de um núcleo, sempre ligado). Reaproveita os
modelos ONNX do openWakeWord, que convertem áudio em embeddings, e um
classificador pequeno decide. Sozinho ele erra 0,86% por janela — a 12 janelas
por segundo, seriam muitos falsos por minuto.

**Etapa 2 — o Whisper confere** (410 ms, só no disparo). Transcreve os últimos
2 segundos e confirma que o nome está lá. Rejeita "oriente", "avião", "não";
aceita "Orion", "Oriom", "o rion".

A segunda etapa só é viável porque roda apenas nos disparos: medi antes de
escolher, e transcrever continuamente custaria **86% de um núcleo**.

Somam-se a isso os **quadros seguidos**: a palavra dura ~0,6 s e aparece em
várias janelas em sequência, então um pico isolado é descartado. Medido neste
ambiente, com a conferência desligada: **0 disparos em 2 minutos**.

Para treinar o seu (ou retreinar com a sua voz, o que melhora muito):
[treinar_wake/LEIA-ME.md](../treinar_wake/LEIA-ME.md).

---

## Atender quando você chama, terminar quando você para

Duas metades do mesmo problema, e as duas estavam quebradas por motivos que só
aparecem medindo.

### Terminar quando você para de falar

O gravador decidia pelo **volume**: passou de `LIMIAR_VOZ`, é fala. Isso falha
nos dois extremos, e falha em silêncio. Medido com fala real nesta máquina:

| sinal | RMS | pela regra de volume | pelo VAD |
|---|---|---|---|
| você falando baixo | 0,0034 | **silêncio** (limiar 0,006) | fala, em 85% dos blocos |
| ruído branco alto | 0,1499 | **fala** (25× o limiar) | 0% |
| zumbido de 60 Hz | 0,1414 | **fala** | 0% |

São exatamente os dois sintomas que se sente: ser cortado no meio da frase
quando fala baixo, e ele gravar vinte segundos de ventilador e mandar para o
Whisper. Agora quem decide é o **Silero VAD**, que julga pelo formato do som e
não pela energia — e que já vinha dentro do `faster-whisper`, então não há
dependência nova. Custa **4 ms por segundo de áudio**, menos de 1% de um núcleo.

Junto vieram duas correções menores e reais:

- **O silêncio que encerra é contado em áudio, não no relógio.** O Whisper e o
  Claude rodam nas outras threads da mesma máquina; quando um deles segura a
  CPU por um segundo, o relógio anda e o áudio não — e pelo relógio esse
  engasgo vira *"ele parou de falar"*, cortando a frase no meio.
- **Sobra de 0,4 s antes do início.** Quando o detector percebe que você
  começou, você já falou uns 100 ms — e *"abre"* sem o "a" vira outra palavra.

Provado por [teste_escuta.py](../teste_escuta.py), que injeta áudio de verdade na
fila do microfone e mede onde o corte cai. Falando ao microfone isso é só
impressão.

### Atender sempre que você chama

O log de uso real entregou a causa, e não era onde eu procurava:

```
23:47:13  candidato a chamado (confianca 0.99)
23:47:15  conferencia reprovou: 'Tê-lo!'
23:47:18  candidato a chamado (confianca 0.86)
23:47:19  conferencia reprovou: 'Talvez não?'
```

O classificador **acertava com 0,99 de confiança**. Quem jogava fora era a
segunda etapa: o Whisper `tiny` é ruim de nome próprio, escrevia "Tê-lo", e a
lista de grafias não tinha isso. A segunda etapa existe para filtrar candidato
duvidoso — deixá-la vetar a primeira quando a primeira está convicta troca o
erro barato (um *"oi?"* à toa) pelo único erro que estraga o assistente: você
falar e nada acontecer.

Três camadas, nesta ordem:

1. **Confiança alta dispensa a conferência.** Acima de `0.85`, passa direto.
2. **O verificador é primado com o nome.** Medido, com o nome sintetizado em
   três vozes: sem prompt `'Deimos.'` `'Tê ir ver.'` `'Taylor'`; com prompt
   `'Deimos.'` `'Taylor.'` `'Taylor.'` — conserta um caso de três, de graça.
3. **Semelhança, não grafia exata.** Duas edições de distância de alguma
   grafia conhecida ("telo" → "tailo"), com uma lista de veto para palavras
   comuns que caem perto: *tela* fica a **uma** edição de "teila", e você fala
   de tela o tempo todo com ela.

Ao vivo, na primeira chamada depois da mudança:

```
candidato a chamado (confianca 0.89)
aceito direto: confianca acima de 0.85
```

## Ela ouve e vê sempre — e isso nunca vira comando

Ligado por `ORION_ESCUTA_SEMPRE` e `ORION_VISAO_SEMPRE`, **desligado no código**:
ninguém deveria clonar este projeto e ganhar um gravador de sala sem ter pedido.

> **A regra que sustenta tudo:** o que entra por aqui **nunca vira ação**.
> Executar continua exigindo o nome dela ou Ctrl+Alt+J, que passam pela
> verificação de voz e pela confirmação de comando destrutivo. Ambiente é só
> **contexto**. Sem isso, uma televisão ligada mandaria na máquina — e neste
> mesmo log já houve ruído transcrito como `'Ameça!'`.

E o preço honesto: **quem mais falar perto do computador também é transcrito.**
Não há como separar — o microfone não sabe de quem é a voz antes de transcrever.

### O custo é o que define o desenho

| | custo medido |
|---|---|
| VAD contínuo | **0,46%** de um núcleo |
| Whisper, só nos trechos com fala | ~33% de um núcleo **enquanto** há fala |
| transcrever tudo, sem filtro | **86%** de um núcleo, o dia inteiro |
| câmera aberta, detectando cada quadro | ~100% de um núcleo |
| câmera aberta, olhando a cada 5 s | **4,1%** de um núcleo |
| câmera aberta, olhando a cada 10 s | 3,9% de um núcleo |
| abrir e fechar a câmera a cada olhada | **1,8 s** por olhada |

Duas conclusões, e a segunda me surpreendeu:

- **O VAD é o porteiro do Whisper.** Transcrever silêncio custa o mesmo que
  transcrever fala, e a sala fica calada quase o tempo todo. Com o porteiro, o
  gasto acompanha quanto se fala, não quantas horas o programa ficou ligado.
- **Espaçar a detecção quase não economiza.** 5 s e 10 s custam praticamente o
  mesmo, porque o gasto está em manter o *stream* aberto, não em detectar. Eu
  tinha estimado 1,3% dividindo o custo por quadro — a conta ignorava
  justamente a parte que domina.

### Presença precisa de inércia

O primeiro teste ao vivo mostrou isto, a cada cinco segundos:

```
visao: ficou vazio  ·  visao: voce apareceu  ·  visao: ficou vazio
```

Virar a cabeça não é sair da sala. Aparecer é imediato; **sumir só depois de
insistir por 40 s** (`ORION_VISAO_AUSENTE_APOS`). O texto do que se ouve não vai
para o log — ele fica em disco para sempre, e isto é tudo o que for falado por
perto. Fica só a evidência de que funcionou; para guardar o texto,
`ORION_ESCUTA_REGISTRAR=true`.

---

## O painel

```bat
REM na bandeja: clique direito -> Painel      ou, falando: "abre o painel"
```

A ideia veio do [OpenJarvis](https://github.com/open-jarvis/OpenJarvis), que
organiza um assistente em agentes com três modos de execução e não amarra tudo
a um único modelo. As duas coisas **já existiam aqui**, espalhadas pelo código,
sem nome e sem lugar para olhar. O painel não inventa mecânica: dá nome ao que
já roda, mostra quanto cada caminho custa, e deixa trocar o que dá para trocar
sem abrir o `.env` e reiniciar.

| modo | rotas |
|---|---|
| **sob demanda** | Reflexos, Memória, Tela, Cérebro |
| **agendado** | Lembretes |
| **contínuo** | Escuta, Visão |

A esfera aparece no canto do painel — o mesmo `orbe.html`, num iframe, dirigido
pelo mesmo estado. Não é uma segunda cara, é a mesma.

### Não depender de uma IA só

O que dá para fazer **hoje**, medido na mesma pergunta trivial:

| modelo | tempo | custo | resposta |
|---|---|---|---|
| padrão da conta | 4,8 s | US$ 0,3684 | "Fevereiro tem 29 dias em anos bissextos." |
| **haiku** | 5,0 s | **US$ 0,0694** | "Fevereiro tem 29 dias em um ano bissexto." |
| sonnet | 5,5 s | US$ 0,2699 | idem |

Mesma resposta, mesmo tempo, **5,3× mais barato**. O painel troca o modelo ao
vivo com o preço ao lado.

O que **não** dá: manter dois cérebros quentes ao mesmo tempo. Cada processo do
Claude ocupa 200–420 MB, e esta máquina tem 15,4 GB com 2,8 GB livres. Então o
que se entrega é a escolha, visível — não um roteador automático que eu não
teria como sustentar em memória.

---

## Só quando eu chamar

Uma chave desliga **tudo que escuta ou olha por conta própria** — palavra de
despertar, escuta de ambiente e câmera. Ela passa a atender só pelo atalho de
teclado (ou pelo clique na esfera).

```
ORION_SO_PELO_ATALHO=true
```

O que faz isso ser de verdade e não teatro: **o microfone nem fica aberto.**
Desligar só o detector deixaria o dispositivo em uso, com a luz do headset
acesa e o áudio entrando numa fila que ninguém lê — *"escutando e ignorando"*,
que não é o que alguém quer dizer quando pede para ela não escutar. Aqui o
microfone é aberto quando você aperta a tecla e fechado quando a conversa
acaba.

Verificado pelo registro do próprio Windows, que anota quem usa o microfone:

```
Ctrl+Alt+J   →  microfone aberto  12:38:53
conversa                          ...
fim          →  microfone fechado 12:39:23
```

O preço: a primeira meia palavra depois do atalho pode se perder, porque abrir
o dispositivo leva uns 300 ms. Fale depois de ver a esfera acender.

> **Despedir-se não é desligar.** Isto derrubou o assistente duas vezes num
> mesmo dia antes de eu ver a causa. Um único padrão juntava `tchau` com
> `desliga`, e as duas coisas fechavam o **programa** — então dizer tchau
> matava o atalho de teclado junto, e neste modo é o assistente inteiro
> desaparecendo por causa de uma despedida educada. Pior: o padrão aceitava
> `desliga` solto, que é como começa `desliga o som`. Agora despedida acaba a
> conversa, fechar o programa exige dizer com todas as letras (*"desliga
> você"*, *"encerra o programa"*), e `desliga o som` muta.

---

## Rotinas — o que ela faz sozinha

Os lembretes que já existiam são **pontuais** e vivem na memória do processo:
*"me avisa em dez minutos"*. Fecha o programa, some tudo. Isso resolve um tipo
de pedido e não resolve o outro — *"todo dia de manhã me diz o que mudou no
projeto"* não é um lembrete, é uma rotina.

```
todo dia às 8 da manhã me diga o resumo das notícias
toda segunda às 9 me diga o que ficou pendente da semana passada
a cada 2 horas me lembra de levantar da cadeira

quais são as minhas rotinas   ·   cancela a rotina do backup
```

Três decisões que estão lá desde a primeira linha:

- **Espera você aparecer.** Uma rotina que fala para uma sala vazia é pior que
  inútil: gasta dinheiro, some, e você nunca soube que existiu. Ela segura até
  a câmera te ver, e só desiste depois de três horas — o resumo da manhã às
  seis da tarde não serve para nada. Sem câmera ligada, *"não sei"* conta como
  presente: é melhor falar à toa do que emudecer por engano.
- **Uma vez por dia, não uma por minuto.** O relógio é conferido a cada meio
  minuto; sem marcar o que já rodou, a rotina das 8:00 dispararia dezenas de
  vezes seguidas.
- **A janela é de uma hora.** O computador pode estar desligado às 8:00 em
  ponto. Ligando às 8:20, a rotina da manhã ainda faz sentido; às 9:30, não.

Um lembrete puro (*"me lembra de levantar"*) é só falado — mandar isso ao
cérebro pagaria para ele repetir a frase de volta. Pior: passando pelo caminho
normal, *"me lembra de X"* seria entendido como pedido para **criar** um
lembrete, e a rotina viraria uma fábrica de lembretes.

> **Um bug de doze horas.** *"Todo dia às 7 da tarde"* virava **07:00**. No
> relógio a tarde acaba às 18h, mas ninguém marca nada dizendo "às dezenove" —
> diz "sete da tarde", e quer dizer 19h. Cortar a faixa em seis fazia a rotina
> da noite disparar de manhã, calada. Está em [teste_rotinas.py](../teste_rotinas.py),
> junto com o disparo único, a janela de uma hora e a espera por presença.

---

## Lembretes e mídia

Duas coisas que não merecem acordar um modelo de linguagem — são conta de
somar e tecla de teclado:

```
me lembra em 10 minutos de tirar o bolo     temporizador de meia hora
me avisa daqui a uma hora e meia            quais lembretes eu tenho
cancela os lembretes                        um minutinho

pausa          continua        toca de novo
próxima        pula essa       volta a música
```

O parser entende `10 minutos`, `meia hora`, `uma hora e meia`, `45 segundos`,
`vinte minutos`, `quarenta e cinco minutos` e até `um minutinho` — que é como
se fala de verdade. Os lembretes vivem enquanto o Orion estiver aberto; um que
sobrevivesse a reinicialização já seria agenda, e agenda tem calendário.

---

## A voz

Timbre bom não salva um assistente que responde *"Abrindo YouTube."* idêntico
pela quinquagésima vez — é a repetição que denuncia a máquina. Por isso cada
resposta tem várias formas em [orion/falas.py](../orion/falas.py), e ele nunca
repete a que acabou de usar:

```
Abrindo YouTube.  ·  YouTube, na tela.  ·  Pode deixar.  ·  Já abri.  ·  Lá vai.
```

A voz padrão é feminina e calma: **Thalita**, a mais nova das três pt-BR do
Edge, a +0% de velocidade.

O Edge tem exatamente três vozes em português do Brasil — Antonio, Francisca e
Thalita — então a escolha é curta. O que amplia o leque são as multilíngues de
outros locales, que falam português com um fio de sotaque.

**A velocidade muda mais o caráter do que o timbre.** A mesma Thalita a +12%
soa apressada e a +0% soa calma; é o que se ouve primeiro. Por isso a audição
já toca cada candidata no ajuste em que ela faz sentido:

```bat
python -m orion --voz-dela        REM 8 candidatas femininas, já ajustadas
python -m orion --vozes --todas   REM todas as 15, no ajuste atual
```

Escolhida, vão três linhas para o `.env`:

```
ORION_VOZ=pt-BR-ThalitaMultilingualNeural
ORION_VOZ_VELOCIDADE=+0%      # mais alto = mais rápido; +12% soa apressada
ORION_VOZ_TOM=+0Hz            # negativo = mais grave
```

Ela também **fala de si no feminino**. Parece detalhe e não é: *"Taylor
pronto"* dito por voz de mulher quebra a ilusão no primeiro segundo do dia.
Isso vale em dois lugares — as formas fixas em `falas.py` e a instrução dada
ao Claude — e trocar para voz masculina exige mexer nos dois.

### Os três motores

| Motor | Qualidade | Custo | Vozes pt-BR |
|---|---|---|---|
| `edge` (padrão) | boa | grátis | 3 nativas + 11 multilíngues |
| `elevenlabs` | a melhor que existe | ~10 mil caracteres/mês grátis | milhares |
| `sapi` | ruim, mas offline | grátis | 1 |

Se você quer aquela narração da ElevenLabs, é isto:

```bat
python -m orion --vozes --eleven
```

Ele passeia pela **biblioteca compartilhada** deles — milhares de vozes da
comunidade, filtradas por português e feminino — e toca a prévia de cada uma.
O detalhe que faz isso valer: **ouvir prévia não gasta crédito**. Dá para
escutar cem vozes sem tirar um caractere da cota; só a síntese de verdade
cobra. Gostou de alguma, cole o id no `.env`:

```
ORION_VOZ_MOTOR=elevenlabs
ELEVENLABS_API_KEY=sk_...
ORION_ELEVEN_VOZ=<o id>
```

**A conta que você precisa fazer antes:** o plano grátis dá 10 mil caracteres
por mês. O Orion gasta ~60 por resposta, então são **~160 falas no mês** — umas
5 por dia. O plano de US$ 5 sobe para ~500 falas. É a melhor voz que existe,
mas é medida; o `edge` é ilimitado e não é ruim.

**E o que eu descartei, para você não perder tempo:** Piper (cadu, edresson,
faber, jeff) e Kokoro têm português local mas soam **pior** que o Edge — o
ganho seria só funcionar sem internet. Chatterbox-pt-BR, F5-TTS-pt-br e XTTS-v2
clonam voz e soariam ótimos, mas são modelos de meio bilhão de parâmetros: numa
RX 7600 sem CUDA rodariam em CPU, dezenas de segundos por frase. Inviável para
conversa.

---

## Ele lembra de você

Sem isso o Taylor era um executor com amnésia: reciclava o cérebro a cada 30
minutos e voltava sem saber quem você é, onde ficam suas coisas, como você
gosta das respostas.

```
você   Taylor, lembra que eu prefiro respostas curtas
Taylor Anotado.
você   lembra que meus projetos ficam em A dois pontos barra Claude
Taylor Vou lembrar disso.

(no dia seguinte, depois de reiniciar o PC)
você   o que você sabe sobre mim?
Taylor Sei 2 coisas. Você prefere respostas curtas. Seus projetos ficam em...
```

Fica em `assets/memoria.md`, markdown simples que você pode editar à mão, e vai
inteiro no prompt de **cada** pedido. Por isso tem teto de 4 KB: memória grande
não é memória melhor — é custo fixo somado a toda pergunta, e detalhe
irrelevante competindo com o que importa. Quando estoura, o mais antigo sai.

O `esquece` busca por palavras-chave, não pela frase: você diz *"esquece o que
eu falei sobre projetos"* e o fato guardado é *"meus projetos ficam em
D:\projetos"* — nenhuma das duas frases contém a outra.

---

## Manuais em vez de skills

Ligar as 126 skills do perfil dobra o custo por pergunta, e elas são sobre
**programar** — não sobre operar uma máquina por voz. Mas o Claude precisa de
conhecimento profundo para agir sem errar.

A saída foi dar o mecanismo sem a conta: manuais em
[assets/manuais/](../assets/manuais/) que ele **lê sob demanda**, com a ferramenta
Read, só quando o pedido pede.

| Manual | Quando ele lê |
|---|---|
| [controlar-a-tela.md](../assets/manuais/controlar-a-tela.md) | mexer em programas, clicar, digitar, janelas |
| `a-minha-maquina.md` (pessoal, fora do git) | arquivos, discos, onde ficam as coisas |

O ganho é duplo. O prompt fixo **encolheu de 3163 para 2292 caracteres** — e ele
ia inteiro em toda pergunta, inclusive em "que horas são". E o conhecimento pôde
ficar muito mais completo do que caberia num prompt fixo: receitas prontas,
erros comuns, o que nunca tocar.

Testei se ele realmente consulta:

| pergunta | resposta |
|---|---|
| onde fica a área de trabalho? | o caminho dentro do OneDrive — pegou o detalhe |
| como entrar num canal de voz? | Ctrl+K, escrever, enter, conferir com print |
| posso apagar o `.venv` do orion? | *"Não. Essa é a pasta que faz o assistente funcionar."* |

Nenhuma dessas respostas está no prompt. Ele foi ler.

**Para ensinar coisas novas a ele, escreva um arquivo em `assets/manuais/`** e
cite-o no prompt em `orion/brain/claude.py`. É o caminho barato.

---

## Ele mexe na sua tela

```
você   Taylor, muta o Discord
você   Taylor, sai da call
você   Taylor, abre o Discord e entra no canal geral
```

Há três jeitos de mexer num programa, e **eles não são equivalentes**:

| | Como | Custo | Erra? |
|---|---|---|---|
| 1. Atalho do app | `Ctrl+Shift+M` muta o Discord | 50 ms | nunca |
| 2. Focar + teclas | `Ctrl+K` pula para o canal | ~0,4 s | quase nunca |
| 3. Clicar por coordenada | olha a tela, acha o botão, clica | ~6 s | pode |

O Claude recebe as três e a instrução de **escolher nessa ordem**. Testei se ele
obedece:

> *"se eu pedisse para mutar meu microfone no Discord, qual comando você
> rodaria?"* → **`atalho discord mutar`**
>
> *"e para entrar num canal de voz chamado geral?"* → *"Rodaria `atalho discord
> buscar` para abrir o pulo rápido, escrever geral, mandar Enter e depois
> capturar a tela para confirmar."*

Ele escolheu o caminho confiável em vez de sair clicando, e ainda propôs
conferir o resultado.

### O controle remoto

O que torna isso geral é não ter previsto cada ação no código. O Claude tem
Bash, então recebe as peças e monta a sequência:

```bat
python -m orion.controle janelas                 REM o que está aberto
python -m orion.controle focar Discord
python -m orion.controle atalho discord mutar
python -m orion.controle tela                    REM captura e diz o tamanho
python -m orion.controle clique 0.42 0.61        REM FRAÇÃO, não pixel
python -m orion.controle teclas ctrl+shift+m
python -m orion.controle escrever "texto"
```

**Fração e não pixel** porque a captura de uma tela ultrawide chega ao modelo
redimensionada — uma coordenada medida na imagem reduzida aponta para o lugar
errado na tela real. Fração sobrevive a qualquer redimensionamento.

Os pedidos comuns (`muta`, `desmuta`, `sai da call`, `fica surdo`) são reflexos
locais: instantâneos e de graça, sem passar pelo modelo.

**Uma limitação do Discord:** o `Ctrl+Shift+M` só vale com a janela em foco, por
isso o reflexo foca antes — e isso tira você do que estava fazendo. Se você
configurar um **atalho global** nas opções do Discord (Configurações → Atalhos
de teclado), dá para remover o foco e o mudo fica instantâneo e invisível.

---

## Ele enxerga a sua tela

```
você   Taylor, que erro é esse na tela?
Taylor Deixa eu ver a tela.
       (captura, lê, responde)
```

Testado de verdade, e o resultado foi este:

> *"Visual Studio Code com o Claude Code rodando no projeto Jarvis, à esquerda.
> No meio o Discord, num servidor de amigos. À direita um
> navegador na tela de login do GitHub."*

Cinco segundos, US$ 0,14. Ele lê texto específico, não só descreve.

Dispara com `que erro é esse`, `lê isso pra mim`, `o que está escrito aí`,
`resume essa página`, `tá vendo esse código`. Dez de dez na separação — `abre o
youtube` e `organiza a pasta` não acionam a câmera de tela.

**A captura é pontual** — acontece no instante da pergunta, vai para `.cache/` e
é sobrescrita na próxima. Não há álbum do que passou pela sua tela. Mas ela pega
a **tela inteira**: o que estiver aberto vai junto, Discord e senhas à mostra
inclusive. Desligue com `ORION_VER_TELA=false`.

---

## Ele aprende com o que você pede

```bat
python -m orion --aprender
```

O `historico.jsonl` sempre existiu e ninguém lia. Ele responde uma pergunta que
mais ninguém pode responder: **o que você pede de verdade**.

```
    47  ########################   reflexo local (grátis, instantâneo)
     7  ###                        Claude (uns 10 centavos cada)
     6  ###                        Claude, em segundo plano
     4  ##                         recusados na confirmação
```

E lista os pedidos que você **repete** e que ainda vão ao modelo — cada um
custa dez centavos e três segundos, contra zero e instantâneo se virar reflexo.
Se você pede "abre o spotify" toda manhã e isso vai ao Claude, são trinta
centavos por semana pagos por uma linha de regex que não existe.

---

## Ele reconhece você

Duas biometrias, ambas locais. Nada sai da máquina, e nada de áudio ou imagem
é gravado — o que fica em `assets/` são vetores de números, dos quais não se
reconstrói nem a voz nem o rosto.

```bat
python -m orion --me-conhecer       REM a sessão única, ~9 min
python -m orion --cadastrar-rosto   REM 6 poses, ~1 min
```

`--me-conhecer` existe porque havia **duas tarefas separadas que pediam a mesma
coisa** — você falando ao microfone — e nenhuma das duas funcionava sozinha:
treinar o detector do nome, e cadastrar a sua voz. Agora é uma sessão só, e ela
**escreve os números no `.env` no fim**. A versão anterior imprimia as linhas e
pedia para você copiar; entre terminar de falar quarenta vezes ao microfone e
abrir um editor para colar três linhas, a chance de o passo final nunca
acontecer é alta demais — e aí o trabalho todo não vale nada.

O cadastro **mede a si mesmo** e sugere o limiar. Isso não é detalhe: um limiar
chutado ou tranca você do lado de fora, ou deixa entrar qualquer um — e nos
dois casos você só descobre usando.

> **Um bug que teria custado a sessão inteira.** O treino salvava o modelo como
> `orion.joblib` enquanto o `.env` carrega `taylor.joblib`: os nove minutos
> rodavam, o relatório dizia que deu certo, e o modelo treinado ia parar num
> arquivo que ninguém lê. Corrigido nos dois caminhos.

### A voz autentica o comando

ECAPA-TDNN do WeSpeaker (24 MB, ONNX). Verificado **antes** de transcrever: se
não é você, nem gasta o Whisper nem registra o que foi dito.

```
ORION_SO_MINHA_VOZ=true
ORION_VOZ_LIMIAR=0.45
```

### A câmera diz se você está aí

YuNet acha o rosto (227 KB), SFace o transforma em 128 números (37 MB) — os dois
já vêm no OpenCV. Medido aqui: **0,98 de parecença entre quadros do mesmo
rosto**, contra um limiar de 0,363. Margem larga.

**A câmera não fica ligada.** Abre quando ele é chamado, fecha em seguida, e a
resposta vale 90 segundos em cache — senão a webcam acenderia a cada frase de
uma conversa. Além do desperdício, um assistente com a câmera acesa o dia
inteiro no seu quarto é outra coisa, não um assistente.

```
ORION_CAMERA_LIGADA=true
ORION_EXIGIR_ROSTO=true    # recusa pedidos quando não te vê
```

Pense antes de ligar o `EXIGIR_ROSTO`: virar de lado ou apagar a luz já basta
para ele deixar de te ver, e aí você fica falando sozinho.

### O que confio e o que não confio

O **rosto** separa muito bem (0,98 contra 0,36). O **reconhecimento de voz é a
peça mais frágil do projeto** e vale dizer por quê: para validá-lo eu só tinha
as 14 vozes sintéticas do Edge, e para um modelo treinado em vozes humanas elas
caem todas numa região parecida — separação de 0,12 onde uma boa seria 0,5.
Isso **não** prova que está ruim com voz humana, mas também não prova que está
bom. O cadastro é que mede, com a sua voz.

Por isso `SO_MINHA_VOZ` vem **desligado**, e o **Ctrl+Alt+J nunca passa pelo
porteiro** — quem está no teclado é você fisicamente, e você nunca fica
trancado fora do próprio assistente.

### Uma correção que só apareceu porque havia teste

O modelo de voz come `fbank` no formato do Kaldi. Reescrevi isso em trinta
linhas de numpy e errei três detalhes seguidos — a janela, a forma dos filtros
mel e o piso do log. **Nenhum deles dá erro:** o programa roda, devolve números,
e a verificação vira moeda. O pior era o piso: usei `FLT_MIN` em vez de
`FLT_EPSILON`, o silêncio virava −87 em vez de −16, e o desvio padrão do fbank
ia de 3 para 24.

Depois troquei minha implementação pela biblioteca de referência
(`kaldi-native-fbank`, 300 KB) e ela devolveu **exatamente os mesmos números** —
o que confirmou a correção e eliminou o risco de eu ter acertado por sorte.

---

## ⚠️ Acesso total à máquina

Está ligado:

```
ORION_CLAUDE_PERMISSAO=bypassPermissions
ORION_CLAUDE_DISCOS=D:\;E:\;C:\Users\SEU_USUARIO
```

Ele lê e escreve nos três discos sem perguntar nada. Verificado: contou as 41
pastas do perfil do Windows, leu a raiz de `B:\`, e **criou um arquivo na área de
trabalho** — escrita real fora do projeto.

O que torna isso diferente de dar acesso total a um terminal: **a entrada é um
microfone**. Neste mesmo log, um ruído qualquer foi transcrito como `'Ameça!'`,
e a caixa de som tocando um vídeo também vira texto. Um comando que ninguém deu
pode chegar ao executor.

Duas defesas, e nenhuma delas reduz o acesso:

**Confirmação falada para o que apaga.** Antes de mandar adiante, o pedido é
lido de volta e ele espera um "sim":

```
você   Taylor, apaga os arquivos temporários
Taylor Isso é para apagar. Entendi: apaga os arquivos temporários. Confirma?
você   (silêncio)
Taylor Ok, não fiz nada.
```

O silêncio conta como **não** — se você não pediu aquilo, o certo é nada
acontecer. Pega `apagar, formatar, desinstalar, mover tudo, renomear tudo,
sobrescrever, git reset/clean/push --force`. Deliberadamente largo: confirmar
uma vez a mais custa três segundos, deixar passar custa arquivos.

Desligue com `ORION_CONFIRMAR_DESTRUTIVO=false` se atrapalhar.

**Lixeira em vez de exclusão.** A instrução do sistema manda mandar tudo para a
Lixeira, e só apagar em definitivo se você disser "apaga de vez". E proíbe tocar
em `C:\Windows`, `Program Files`, pasta de outro usuário e registro do sistema.

Tudo o que ele executa fica em `logs/historico.jsonl`, incluindo os pedidos
recusados na confirmação.

---

## A decisão anterior, para referência

O Orion vem com `ORION_CLAUDE_PERMISSAO=acceptEdits`. Nesse modo o Claude
**edita arquivos, mas trava em qualquer comando de shell** — e, travando, a
tarefa volta como falha. Ou seja: metade dos pedidos interessantes não vai
funcionar até você decidir o contrário.

A alternativa é `bypassPermissions`: ele não pergunta nada. Fica muito mais
útil, e o que segura o risco passa a ser **uma coisa só** — a pasta onde ele
trabalha:

```
ORION_CLAUDE_PERMISSAO=bypassPermissions
ORION_CLAUDE_PASTA=<pasta-do-projeto>\workspace
```

Enquanto `CLAUDE_PASTA` apontar para uma pasta que você não se importa de ver
mexida, um comando mal transcrito estraga no máximo aquela pasta. Se você
apontar para a pasta de projetos inteira, um "apaga os temporários" mal entendido tem
muito mais alcance.

**Recomendação:** ligue o `bypassPermissions`, mas só depois de conferir para
onde `CLAUDE_PASTA` está apontando.

---

## Configuração

Copie `.env.example` para `.env`. Os dois ajustes que quase todo mundo precisa
fazer:

```bat
python -m orion --microfones    REM escolha o microfone
python -m orion --calibrar      REM mede o ruído da sua sala
```

O `--calibrar` importa mais do que parece: se o seu ventilador passa do limiar
de voz, o Orion grava silêncio achando que é fala e o Whisper devolve
bobagem.

### O microfone: não confie no padrão do Windows

```bat
python -m orion --escolher-microfone
```

Abre **todos** os microfones ao mesmo tempo, você fala uma frase, e o que
capturou sua voz mais alta e limpa ganha — gravando a escolha no `.env`. Uma
frase, uma resposta, sem adivinhar por nome.

Listar e escolher pelo nome falha justamente quando mais importa: `Microfone
(High Definition Audio Device)` não diz se é o headset, a entrada da frente ou
uma entrada vazia. E o padrão do Windows costuma estar no lugar errado — nesta
máquina ele estava no **microfone embutido de um controle de videogame**.

A nota é relação sinal/ruído em dB, não volume: um microfone com chiado forte
tem nível alto e presta menos que um mais baixo e limpo. Quem não trouxe voz de
verdade leva uma penalidade de 60 dB e sai da disputa — senão um microfone mudo
venceria, porque sinal quase zero sobre ruído quase zero dá uma razão ótima.

Quando o dispositivo certo existe, não está mudo, e mesmo assim não capta:

```bat
python -m orion --nivel
```

Mostra as barras de todos ao vivo. Fale ou bata no microfone e veja qual mexe —
dá para trocar o plugue de entrada com isso rodando.

---

## Problemas conhecidos

**Janela transparente não funciona.** `ORION_JANELA_TRANSPARENTE=true` existe,
mas o WebView2 do Windows 11 não compõe o alfa direito e a janela inteira vira
um bloco da cor do estado. Testado, não é falta de tentar. Fica no painel
escuro com cantos arredondados, que ficou bom.

**A voz precisa de internet.** O edge-tts usa as vozes neurais da Microsoft.
Sem rede ele cai no SAPI do Windows, que funciona mas é feio. O resto —
wake word e transcrição — é 100% local.

**O wake word "Orion" é caseiro, e isso tem consequência.** Ele foi treinado
com centenas de frases, não com as milhares de horas dos modelos de fábrica.
No conjunto de teste ele acerta 93% e erra 0,86% por janela — número alto no
papel, que só fica utilizável por causa das duas defesas descritas abaixo.
Se no seu ambiente ele incomodar, o [Colab](../treinar_wake/) produz um modelo
mais robusto em uma hora.

**Falso positivo.** Suba `ORION_WAKE_LIMIAR` para 0.95 ou
`ORION_WAKE_SEGUIDOS` para 4. Se não acordar quando você chama, baixe o limiar
para 0.8 ou os quadros para 2.

**GPU AMD não ajuda.** O Whisper roda em CPU (int8). O `faster-whisper` só
acelera em GPU NVIDIA; numa RX 7600 não há o que fazer no Windows.

---

## Dependências

Tudo em `requirements.txt`, dentro do `.venv` local (Python 3.10). As
principais: `openwakeword` + `onnxruntime` (wake word), `faster-whisper`
(transcrição), `edge-tts` (voz), `pywebview` (janela), `sounddevice` (áudio),
`pycaw` (volume), `pynput` (atalho), `pystray` (bandeja).

Os modelos do wake word já foram baixados. Se precisar refazer:

```bat
.venv\Scripts\python.exe -c "import openwakeword.utils as u; u.download_models()"
```
