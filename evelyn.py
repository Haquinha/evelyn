#!/usr/bin/env python3
"""Evelyn+ : extras por cima do evelyn_termux.py (que NÃO é modificado).

Coloque este arquivo na mesma pasta do evelyn_termux.py e rode:
    python evelyn_plus.py                      igual ao normal
    python evelyn_plus.py --provider gemini    escolhe a IA só nesta sessão
    python evelyn_plus.py --debug              logs coloridos (também em evelyn_debug.log)
    python evelyn_plus.py --voz                lê as respostas em voz alta

Linguagem natural: é só falar normal ("pesquisa o dólar", "cria um script que...", "me avisa com
uma notificação", "lembra que eu gosto de chá"). Os comandos com / continuam valendo.
Comandos novos: /toast  /notificar  /falar  /voz  /pin  /unpin  /debug  /natural
Termux:API: pkg install termux-api  +  app "Termux:API" instalado no celular.
"""
import sys, os, re, time, shutil, argparse, builtins, subprocess, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import evelyn_termux as ev
from pyfiglet import Figlet

print("\033[1;35m")
print(Figlet(font="big").renderText("EVELYN"))
print("\033[90mVersion 1.3\033[0m")
print()

OFF = "\033[0m"
COL = {"info": "\033[36m", "ok": "\033[32m", "warn": "\033[33m", "err": "\033[31m"}
TAG = {"info": "INFO", "ok": " OK ", "warn": "WARN", "err": "ERRO"}
DBG = {"on": False}
VOZ = {"on": False, "proc": None}
LOG_FILE = ev.HERE / "logs" / "evelyn_debug.log"
NEEDS = "  precisa do termux-api: pkg install termux-api  +  app Termux:API instalado"

# ───────────────────────── debug com logs coloridos ─────────────────────────

def short(s, n=90):
    s = str(s).replace("\n", " ⏎ ")
    return s if len(s) <= n else s[:n] + "…"

def log(level, msg):
    if not DBG["on"]:
        return
    print(f"\033[90m  {time.strftime('%H:%M:%S')}{OFF} {COL[level]}{TAG[level]}{OFF} {msg}")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {TAG[level].strip()} {msg}\n")
    except OSError:
        pass

def describe(a):
    t = a.get("action")
    if t == "run":
        return f"run $ {short(a.get('cmd', ''))}"
    if t == "write":
        return f"write {a.get('path')} ({len(str(a.get('content', '')).splitlines())} linhas)"
    if t == "search":
        return f"search {short(a.get('query', ''))}"
    if t == "fetch":
        return f"fetch {short(a.get('url', ''))}"
    return f"{t} {a.get('path', '')}".strip()

def classify(a, res):
    if res.startswith("ERRO"):
        return "err"
    first = res.split("\n", 1)[0]
    if a.get("action") == "run" and first.startswith("(") and not first.startswith("(código 0)"):
        return "warn"
    return "ok"

_ask, _do_action, _web_search, _say = ev.ask, ev.do_action, ev.web_search, ev.say

def ask_logged(messages, json_mode=False, max_tokens=500):
    prov = ev.cfg["provider"]
    model = ev.cfg["gemini_model"] if prov == "gemini" else ev.cfg["groq_model"]

    for attempt in range(3):
        chars = sum(len(m["content"]) for m in messages)
        t0, i0, o0 = time.time(), ev.USE["in"], ev.USE["out"]

        try:
            out = _ask(messages, json_mode, max_tokens)
            if DBG["on"]:
                log("ok", f"ask {prov}/{model} · {len(messages)} msgs · {chars} chars · {time.time() - t0:.1f}s"
                          f" · tokens in {ev.USE['in'] - i0} out {ev.USE['out'] - o0}")
            return out

        except Exception as e:
            err = str(e).lower()
            limited = any(x in err for x in (
                "rate limit", "429", "tokens per minute", "tpm",
                "resource_exhausted"
            ))

            if limited and attempt < 2:
                wait = 7 * (attempt + 1)
                print(f"  Limite da API. Nova tentativa em {wait}s...")
                log("warn", f"rate limit · tentativa {attempt + 1}/3")
                time.sleep(wait)
                continue

            log("err", f"ask {prov}/{model} falhou: {short(e, 150)}")
            raise

    raise RuntimeError("Falha nas tentativas da API.")

CTX = {"u": "", "a": "", "internal": False}   # última troca de conversa (contexto do roteador)

def ask(messages, json_mode=False, max_tokens=500):
    out = ask_logged(messages, json_mode, max_tokens)
    if not json_mode and not CTX["internal"] and messages and messages[0]["role"] == "system":
        CTX["u"] = messages[-1]["content"].split("\n\n[PESQUISA")[0][:300]
        CTX["a"] = re.sub(r"^\s*\[[^\]]+\]\s*", "", out)[:400]
    return out

