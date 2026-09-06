"""Uma sessao so, e ela passa a te conhecer.

Havia duas tarefas separadas aqui, e nenhuma das duas era obvia de encontrar:

    treinar_wake/minha_voz.py         para ela ATENDER quando voce chama
    python -m orion --cadastrar-voz   para ela obedecer SO A SUA voz

As duas pedem a mesma coisa -- voce falando ao microfone -- e nenhuma das duas
funciona sozinha. Sem a primeira, ela nao te ouve chamando: o modelo saiu do
forno treinado com quatorze vozes sintetizadas, e nenhuma delas e a sua, nem o
seu microfone, nem a sua sala. Sem a segunda, ela obedece a qualquer um que
fale perto do computador.

Entao aqui e uma sessao so:

    python -m orion --me-conhecer

    [1] mede como ela te ouve HOJE, para haver com o que comparar
    [2] grava voce chamando pelo nome, com variacoes
    [3] grava frases inteiras -- e delas que sai a identidade da sua voz
    [4] retreina o detector do nome
    [5] mede de novo, e escreve os numeros no .env

Uns nove minutos. Depois disso ela atende voce e ignora a TV.
"""
from __future__ import annotations

import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

from . import config

RAIZ = Path(__file__).resolve().parent.parent
TREINO = RAIZ / "treinar_wake"
AMOSTRAS = TREINO / "amostras"

PYTHON = RAIZ / ".venv" / "Scripts" / "python.exe"
if not PYTHON.exists():
    PYTHON = Path(sys.executable)

# Variar as condicoes e o que ensina o detector a nao depender de um jeito
# unico de falar. Sem isso ele reconhece o nome dito exatamente como no treino
# e mais nada -- e voce nunca fala duas vezes igual.
JEITOS = [
    "normal, como voce falaria agora de manha",
    "um pouco mais rapido",
    "mais devagar, separando as silabas",
    "mais baixo, quase sussurrando",
    "mais alto, como se ela estivesse do outro lado da sala",
    "virado de lado, sem olhar para o microfone",
    "com a entonacao de quem esta chamando alguem",
    "meio sem vontade, arrastado",
    "recostado na cadeira, mais longe do microfone",
]

# Frases inteiras, para o perfil de voz. Curtas nao servem: a identidade de
# uma voz so aparece com uns dois segundos de fala. E sao frases que voce
# realmente diria, nao trava-lingua -- o perfil precisa parecer o seu dia.
FRASES = [
    "abre o Discord e entra na call do pessoal",
    "que horas sao agora, e tem alguma coisa marcada pra hoje",
    "me lembra em dez minutos de tirar a roupa da maquina",
    "procura como fazer aquele molho de tomate caseiro",
    "aumenta o volume um pouco que eu nao to escutando",
    "organiza a pasta de downloads separando por tipo de arquivo",
    "hoje o dia rendeu bastante aqui em casa, deu pra fazer tudo",
    "fecha tudo que ta aberto que eu vou desligar o computador",
    "da uma olhada na tela e me fala que erro e esse",
    "coloca aquela playlist que eu ouvi ontem a noite",
]


# --------------------------------------------------------------------- .env
def escrever_env(valores: dict[str, str]) -> Path:
    """Grava as chaves no .env, trocando o que ja existe e somando o resto.

    Isto existe porque a versao anterior IMPRIMIA as linhas e pedia para voce
    copiar. Entre terminar de falar quarenta vezes ao microfone e abrir um
    editor para colar tres linhas, a chance de o passo final nunca acontecer e
    alta demais -- e ai o trabalho todo nao vale nada.
    """
    caminho = RAIZ / ".env"
    linhas = caminho.read_text(encoding="utf-8").splitlines() if caminho.exists() else []
    pendentes = dict(valores)

    for i, linha in enumerate(linhas):
        limpa = linha.strip()
        if not limpa or limpa.startswith("#") or "=" not in limpa:
            continue
        chave = limpa.split("=", 1)[0].strip()
        if chave in pendentes:
            linhas[i] = f"{chave}={pendentes.pop(chave)}"

    if pendentes:
        linhas += ["", "# ---- escrito por --me-conhecer em "
                       + time.strftime("%d/%m/%Y %H:%M") + " ----"]
        linhas += [f"{chave}={valor}" for chave, valor in pendentes.items()]

    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return caminho


