# Controlar a tela

Manual de uso do controle remoto da interface. Leia isto quando o pedido
envolver mexer em algum programa, clicar, digitar ou navegar por uma janela.

Todo comando roda pelo Bash, com o interpretador do ambiente virtual:

```
A:\Claude\03-projetos\jarvis\.venv\Scripts\python.exe -m orion.controle <comando>
```

---

## A ordem que evita erro

Existem três jeitos de mexer num programa e **eles não são equivalentes**.
Sempre tente nesta ordem:

### 1. Atalho do próprio programa

```
... -m orion.controle atalho discord mutar
```

Rode `atalho` sem argumentos para ver tudo o que está mapeado. É instantâneo,
não depende de onde os botões estão na tela, e não erra. Se existe atalho para
o que foi pedido, **não há motivo para fazer diferente**.

### 2. Focar a janela e mandar teclas

```
... -m orion.controle janelas
... -m orion.controle focar Discord
... -m orion.controle teclas ctrl+k
... -m orion.controle escrever "geral"
... -m orion.controle teclas enter
```

Confiável, mas rouba o foco do que ele estava fazendo. Use quando não há
atalho pronto para a ação.

**`janelas` primeiro, sempre.** Ele mostra os títulos exatos, e `focar` casa
por pedaço do título. Chutar o nome da janela é o erro mais comum aqui.

### 3. Clicar por coordenada

Último recurso.

```
... -m orion.controle tela          → devolve o caminho da imagem
(leia a imagem com a ferramenta Read)
... -m orion.controle clique 0.42 0.61
```

**Sempre fração de 0 a 1, nunca pixel.** A tela dele tem 3926 por 1080 e a
captura chega até você redimensionada — uma coordenada medida na imagem
reduzida aponta para o lugar errado na tela real.

Para converter: se o botão está a 1300 px numa imagem de 2000 px de largura,
a fração é 1300 dividido por 2000, ou seja 0.65.

---

## Depois de agir, confira

Capture a tela de novo e veja se aconteceu o que você queria. Um clique errado
numa tela de três monitores pode acertar qualquer coisa, e é melhor você
descobrir do que ele.

---

## Receitas que funcionam

**Entrar num canal de voz do Discord**

```
atalho discord buscar        (Ctrl+K abre o pulo rápido)
escrever "nome do canal"
teclas enter
tela                          (confirme que entrou)
```

Não clique na lista de canais: ela rola, muda de posição e tem servidores
diferentes. O pulo rápido acerta pelo nome.

**Abrir um site específico**

Prefira o navegador pela linha de comando a clicar em atalhos:

```
start chrome "https://exemplo.com"
```

**Mudar de janela**

```
janelas                       (veja os títulos reais)
focar <pedaço do título>
```

**Escrever num campo**

Foque a janela, clique no campo (ou use Tab), e só então `escrever`. Digitar
sem foco manda as teclas para o lugar errado — inclusive para o programa que
estava na frente.

---

## Erros comuns, e o que fazer

| Sintoma | Causa provável |
|---|---|
| `focar` diz que não achou | o título é outro; rode `janelas` e copie o trecho certo |
| o atalho não fez nada | o programa não estava em foco; `focar` antes |
| o clique acertou o lugar errado | você usou pixel em vez de fração |
| digitou no programa errado | faltou focar antes de `escrever` |

---

## O que não fazer

Não fique capturando a tela em laço para "acompanhar" — cada captura custa
tempo e ele está esperando uma resposta falada. Capture, decida, aja,
confirme uma vez.

Não clique em coisas que você não identificou na imagem. Se não achou o
elemento, diga que não achou. Chutar coordenada numa máquina com acesso total
é pior do que falhar.