def do_action(a):
    if not DBG["on"]:
        return _do_action(a)
    log("info", describe(a))
    t0 = time.time()
    res = _do_action(a)
    log(classify(a, res), f"{a.get('action')} terminou em {time.time() - t0:.1f}s · {short(res.split(chr(10), 1)[0], 80)}")
    return res

def web_search(q, n=3):
    if not DBG["on"]:
        return _web_search(q, n)
    engine = "tavily" if ev.cfg.get("tavily_key") else "duckduckgo"
    t0 = time.time()
    try:
        ans, res = _web_search(q, n)
    except Exception as e:
        log("err", f"busca '{short(q, 50)}' ({engine}) falhou: {short(e, 150)}")
        raise
    log("ok", f"busca '{short(q, 50)}' · {engine} · {len(res)} resultados · {time.time() - t0:.1f}s")
    return ans, res

# ───────────────────────── termux-api ─────────────────────────

def tapi(cmd, args=(), text=None):
    exe = shutil.which(cmd)
    if not exe:
        print(NEEDS)
        return False
    try:
        p = subprocess.run([exe, *args], input=text, text=True, capture_output=True, timeout=10)
    except subprocess.TimeoutExpired:
        print("  o app Termux:API não respondeu (ele está instalado e aberto uma vez?)")
        return False
    log("ok" if p.returncode == 0 else "err", f"{cmd} → código {p.returncode}")
    return p.returncode == 0

def speak(text):
    exe = shutil.which("termux-tts-speak")
    if not exe:
        print(NEEDS)
        VOZ["on"] = False
        return
    text = re.sub(r"^\s*\[[^\]]+\]\s*", "", text).strip()[:600]
    if not text:
        return
    old = VOZ["proc"]
    if old and old.poll() is None:
        old.terminate()
    p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, text=True)
    try:
        p.stdin.write(text)
        p.stdin.close()
    except OSError:
        pass
    VOZ["proc"] = p
    log("info", f"falando {len(text)} caracteres")

def say(text):
    _say(text)
    if VOZ["on"]:
        speak(text)

# ───────────────────────── memória: /pin e /unpin ─────────────────────────

def pin(arg, add):
    mems, pins = ev.mem["mems"], ev.mem["pins"]
    nums = [int(x) for x in arg.split() if x.isdigit() and 1 <= int(x) <= len(mems)]
    if not nums:
        print(f"  use /{'pin' if add else 'unpin'} <números da lista do /mem>")
        return
    for n in nums:
        m = mems[n - 1]
        if add and m not in pins:
            pins.append(m)
        elif not add and m in pins:
            pins.remove(m)
    ev.save_mem()   # grava em evelyn_memoria.json
    print(f"  {sum(1 for p in pins if p in mems)} lembrança(s) enviada(s) à Evelyn.")

# ───────────────────────── linguagem natural ─────────────────────────

ROUTE = {"on": True}
# filtro barato: só chama a IA para classificar quando a frase parece um pedido de ação
TRIGGER = re.compile(
    r"pesquis|procur[ae]|busc[ae]|google|internet|not[ií]cia|cota[cç][aã]o|previs[aã]o|clima|"
    r"cri[ae]r?\b|crie|fa[zç]a?\b|fazer|escrev|c[oó]digo|script|programa|\bbot\b|\bsite\b|"
    r"roda\b|rode|execut|instal|arquivo|pasta|diret[oó]rio|termux|notifica|avis[ae]|"
    r"lembr[ae]|guarda|anota|fal[ae]\b|\bvoz\b|toast|\bl[eê]\b|abr[ae]\b|lista\b|"
    r"apag[ae]|edit[ae]|corrig|conserta|troca|muda|usa o|use o|"
    r"organiz[ae]|organizar|verific[ae]|confere|checa|inspecion[ae]|"
    r"analisa|analisar|diagnostica|diagnosticar|descobre|descobrir|"
    r"resolve|resolver|repara|reparar|otimiza|otimizar|"
    r"monitora|monitorar|limpa|limpar|libera|liberar|"
    r"espa[cç]o|armazenamento|downloads|download|"
    r"funcionando|funciona|processos|bateria|mem[oó]ria|"
    r"quanto tenho|quanto resta|o que tem em|o que est[aá] ocupando", re.I)