# ----------------------------------------------------------------- gravacao
def _salvar_wav(audio: np.ndarray, destino: Path) -> None:
    pcm = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
    with wave.open(str(destino), "wb") as arq:
        arq.setnchannels(1)
        arq.setsampwidth(2)
        arq.setframerate(config.TAXA_AMOSTRAGEM)
        arq.writeframes(pcm.tobytes())


def _medir_wake(quantas: int = 5) -> tuple[float, int]:
    """Quantas vezes de `quantas` ela pega voce dizendo o nome."""
    from .audio.ouvido import Ouvido
    from .audio.wake_proprio import VigiaProprio

    conferir_antes = config.WAKE_CONFERIR
    config.WAKE_CONFERIR = False       # medindo so a etapa do classificador
    try:
        vigia = VigiaProprio()
    except Exception as erro:  # noqa: BLE001
        print(f"        (nao consegui abrir o detector: {erro})")
        config.WAKE_CONFERIR = conferir_antes
        return 0.0, 0

    ouvido = Ouvido()
    ouvido.abrir()
    notas: list[float] = []
    pegou = 0
    try:
        time.sleep(0.8)
        for n in range(1, quantas + 1):
            print(f"        [{n}/{quantas}]  diga o nome dela  ...",
                  end="", flush=True)
            ouvido.limpar()
            vigia.reiniciar()
            vigia._proximo_permitido = 0.0
            melhor, acertou = 0.0, False
            fim = time.time() + 4.0
            for bloco in ouvido.blocos(timeout=0.5):
                if vigia.ouviu(bloco):
                    acertou = True
                melhor = max(melhor, vigia.ultima_nota)
                if time.time() > fim:
                    break
            notas.append(melhor)
            pegou += acertou
            print(f"   nota {melhor:.2f}   {'PEGOU' if acertou else 'nao pegou'}")
            time.sleep(0.4)
    except KeyboardInterrupt:
        print("\n        interrompido.")
    finally:
        ouvido.fechar()
        config.WAKE_CONFERIR = conferir_antes
    return (float(np.mean(notas)) if notas else 0.0), pegou


def _gravar_nome(quantas: int) -> int:
    """Grava voce chamando pelo nome. Devolve quantas foram guardadas.

    Nao usa o gravador normal de proposito. Aqui o alvo e UMA palavra de meio
    segundo, e o que o treino precisa e da sobra de silencio em volta dela --
    cortar rente ensina o modelo a depender de um silencio que ao vivo nunca
    existe.
    """
    import collections

    from .audio.ouvido import Ouvido, rms

    AMOSTRAS.mkdir(parents=True, exist_ok=True)
    ja_tem = len(list(AMOSTRAS.glob("*.wav")))
    taxa = config.TAXA_AMOSTRAGEM
    pre = max(1, int(0.35 * taxa / config.BLOCO_AUDIO))
    limiar = max(config.LIMIAR_VOZ, 0.010)

    ouvido = Ouvido()
    ouvido.abrir()
    salvas = 0
    try:
        time.sleep(0.8)
        for n in range(1, quantas + 1):
            jeito = JEITOS[(n - 1) % len(JEITOS)]
            print(f"        [{n:2d}/{quantas}]  chame ela -- {jeito}")
            ouvido.limpar()
            antes: collections.deque = collections.deque(maxlen=pre)
            comeco = None
            espera = time.time() + 6.0
            for bloco in ouvido.blocos(timeout=0.5):
                if rms(bloco) >= limiar:
                    comeco = bloco
                    break
                antes.append(bloco)
                if time.time() > espera:
                    break
            if comeco is None:
                print("                  (nao ouvi nada, pulando)")
                continue

            pedacos = list(antes) + [comeco]
            calado_desde = None
            duro = time.time() + 2.2
            for bloco in ouvido.blocos(timeout=0.5):
                pedacos.append(bloco)
                agora = time.time()
                if rms(bloco) < limiar:
                    calado_desde = calado_desde or agora
                    if agora - calado_desde >= 0.45:
                        break
                else:
                    calado_desde = None
                if agora > duro:
                    break

            audio = np.concatenate(pedacos)
            duracao = len(audio) / taxa
            if duracao < 0.4:
                print(f"                  (curto demais: {duracao:.2f}s)")
                continue
            nome_arq = f"{config.NOME.lower()}_{ja_tem + salvas + 1:04d}.wav"
            _salvar_wav(audio, AMOSTRAS / nome_arq)
            salvas += 1
            print(f"                  ok, {duracao:.2f}s")
            time.sleep(0.3)
    except KeyboardInterrupt:
        print("\n        interrompido.")
    finally:
        ouvido.fechar()
    return salvas


