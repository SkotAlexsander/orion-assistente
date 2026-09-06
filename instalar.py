"""Faz o Orion subir junto com o Windows, e desfaz.

    python instalar.py            liga a inicializacao automatica
    python instalar.py --status   mostra como esta
    python instalar.py --remover  desliga

Usa o Agendador de Tarefas em vez da pasta Inicializar por dois motivos que
importam na pratica:

  1. Da para atrasar o arranque. Subir junto com tudo no logon deixa o Orion
     brigando por CPU e disco justamente quando ele precisa carregar o Whisper.
     Com 40 segundos de atraso ele sobe numa maquina ja calma.

  2. Nao precisa de administrador para uma tarefa de logon do proprio usuario,
     e a tarefa aparece num lugar onde voce consegue ver e desligar depois.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
TAREFA = "Orion"
ATRASO = "PT40S"        # tempo entre o logon e o arranque
RESSURREICAO = "PT15M"  # de quanto em quanto tempo conferir se ele caiu


def _pythonw() -> Path:
    """O python sem console. Com o python.exe normal sobraria uma janela
    preta aberta o dia inteiro."""
    candidato = RAIZ / ".venv" / "Scripts" / "pythonw.exe"
    if candidato.exists():
        return candidato
    return Path(sys.executable).with_name("pythonw.exe")


def _rodar(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def status() -> bool:
    saida = _rodar(["schtasks", "/query", "/tn", TAREFA, "/fo", "list"])
    existe = saida.returncode == 0
    print()
    if existe:
        print(f"  A tarefa '{TAREFA}' esta instalada.")
        for linha in saida.stdout.splitlines():
            if any(c in linha for c in ("Status", "Estado", "Proxima", "Next")):
                print(f"    {linha.strip()}")
    else:
        print(f"  A tarefa '{TAREFA}' nao esta instalada.")
    print()
    return existe


def instalar() -> None:
    pythonw = _pythonw()
    if not pythonw.exists():
        print(f"\n  Nao achei o pythonw em {pythonw}")
        print("  O ambiente virtual foi criado? Veja o README.\n")
        return

    # O XML e o unico jeito de pedir atraso no logon pelo schtasks.
    # Sem <UserId>, o gatilho de logon vale para QUALQUER conta da maquina --
    # e criar isso exige administrador. Amarrando na sua conta, o Windows
    # deixa criar sem elevacao nenhuma.
    usuario = os.environ.get("USERDOMAIN", "") + "\\" + os.environ.get("USERNAME", "")
    usuario = usuario.strip("\\")

    xml = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Orion - assistente pessoal de voz</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <Delay>{ATRASO}</Delay>
      <UserId>{usuario}</UserId>
    </LogonTrigger>
    <!--
      Vigia: a cada {RESSURREICAO} o Agendador tenta subir o Orion de novo.
      Se ele ja estiver de pe, o MultipleInstancesPolicy=IgnoreNew ignora a
      tentativa e nada acontece. Se tiver caido, volta sozinho. E o unico
      jeito de "sempre ligado" sobreviver a um travamento sem eu escrever um
      segundo programa so para vigiar o primeiro.
    -->
    <TimeTrigger>
      <Enabled>true</Enabled>
      <StartBoundary>2026-01-01T00:00:00</StartBoundary>
      <Repetition>
        <Interval>{RESSURREICAO}</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{usuario}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>10</Count>
    </RestartOnFailure>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>"{pythonw}"</Command>
      <Arguments>-m orion --oculto</Arguments>
      <WorkingDirectory>{RAIZ}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""
    caminho_xml = RAIZ / ".cache" / "tarefa_orion.xml"
    caminho_xml.parent.mkdir(parents=True, exist_ok=True)
    # O Agendador exige UTF-16 com BOM; UTF-8 e recusado com erro obscuro.
    caminho_xml.write_text(xml, encoding="utf-16")

    saida = _rodar(["schtasks", "/create", "/tn", TAREFA,
                    "/xml", str(caminho_xml), "/f"])
    if saida.returncode != 0:
        print("\n  Nao consegui criar a tarefa:")
        print("   ", (saida.stderr or saida.stdout).strip()[:300], "\n")
        return

    print(f"\n  Pronto. O Orion vai subir sozinho {ATRASO[2:-1]} segundos depois")
    print("  de voce entrar no Windows, escondido, so com o icone na bandeja.")
    print("\n  Para acordar ele:")
    print("    diga \"Orion\"   ou   Ctrl+Alt+J   ou   clique no icone da bandeja")
    print(f"\n  Se ele cair, volta sozinho em ate {RESSURREICAO[2:-1]} minutos.")
    print("  Por isso o 'Sair' da bandeja e temporario -- para desligar de vez,")
    print("  rode:  python instalar.py --remover")
    print("\n  Comecar agora, sem reiniciar:")
    print(f"    schtasks /run /tn {TAREFA}")
    print("\n  Para desfazer:  python instalar.py --remover\n")


def remover() -> None:
    saida = _rodar(["schtasks", "/delete", "/tn", TAREFA, "/f"])
    if saida.returncode == 0:
        print("\n  Removido. O Orion nao sobe mais sozinho.")
        print("  Ele continua rodando agora; feche pela bandeja se quiser.\n")
    else:
        print("\n  Nao havia nada para remover.\n")


def principal() -> None:
    ap = argparse.ArgumentParser(description="inicializacao automatica do Orion")
    ap.add_argument("--remover", action="store_true")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()

    if args.status:
        status()
    elif args.remover:
        remover()
    else:
        instalar()


if __name__ == "__main__":
    principal()