ROUTER_SYS = """Classifique a mensagem do Luigi em UMA linha, sem explicação:
CHAT (conversa, opinião, pergunta, dúvida de "como fazer")
WEB: <busca> (informação atual da internet)
TERMUX: <tarefa> (pedido de AÇÃO com arquivos, sistema, scripts ou celular, mesmo sem citar Termux)
TOAST: <texto>
NOTIFICAR: <título> | <texto>
FALAR: <texto>
VOZ: on ou off
LEMBRAR: <fato curto>
TROCAR: groq ou gemini
PASTA: <caminho>
Só escolha TERMUX se houver pedido de ação ("organiza meus downloads", "vê meu espaço", "descobre por que o script falha"). "Como organizo...?" é CHAT. Na dúvida, CHAT."""

ROUTE_RE = re.compile(r"\s*[`*]*\s*(CHAT|WEB|TERMUX|TOAST|NOTIFICAR|FALAR|VOZ|LEMBRAR|TROCAR|PASTA)\b[`*]*\s*:?\s*(.*)",
                      re.I | re.S)
ROUTE_CMD = {"WEB": "/web", "TERMUX": "/termux", "TOAST": "/toast", "NOTIFICAR": "/notificar",
             "FALAR": "/falar", "VOZ": "/voz", "LEMBRAR": "/lembrar", "PASTA": "/pasta"}

def parse_route(out):
    """Resposta do classificador -> linha de comando equivalente, ou None (= conversa normal)."""
    m = ROUTE_RE.match((out or "").strip())
    if not m:
        return None
    kind = m.group(1).upper()
    arg = " ".join(m.group(2).split()).strip("`* ")
    if kind == "CHAT" or not arg:
        return None
    if kind == "TROCAR":
        return "/" + arg.lower() if arg.lower() in ("groq", "gemini") else None
    if kind == "VOZ":
        return "/voz " + arg.lower() if arg.lower() in ("on", "off") else None
    return f"{ROUTE_CMD[kind]} {arg}"

def route(line):
    """Frase em português -> comando. Se for só conversa, devolve a frase como veio."""
    if not TRIGGER.search(line):
        return line
    ctx = f"Conversa anterior:\nLuigi: {CTX['u']}\nEvelyn: {CTX['a']}\n\n" if CTX["u"] else ""
    CTX["internal"] = True
    try:
        out = ask([{"role": "system", "content": ROUTER_SYS},
                   {"role": "user", "content": ctx + "Mensagem do Luigi: " + line}], False, 60)
    except Exception as e:
        log("warn", f"roteador falhou, tratando como conversa: {short(e, 120)}")
        return line
    finally:
        CTX["internal"] = False
    cmd = parse_route(out)
    log("info", f"roteador: {short(out, 100)}")
    if not cmd:
        return line
    print(f"\033[90m  ↳ {short(cmd, 100)}{OFF}")
    return cmd

# ───────────────────────── comandos novos ─────────────────────────


def planejar(tarefa):
    """Elabora um plano estratégico sem executar ações."""
    if not tarefa:
        print("  use /planejar <objetivo>")
        return

    system = """Você é Evelyn. Está no modo de planejamento estratégico.

Sua tarefa é pensar em como alcançar o objetivo apresentado pelo usuário.
Não execute nada. Não consulte ferramentas. Não invente diagnósticos.

Responda exclusivamente com JSON válido neste formato:
{
  "objetivo": "resultado que pretende alcançar",
  "diagnostico": "o que precisa ser investigado ou considerado",
  "etapas": [
    {
      "nome": "nome da etapa",
      "descricao": "o que será feito concretamente",
      "motivo": "por que esta etapa é necessária",
      "resultado": "o que se espera obter"
    }
  ],
  "resultado_final": "o que deverá existir ao final do projeto"
}

REGRAS:
- Crie entre 3 e 8 etapas concretas e ordenadas.
- Pense no objetivo inteiro, não apenas na primeira ação.
- Considere dependências entre etapas.
- Prefira melhorias graduais, verificáveis e realistas.
- Diferencie capacidades que já existem de capacidades que ainda precisam ser desenvolvidas.
- Quando o objetivo envolver sua própria autonomia, considere iniciativa, memória, planejamento, avaliação e execução segura.
- Não presuma que possui capacidades ou permissões que não foram demonstradas.
- Não diga que investigou algo que ainda não investigou.
- Não inclua comandos para executar agora.
- Não altere arquivos, objetivos ou configurações.
- Seja criativa, independente e tenha opiniões próprias.
"""

    print("  Evelyn está pensando no projeto...")
    try:
        raw = ask([
            {"role": "system", "content": system},
            {"role": "user", "content": "Elabore um plano para: " + tarefa}
        ], True, 1800)

        raw = raw.strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)

        data = json.loads(raw)
        etapas = data.get("etapas", [])

        if not isinstance(etapas, list) or not 3 <= len(etapas) <= 8:
            raise ValueError("O plano precisa ter entre 3 e 8 etapas.")

        print("\n  ═════ PLANO DA EVELYN ═════")
        print("\n  OBJETIVO")
        print("  " + str(data.get("objetivo", "Não definido.")))

        print("\n  DIAGNÓSTICO")
        print("  " + str(data.get("diagnostico", "Não informado.")))

        print("\n  ETAPAS")
        for i, etapa in enumerate(etapas, 1):
            print(f"\n  {i}. {etapa.get('nome', 'Etapa sem nome')}")
            print("     " + str(etapa.get("descricao", "")))
            print("     Motivo: " + str(etapa.get("motivo", "")))
            print("     Resultado: " + str(etapa.get("resultado", "")))

        print("\n  RESULTADO FINAL")
        print("  " + str(data.get("resultado_final", "Não definido.")))
        print("\n  ═══════════════════════════")
        print("  Plano apresentado. Nenhuma ação foi executada ou arquivo alterado.")

    except Exception as e:
        print(f"  Não consegui elaborar o plano: {type(e).__name__}: {e}")