def _gravar_frases() -> list[np.ndarray]:
    """Grava frases inteiras e devolve as impressoes digitais da sua voz."""
    from .audio.locutor import Locutor
    from .audio.ouvido import Ouvido

    try:
        locutor = Locutor()
    except Exception as erro:  # noqa: BLE001
        print(f"        (o modelo de voz nao abriu: {erro})")
        return []

    ouvido = Ouvido()
    ouvido.abrir()
    vetores: list[np.ndarray] = []
    try:
        time.sleep(0.6)
        for n, frase in enumerate(FRASES, 1):
            print(f"        [{n:2d}/{len(FRASES)}]  leia:  {frase}")
            audio = ouvido.gravar_fala(espera=9.0)
            if audio is None:
                print("                  (nao ouvi nada)")
                continue
            duracao = len(audio) / config.TAXA_AMOSTRAGEM
            if duracao < 1.2:
                print(f"                  (curto demais: {duracao:.1f}s)")
                continue
            vetor = locutor.embutir(audio)
            if vetor is None:
                print("                  (nao consegui medir)")
                continue
            vetores.append(vetor)
            print(f"                  ok, {duracao:.1f}s")
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("\n        interrompido.")
    finally:
        ouvido.fechar()
    return vetores


# ------------------------------------------------------------------- ritual
def principal(nomes: int = 36) -> None:
    linha = "=" * 68
    print(f"\n{linha}\n  QUE A {config.NOME.upper()} TE CONHECA\n{linha}")
    print("\n  Uns nove minutos. No fim ela atende quando VOCE chama, e so")
    print("  obedece a sua voz.\n")
    print("  Fale do lugar onde voce costuma falar com ela, no volume de")
    print("  sempre. Um perfil feito colado no microfone nao serve para o dia")
    print("  a dia, e e o erro mais comum aqui.\n")
    try:
        input("  Enter para comecar (Ctrl+C para sair)...")
    except (EOFError, KeyboardInterrupt):
        return

    # ------------------------------------------------------------ [1] antes
    print("\n  [1/5] Como ela te ouve HOJE.\n")
    antes_nota, antes_pegou = _medir_wake(5)
    print(f"\n        media {antes_nota:.2f}, pegou {antes_pegou} de 5")

    # ------------------------------------------------------------ [2] nome
    print(f"\n  [2/5] Agora voce chamando pelo nome, {nomes} vezes.")
    print("        SIGA a instrucao de cada uma -- e a variacao que ensina,")
    print("        nao a repeticao.\n")
    salvas = _gravar_nome(nomes)
    total = len(list(AMOSTRAS.glob("*.wav")))
    print(f"\n        {salvas} gravadas agora, {total} no total")

    # ------------------------------------------------------------- [3] voz
    print("\n  [3/5] Frases inteiras, para ela saber que a voz e a sua.")
    print("        Leia natural, sem soletrar.\n")
    vetores = _gravar_frases()

    novo_env: dict[str, str] = {}

    if len(vetores) >= 4:
        from .audio.locutor import salvar_perfil

        pilha = np.stack(vetores)
        media = pilha.mean(axis=0)
        media /= np.linalg.norm(media)
        proprias = np.array([float(np.dot(v, media)) for v in vetores])
        salvar_perfil(vetores, config.DONO)

        # O limiar fica ABAIXO da sua pior amostra, com folga. Se ficar acima,
        # voce mesmo e barrado nos dias em que estiver rouco ou com sono -- e
        # descobrir isso as sete da manha falando sozinho e horrivel.
        limiar_voz = max(0.25, round(float(proprias.min()) - 0.12, 2))
        print(f"\n        {len(vetores)} amostras. A sua voz bate consigo mesma")
        print(f"        entre {proprias.min():.2f} e {proprias.max():.2f} "
              f"(media {proprias.mean():.2f}).")
        novo_env["ORION_SO_MINHA_VOZ"] = "true"
        novo_env["ORION_VOZ_LIMIAR"] = str(limiar_voz)
    else:
        print(f"\n        So {len(vetores)} frases boas -- preciso de 4.")
        print("        Vou seguir sem ligar o reconhecimento de voz.")

    # -------------------------------------------------------- [4] retreino
    if salvas >= 15:
        print("\n  [4/5] Retreinando o detector com a sua voz.")
        print("        Uns quatro minutos. Pode deixar rodando.\n")
        # O --nome importa: sem ele o treino salvava 'orion.joblib' enquanto o
        # .env carrega 'taylor.joblib'. A sessao inteira rodava, dizia que deu
        # certo, e o modelo treinado ficava num arquivo que ninguem le.
        subprocess.run([str(PYTHON), str(TREINO / "treinar_local.py"),
                        "--variacoes", "14", "--nome", config.WAKE_MODELO])
    else:
        print(f"\n  [4/5] So {salvas} gravacoes do nome; e pouco para retreinar.")
        print("        Rode isto de novo quando puder falar as trinta e seis.")

    # ---------------------------------------------------------- [5] depois
    print("\n  [5/5] Medindo de novo.\n")
    time.sleep(1.0)
    depois_nota, depois_pegou = _medir_wake(5)

    print(f"\n{linha}")
    print(f"  chamando pelo nome    antes {antes_pegou}/5 (nota {antes_nota:.2f})"
          f"    depois {depois_pegou}/5 (nota {depois_nota:.2f})")
    if novo_env:
        print(f"  so a sua voz          ligado, limiar "
              f"{novo_env['ORION_VOZ_LIMIAR']}")
    print(linha)

    if novo_env:
        caminho = escrever_env(novo_env)
        print(f"\n  Escrevi no {caminho.name}:")
        for chave, valor in novo_env.items():
            print(f"      {chave}={valor}")

    if depois_pegou >= 4:
        print("\n  Bom. Reinicie para ela passar a usar isto:")
        print("      schtasks /end /tn Orion")
        print("      schtasks /run /tn Orion\n")
    else:
        print("\n  Ainda nao esta pegando sempre. O que tentar, nesta ordem:")
        print("      1. ORION_WAKE_LIMIAR=0.35 no .env (mais sensivel; o")
        print("         Whisper confere depois, entao errar para mais e barato)")
        print("      2. ORION_WAKE_SEGUIDOS=1")
        print("      3. rodar isto de novo -- as gravacoes SOMAM, nao substituem")
        print("      4. conferir o microfone:  python -m orion --nivel\n")
        print("  E o atalho Ctrl+Alt+J sempre funciona, sem passar por nada")
        print("  disso -- voce nunca fica trancado do lado de fora.\n")
