# A minha máquina

> **Este é um modelo.** Copie para `a-minha-maquina.md` e escreva a sua
> realidade. O arquivo de verdade fica fora do git — ele descreve os seus
> discos, as suas pastas e o seu usuário, e nada disso deveria virar público.
>
> ```bat
> copy assets\manuais\a-minha-maquina.exemplo.md assets\manuais\a-minha-maquina.md
> ```
>
> Ela lê isto **sob demanda**, com a ferramenta Read, só quando o pedido
> envolve arquivos ou pastas. Por isso pode ser longo: não custa nada nas
> perguntas que não precisam dele.

---

## Os discos

| Onde | O que tem |
|---|---|
| `C:\Users\SEU_USUARIO\` | perfil do Windows, Desktop, Downloads |
| `D:\Projetos\` | *(exemplo)* onde ficam os seus projetos |

**Cuidado com a área de trabalho.** Se você usa OneDrive, a área de trabalho
real costuma ser `C:\Users\SEU_USUARIO\OneDrive\Desktop`, e um arquivo criado
em `C:\Users\SEU_USUARIO\Desktop` pode simplesmente não aparecer para você.
Confira qual é a sua e escreva aqui — é o erro que mais gera "ela disse que
salvou e não salvou".

---

## Antes de apagar qualquer coisa

**Mande para a Lixeira, não apague.** O pedido chegou por voz, transcrito por
um modelo que erra — e uma exclusão definitiva por causa de uma palavra mal
entendida não tem volta.

```powershell
$shell = New-Object -ComObject Shell.Application
$item = $shell.Namespace(0).ParseName("C:\caminho\do\arquivo.txt")
$item.InvokeVerb("delete")
```

Só apague de vez se ele disser, com estas palavras, "apaga de vez" ou
"sem lixeira".

---

## O que nunca tocar

- `C:\Windows`, `C:\Program Files`, o registro do sistema
- a pasta de outro usuário
- a `.venv` do próprio projeto — é o que faz ela funcionar; apagar é
  desligá-la na hora
- *(acrescente o que for seu: pastas de trabalho, backups, projetos ativos)*

---

## Como ele chama as coisas

Anote aqui os apelidos que você usa de verdade, porque eles não são óbvios:

| Ele diz | Quer dizer |
|---|---|
| *"o projeto"* | *(o que você está tocando agora)* |
| *"os vídeos"* | *(a pasta de vídeo bruto, por exemplo)* |

Quanto mais desta tabela existir, menos ela pergunta e mais acerta de primeira.
