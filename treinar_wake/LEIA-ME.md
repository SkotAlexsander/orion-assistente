# Ensinar o Orion a atender pelo nome

O openWakeWord vem com modelos prontos para `hey jarvis`, `alexa`, `hey mycroft`
e `hey rhasspy`. Não existe um para **Orion** — nem nos 241 modelos da
[coleção da comunidade](https://github.com/fwartner/home-assistant-wakewords-collection),
que eu conferi. Então a gente treina o nosso.

**E dá para treinar aqui mesmo, sem GPU e sem Colab.** Leva uns 10 minutos.

---

## Por que dá para treinar numa máquina comum

Não estamos treinando uma rede do zero. O openWakeWord já traz dois modelos
ONNX que convertem áudio em *embeddings* — 16 quadros de 96 números para cada
2 segundos. Esses modelos foram treinados pelo Google em muita fala; o que
sobra para nós é um classificador pequeno em cima disso, e isso um notebook
resolve em **3 segundos**.

O caminho oficial (Colab com GPU) existe porque ele também gera as amostras
sintéticas, e o gerador dele fala **inglês**. Para produzir o "o-ri-ÔN"
brasileiro seria preciso escrever a palavra foneticamente — `oh ree own` — e
torcer. Aqui a gente usa outra coisa: as **14 vozes neurais que já falam
português** (as três nativas pt-BR mais as multilíngues da Microsoft). A
pronúncia sai certa de graça.

---

## Os passos

### 1. Gerar as amostras (~4 min, precisa de internet)

```bat
.venv\Scripts\python.exe treinar_wake\gerar_vozes.py
```

Sintetiza "Orion" em 14 vozes × 5 velocidades × 3 tons = **210 positivas**, e
mais de **500 negativas** — o que ele precisa aprender a ignorar.

A lista de negativas é onde mora o trabalho de verdade. Metade dela ataca o
risco específico do português:

| Grupo | Por quê |
|---|---|
| não, então, avião, caminhão, coração… | o final nasal `-ão` é o vizinho sonoro mais perigoso de "Orion", e aparece o tempo todo numa conversa |
| vitória, memória, história, teoria… | carregam o mesmo `-ri-o` do meio do nome |
| senhor, melhor, monitor, valor… | o `-or` do começo |
| oriente, oriundo, o rio, Ariel… | parentes próximos |
| frases inteiras do dia a dia | o grosso de qualquer conversa real |

### 2. Gravar a sua voz (~3 min) — opcional, mas vale muito

```bat
.venv\Scripts\python.exe treinar_wake\1_gravar.py
```

Ele pede "Orion" 60 vezes variando o jeito a cada uma: normal, rápido,
sussurrado, de lado, de longe. **Siga as instruções** — é essa variação que
ensina o modelo a não depender de um único jeito de falar.

O treino sintético gera vozes que não são a sua. Um modelo usado por **uma
pessoa só** fica bem melhor com algumas dezenas de amostras dessa pessoa, no
microfone dela, na sala dela. O treino dá peso 4 a essas gravações.

### 3. Treinar (~3 min)

```bat
.venv\Scripts\python.exe treinar_wake\treinar_local.py
```

O que decide a qualidade aqui não é o classificador, é a **augmentação**. Cada
clipe vira 12 versões com reverberação, ruído de fundo, fala de fundo, ganho
variável e — a mais importante — **deslocamento no tempo**. Sem o
deslocamento, o modelo aprende "a palavra começa no instante zero", e ao vivo,
quando ela chega em qualquer ponto da janela, ele não reconhece nada.

No fim ele imprime uma tabela de limiares e recomenda um. O modelo sai em
`assets/wakewords/orion.joblib`.

### 4. Testar ao vivo (o passo que ninguém pula)

```bat
.venv\Scripts\python.exe treinar_wake\testar.py
```

Mostra a nota em tempo real. Faça as duas medições:

- **Ele te reconhece?** Fale "Orion" umas dez vezes, de perto e de longe.
- **Quantos falsos por minuto?** Deixe rodando com um vídeo tocando e **sem
  chamar**. Esse número é o único que importa, porque é do seu ambiente.

### 5. Ligar

```
ORION_WAKE_MOTOR=proprio
ORION_WAKE_MODELO=orion
ORION_WAKE_LIMIAR=0.9
```

---

## As duas defesas que fazem isso funcionar

Um classificador treinado com centenas de frases não empata com um treinado em
milhares de horas. O nosso erra mais. Duas defesas baratas cobrem a diferença:

**Quadros seguidos** (`ORION_WAKE_SEGUIDOS=3`). A palavra dura uns 0,6 s e
aparece em várias janelas em sequência. Um pico isolado é ruído. Exigir
sequência derruba o falso positivo em quase uma ordem de grandeza e não custa
nada.

**Conferência pelo Whisper** (`ORION_WAKE_CONFERIR=true`). Quando o
classificador aceita, o Whisper `tiny` transcreve os últimos 2 segundos e
confirma que o nome está mesmo lá. Isso **só roda no disparo** — medi antes de
escolher: transcrever continuamente custaria 86% de um núcleo, inviável;
rodando só nos disparos, custa 1,3 s de vez em quando.

É a segunda etapa que permite conviver com um classificador imperfeito.

---

## Ajustando

| Sintoma | O que fazer |
|---|---|
| Acorda sozinho | `ORION_WAKE_LIMIAR=0.95`, ou `ORION_WAKE_SEGUIDOS=4` |
| Não acorda quando chamo | `ORION_WAKE_LIMIAR=0.8`, ou `ORION_WAKE_SEGUIDOS=2` |
| Acorda sempre na mesma palavra | Some ela em `NEGATIVAS` (em `gerar_vozes.py`), gere de novo com `--so-negativas` e treine |
| Continua ruim | Grave suas amostras (passo 2) e treine de novo — com a sua voz dentro, costuma resolver |

Enquanto o modelo não estiver bom, **Ctrl+Alt+J** e o clique na esfera
funcionam normalmente — o Orion é usável sem wake word nenhum.

---

## O caminho do Colab, se você quiser comparar

[`2_treinar_no_colab.ipynb`](2_treinar_no_colab.ipynb) continua aqui. Ele usa o
pipeline oficial: 30 mil amostras sintéticas, impulsos de sala reais medidos
pelo MIT, 2000 horas de áudio negativo do ACAV100M. Com uma T4 grátis leva uma
hora e produz um modelo mais robusto que o local — a diferença está toda no
volume de negativos.

Vale se o modelo local estiver disparando demais no seu ambiente mesmo depois
dos ajustes.
