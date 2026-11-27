# Orion

Assistente pessoal de voz para Windows: uma esfera 3D no canto da tela que escuta quando você chama, faz o pedido na máquina e responde falando. O que não é reflexo local vai para o Claude Code instalado na máquina.

**Estado:** parado (desde set/2026) · última mudança real: 06/09/2026 (`54bff5f`, "Modo so pelo atalho, com o microfone realmente fechado")

## Prints

![O painel, aberto no navegador sem o Python por trás (1440×900)](docs/prints/painel-desktop.webp)

<img src="docs/prints/orbe-janela.webp" width="240" alt="A esfera em repouso">

Tirados em 27/11/2026 abrindo `ui/painel.html` e `ui/orbe.html` num servidor local, **sem o programa rodando**: o painel aparece vazio porque os dados chegam pela ponte do pywebview. A esfera é a de verdade (Three.js), no estado de repouso. O nome no painel é o que estava configurado para ela.

## O que tem pronto

Conferido pelos arquivos em `orion/`:

- Wake word próprio treinado localmente (`audio/wake.py`, `audio/wake_proprio.py`, `treinar_wake/`).
- Detecção de voz e fim de fala (`audio/vad.py`), transcrição local com faster-whisper (`audio/transcricao.py`).
- Voz com edge-tts e SAPI do Windows de reserva (`voz.py`, `audio/locutor.py`).
- Cérebro: processo do Claude Code mantido aberto (`brain/claude.py`) e reflexos locais por regex (`brain/reflexos.py`).
- Biometria de voz e cadastro (`me_conhecer.py`, `cadastro.py`), câmera para presença (`camera.py`, `percepcao.py`).
- Rotinas, lembretes, controle de tela e janelas (`rotinas.py`, `skills/`), memória (`memoria.py`).
- Painel e esfera em HTML (`ui/`), bandeja, atalho Ctrl+Alt+J, modo só pelo atalho com microfone fechado.
- Confirmação falada antes de qualquer pedido que apaga.

## Onde parou e próximo passo

O último commit (06/09/2026) foi o modo "só pelo atalho". Não há arquivo de pendências no repositório.

O plano combinado depois disso (30/10/2026): **voz descontraída e local** primeiro, depois **a casa inteira pelo Home Assistant**. Começar pelo design.

Pontos já conhecidos que pesam nesse plano (do README detalhado):

- A voz ainda depende de internet (edge-tts). Sem rede cai no SAPI, que funciona mas é feio.
- O wake word caseiro acerta 93% no teste; o Colab em `treinar_wake/` gera um mais robusto.
- Janela transparente não funciona no WebView2 do Windows 11.

## Como rodar

Windows, Python 3.10+ e o Claude Code instalado e logado.

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python baixar_modelos.py
copy .env.example .env

Orion.bat
```

Para testar sem microfone: `python -m orion --texto`. Só a esfera: `python teste_orbe.py`. Antes do primeiro uso ainda é preciso treinar o nome dela e a sua voz; os passos estão em [`docs/README-detalhado.md`](docs/README-detalhado.md#instalar).

**Atenção:** com `ORION_CLAUDE_PERMISSAO=bypassPermissions` ele mexe nos discos sem perguntar. Leia a seção "Acesso total à máquina" no README detalhado antes de ligar.

## Stack e pastas

Python 3.10 · openWakeWord + onnxruntime · faster-whisper · edge-tts · pywebview (WebView2) · sounddevice · pynput · pystray · Three.js na esfera.

```text
orion/          o programa: áudio, cérebro, skills, painel, memória
ui/             orbe.html e painel.html (+ three.min.js)
treinar_wake/   gravar, gerar vozes e treinar o detector do nome
assets/         manuais lidos sob demanda (os pessoais ficam fora do git)
teste_*.py      testes de escuta, reflexos, rotinas, diálogo
```

## Mais detalhes

O README completo anterior (fluxo de um pedido, números medidos, rotinas, voz, biometria, problemas conhecidos) está em [`docs/README-detalhado.md`](docs/README-detalhado.md).

## Licença

O repositório não tem arquivo de licença. Os modelos baixados por `baixar_modelos.py` são de terceiros e seguem as licenças deles.