EXTRA_HELP = ("/planejar <objetivo>  (plano estratégico sem execução)\n"
              "/toast <texto>  /notificar <título> | <texto>  /falar <texto>  /voz\n"
              "/pin <n>  /unpin <n>  /debug  /natural (liga/desliga entender frases normais)")

def handle(line):
    """Trata os comandos novos. Devolve True se a linha foi tratada aqui."""
    cmd, _, arg = line.partition(" ")
    arg = arg.strip()
    if cmd == "/planejar":
        planejar(arg)
    elif cmd == "/toast":
        tapi("termux-toast", text=arg) if arg else print("  use /toast <texto>")
    elif cmd == "/notificar":
        if not arg:
            print("  use /notificar <título> | <texto>")
        else:
            title, sep, body = arg.partition("|")
            if not sep:
                title, body = "Evelyn", arg
            tapi("termux-notification", [f"--title={title.strip()}", f"--content={body.strip()}"])
    elif cmd == "/falar":
        speak(arg) if arg else print("  use /falar <texto>")
    elif cmd == "/voz":
        VOZ["on"] = (arg.lower() == "on") if arg.lower() in ("on", "off") else not VOZ["on"]
        print("  voz", "ligada" if VOZ["on"] else "desligada")
        if VOZ["on"] and not shutil.which("termux-tts-speak"):
            print(NEEDS)
            VOZ["on"] = False
    elif cmd == "/pin":
        pin(arg, True)
    elif cmd == "/unpin":
        pin(arg, False)
    elif cmd == "/natural":
        ROUTE["on"] = (arg.lower() == "on") if arg.lower() in ("on", "off") else not ROUTE["on"]
        print("  linguagem natural", "ligada" if ROUTE["on"] else "desligada (só comandos com /)")
    elif cmd == "/debug":
        DBG["on"] = not DBG["on"]
        print("  debug", f"ligado · log em {LOG_FILE.name}" if DBG["on"] else "desligado")
    elif cmd in ("/ajuda", "/help"):
        print(getattr(ev, "HELP", ""))
        print(EXTRA_HELP)
    else:
        return False
    return True

# ───────────────────────── liga tudo ─────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Evelyn+ (Termux): extras por cima do evelyn_termux.py")
    ap.add_argument("--provider", choices=["groq", "gemini"], help="IA desta sessão")
    ap.add_argument("--debug", action="store_true", help="logs coloridos de IA, ações e buscas")
    ap.add_argument("--voz", action="store_true", help="lê as respostas em voz alta")
    ap.add_argument("--manual", action="store_true", help="só comandos com / (não entende frases normais)")
    args = ap.parse_args()

    if args.provider:
        ev.cfg["provider"] = args.provider
    DBG["on"] = args.debug
    VOZ["on"] = args.voz
    ROUTE["on"] = not args.manual
    if args.voz and not shutil.which("termux-tts-speak"):
        print(NEEDS)
        VOZ["on"] = False

    ev.ask, ev.do_action, ev.web_search, ev.say = ask, do_action, web_search, say

    real_input = builtins.input
    def my_input(prompt=""):
        while True:
            line = real_input(prompt)
            if ROUTE["on"] and "Você:" in prompt and line.strip() and not line.strip().startswith("/"):
                line = route(line.strip())      # só no prompt principal, nunca nas confirmações
            if not handle(line.strip()):
                return line
    builtins.input = my_input

    if DBG["on"]:
        log("info", f"debug ligado · provider {ev.cfg['provider']} · log em {LOG_FILE.name}")
    ev.main()

if __name__ == "__main__":
    main()
