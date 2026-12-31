#!/usr/bin/env python3
"""Chat e comandos do painel da Evelyn (etapa 9b). Só age quando você manda."""
import os, re, json, time, shlex, signal, pathlib, threading, subprocess, html, collections, secrets, urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
LOGDIR = HERE / "logs"
LOGDIR.mkdir(exist_ok=True)
LOG = LOGDIR / "painel_acoes.log"
LIM_ARQ = HERE / "painel_limites.json"
PADRAO = {"chamadas_hora": 20, "timeout_comando": 120}
WORK = HERE.parent / "evelyn_workspace"
esc = html.escape
q = urllib.parse.quote

HIST, CHAMADAS, JOBS, PENDENTES = [], collections.deque(), {}, {}
TOK = {"entrada": 0, "saida": 0}
_ev = None

BLOQUEADO = [
    r"\bmkfs", r"\bdd\b.*of=/dev", r":\(\)\s*\{", r"\b(shutdown|reboot|poweroff|halt)\b",
    r"\bchmod\s+-R\s+\d+\s+/(\s|$)",
    r"\brm\b.*(\s/(\s|\*|$)|\s~/?(\s|$)|\$HOME|com\.termux/files/(home|usr)/?(\s|$)|\s\*(\s|$))",
    r"(evelyn_config|_token|painel_senha|\.ssh|id_rsa|\.env)", r"\bprintenv\b",
]
CONFIRMAR = [
    r"\b(rm|rmdir|mv|dd|chmod|chown|kill|pkill|killall|truncate|shred)\b",
    r"(?<![0-9&])>(?!&)", r"\bapt(-get)?\s+(remove|purge|autoremove)", r"\bpip3?\s+uninstall",
    r"\|\s*(ba)?sh\b", r"\bgit\s+(reset|clean|push)",
]

def limites():
    d = dict(PADRAO)
    try:
        d.update(json.loads(LIM_ARQ.read_text()))
    except Exception:
        pass
    return d

def log(tipo, txt):
    fd = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S") + f" [{tipo}] " + txt.replace("\n", " ") [:500] + "\n")

def ev():
    global _ev
    if _ev is None:
        import evelyn_termux as m
        orig = m.note_usage
        def nota(i, o, cached=0):
            TOK["entrada"] += i
            TOK["saida"] += o
            return orig(i, o, cached)
        m.note_usage = nota
        _ev = m
    return _ev

def chat(texto):
    agora = time.time()
    while CHAMADAS and agora - CHAMADAS[0] > 3600:
        CHAMADAS.popleft()
    lim = limites()["chamadas_hora"]
    if len(CHAMADAS) >= lim:
        HIST.append({"role": "assistant", "erro": True, "content": f"⚠ Limite de {lim} chamadas por hora atingido."})
        return
    HIST.append({"role": "user", "content": texto})
    try:
        m = ev()
        persona = (HERE / "evelyn_persona.txt").read_text(encoding="utf-8")
        try:
            bloco = m.memory_block()
        except Exception:
            bloco = ""
        ok = [{"role": x["role"], "content": x["content"]} for x in HIST if not x.get("erro")][-9:]
        CHAMADAS.append(agora)
        log("chat", f"{len(texto)} caracteres")
        r = m.ask([{"role": "system", "content": persona + bloco}] + ok, max_tokens=500)
        HIST.append({"role": "assistant", "content": r})
    except Exception as e:
        HIST.append({"role": "assistant", "erro": True, "content": "⚠ Erro: " + str(e)[:300]})

def pagina_chat():
    lim = limites()["chamadas_hora"]
    agora = time.time()
    n = sum(1 for t in CHAMADAS if agora - t < 3600)
    cards = "".join(f'<div class="card"><b>{"Você" if m["role"] == "user" else "Evelyn"}:</b> {esc(m["content"])}</div>'
                    for m in HIST[-20:]) or '<div class="card">Sem mensagens.</div>'
    return (f'<div class="card">Chamadas na última hora: {n}/{lim} · tokens nesta sessão: {TOK["entrada"]} entrada, {TOK["saida"]} saída</div>'
            + cards +
            '<form class="card" method="post" action="/chat/enviar"><textarea name="t" rows="3" style="width:100%" '
            'placeholder="Só chama a IA quando você enviar"></textarea><br><button>Enviar</button></form>'
            '<form method="post" action="/chat/limpar"><button>Limpar conversa</button></form>')

def classificar(cmd):
    if any(re.search(p, cmd) for p in BLOQUEADO):
        return "bloqueado"
    if any(re.search(p, cmd) for p in CONFIRMAR):
        return "confirmar"
    return "ok"

def matar(p):
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except Exception:
        return
    def forca():
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except Exception:
            pass
    threading.Timer(3, forca).start()

def iniciar(cmd):
    if sum(1 for j in JOBS.values() if j["estado"] == "rodando") >= 2:
        return None
    for k in list(JOBS)[:-10]:
        if JOBS[k]["estado"] != "rodando":
            JOBS.pop(k)
    jid = secrets.token_hex(3)
    j = {"id": jid, "cmd": cmd, "saida": "", "estado": "rodando"}
    JOBS[jid] = j
    full = f"cd {shlex.quote(str(WORK))} 2>/dev/null; {cmd}"
    try:
        p = subprocess.Popen(["proot-distro", "login", "debian", "--", "bash", "-c", full],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             start_new_session=True, text=True, errors="replace")
    except Exception as e:
        j["estado"] = "erro: " + str(e)[:100]
        return jid
    j["proc"] = p
    def ler():
        for linha in p.stdout:
            if len(j["saida"]) < 20000:
                j["saida"] += linha
        p.wait()
        if j["estado"] == "rodando":
            j["estado"] = f"terminou (código {p.returncode})"
    def vigia():
        for _ in range(int(limites()["timeout_comando"])):
            if p.poll() is not None:
                return
            time.sleep(1)
        if j["estado"] == "rodando":
            j["estado"] = "tempo esgotado"
            matar(p)
    threading.Thread(target=ler, daemon=True).start()
    threading.Thread(target=vigia, daemon=True).start()
    log("comando", cmd)
    return jid

def pagina_comando(msg="", tok=""):
    out = []
    if msg:
        out.append(f'<div class="card">{esc(msg)}</div>')
    pend = PENDENTES.get(tok)
    if pend:
        out.append(f'<div class="card"><b>Este comando pode ser irreversível. Confirmar?</b><pre>{esc(pend)}</pre>'
                   f'<form method="post" action="/comando/confirmar"><input type="hidden" name="t" value="{esc(tok)}">'
                   '<button>Confirmar e rodar</button></form>'
                   '<form method="post" action="/comando/cancelar"><button>Cancelar</button></form></div>')
    out.append('<form class="card" method="post" action="/comando/rodar">'
               '<input name="cmd" style="width:100%" placeholder="Comando para rodar no Debian da Evelyn" autocomplete="off">'
               '<br><button>Rodar</button></form>')
    rodando = False
    for j in reversed(list(JOBS.values())):
        rodando = rodando or j["estado"] == "rodando"
        parar = (f'<form method="post" action="/comando/parar"><input type="hidden" name="id" value="{j["id"]}">'
                 '<button>Parar</button></form>') if j["estado"] == "rodando" else ""
        out.append(f'<div class="card"><b>{esc(j["cmd"])}</b><br><small>{esc(j["estado"])}</small>'
                   f'<pre>{esc(j["saida"][-3000:])}</pre>{parar}</div>')
    if rodando:
        out.insert(0, '<meta http-equiv="refresh" content="3">')
    return "".join(out)

def post(path, d):
    if path == "/chat/enviar" and d.get("t", "").strip():
        chat(d["t"].strip())
        return "/chat"
    if path == "/chat/limpar":
        HIST.clear()
        return "/chat"
    if path == "/comando/rodar" and d.get("cmd", "").strip():
        cmd = d["cmd"].strip()
        c = classificar(cmd)
        if c == "bloqueado":
            log("bloqueado", cmd)
            return "/comando?msg=" + q("Comando bloqueado por segurança.")
        if c == "confirmar":
            if len(PENDENTES) > 20:
                PENDENTES.clear()
            t = secrets.token_urlsafe(8)
            PENDENTES[t] = cmd
            return "/comando?c=" + t
        if iniciar(cmd) is None:
            return "/comando?msg=" + q("Já há 2 comandos rodando. Pare um antes.")
        return "/comando"
    if path == "/comando/confirmar":
        cmd = PENDENTES.pop(d.get("t", ""), None)
        if cmd and iniciar(cmd) is None:
            return "/comando?msg=" + q("Já há 2 comandos rodando. Pare um antes.")
        return "/comando"
    if path == "/comando/parar":
        j = JOBS.get(d.get("id", ""))
        if j and j["estado"] == "rodando" and j.get("proc"):
            j["estado"] = "parado"
            log("parar", j["cmd"])
            matar(j["proc"])
        return "/comando"
    return "/comando" if path.startswith("/comando") else "/chat"


# ───────────────── 9c: tarefas (agente da Evelyn) ─────────────────
import shutil

class Parar(BaseException):
    pass

LOCAL = threading.local()
TAREFA = {"job": None}
ANSI = re.compile(r"\x1b\[[0-9;]*m")
_patched = False

def _job():
    return getattr(LOCAL, "job", None)

def _checa(j):
    if j["parar"]:
        raise Parar()

def _patch(m):
    global _patched
    if _patched:
        return
    _patched = True
    import builtins
    o_ask, o_sh = m.ask, m.sh_run

    def meu_print(*a, **k):
        j = _job()
        if not j:
            return builtins.print(*a, **k)
        _checa(j)
        if len(j["saida"]) < 30000:
            j["saida"] += ANSI.sub("", " ".join(str(x) for x in a)) + "\n"

    def meu_input(prompt=""):
        j = _job()
        if not j:
            return builtins.input(prompt)
        j["pergunta"] = ANSI.sub("", str(prompt)).strip() or "Confirmar?"
        j["resposta"] = None
        j["estado"] = "aguardando"
        for _ in range(600):
            _checa(j)
            if j["resposta"] is not None:
                break
            time.sleep(1)
        r = j["resposta"] or "n"
        j["pergunta"] = ""
        j["estado"] = "rodando"
        _checa(j)
        return r

    def meu_ask(*a, **k):
        j = _job()
        if not j:
            return o_ask(*a, **k)
        _checa(j)
        agora = time.time()
        while CHAMADAS and agora - CHAMADAS[0] > 3600:
            CHAMADAS.popleft()
        if len(CHAMADAS) >= limites()["chamadas_hora"]:
            j["motivo"] = "limite de chamadas por hora"
            raise Parar()
        CHAMADAS.append(agora)
        return o_ask(*a, **k)

    def meu_sh_run(cmd, timeout=60, cwd=None):
        j = _job()
        if not j:
            return o_sh(cmd, timeout, cwd)
        if classificar(cmd) == "bloqueado":
            log("bloqueado", "tarefa: " + cmd)
            return "COMANDO BLOQUEADO pelo painel por segurança."
        _checa(j)
        timeout = max(1, min(int(timeout or 60), 300))
        workdir = m.safe_path(cwd) if cwd else m.ST["work"]
        if not os.path.isdir(workdir):
            raise NotADirectoryError(f"pasta não encontrada: {workdir}")
        shell = shutil.which("bash") or shutil.which("sh") or "/bin/sh"
        p = subprocess.Popen([shell, "-c", cmd], cwd=workdir, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             errors="replace", start_new_session=True)
        j["proc"] = p
        try:
            out, _ = p.communicate(timeout=timeout)
            code = f"código {p.returncode}"
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            out, _ = p.communicate()
            code = f"TEMPO ESGOTADO após {timeout}s e o processo foi encerrado"
        finally:
            j["proc"] = None
        _checa(j)
        log("tarefa-cmd", cmd)
        return f"({code})\n{m.clip(out or '')}".rstrip()

    m.print, m.input, m.ask, m.sh_run = meu_print, meu_input, meu_ask, meu_sh_run

def iniciar_tarefa(texto):
    atual = TAREFA["job"]
    if atual and atual["estado"] in ("rodando", "aguardando"):
        return False
    m = ev()
    _patch(m)
    persona = (HERE / "evelyn_persona.txt").read_text(encoding="utf-8")
    j = {"tarefa": texto, "saida": "", "estado": "rodando", "pergunta": "", "resposta": None,
         "parar": False, "proc": None, "motivo": ""}
    TAREFA["job"] = j
    def corre():
        LOCAL.job = j
        try:
            m.run_agent(texto, persona)
            j["estado"] = "concluída"
        except Parar:
            j["estado"] = "parada" + (f" ({j['motivo']})" if j["motivo"] else "")
        except Exception as e:
            j["estado"] = "erro: " + str(e)[:150]
    threading.Thread(target=corre, daemon=True).start()
    log("tarefa", texto)
    return True

def pagina_tarefa(msg=""):
    j = TAREFA["job"]
    agora = time.time()
    n = sum(1 for t in CHAMADAS if agora - t < 3600)
    out = [f'<div class="card">Chamadas na última hora: {n}/{limites()["chamadas_hora"]} · '
           'cada rodada de raciocínio conta como uma chamada (até 8 por tarefa)</div>']
    if msg:
        out.append(f'<div class="card">{esc(msg)}</div>')
    ativo = bool(j and j["estado"] in ("rodando", "aguardando"))
    if ativo:
        out.insert(0, '<meta http-equiv="refresh" content="3">')
    if j:
        estado = j["estado"] + (" · parando…" if j["parar"] and ativo else "")
        b = (f'<div class="card"><b>{esc(j["tarefa"])}</b><br><small>{esc(estado)}</small>'
             f'<pre>{esc(j["saida"][-4000:])}</pre>')
        if j["estado"] == "aguardando":
            b += (f'<p><b>{esc(j["pergunta"])}</b></p>'
                  '<form method="post" action="/tarefa/responder" style="display:inline">'
                  '<input type="hidden" name="r" value="s"><button>Sim</button></form> '
                  '<form method="post" action="/tarefa/responder" style="display:inline">'
                  '<input type="hidden" name="r" value="n"><button>Não</button></form>')
        if ativo:
            b += '<form method="post" action="/tarefa/parar"><button>Parar</button></form>'
        out.append(b + "</div>")
    out.append('<form class="card" method="post" action="/tarefa/iniciar">'
               '<textarea name="t" rows="3" style="width:100%" placeholder="Descreva a tarefa para a Evelyn"></textarea>'
               '<br><button>Começar tarefa</button></form>')
    return "".join(out)

def post_tarefa(path, d):
    j = TAREFA["job"]
    if path == "/tarefa/iniciar" and d.get("t", "").strip():
        try:
            ok = iniciar_tarefa(d["t"].strip())
        except Exception as e:
            return "/tarefa?msg=" + q("Erro: " + str(e)[:200])
        return "/tarefa" if ok else "/tarefa?msg=" + q("Já há uma tarefa em andamento.")
    if path == "/tarefa/responder" and j and j["estado"] == "aguardando":
        j["resposta"] = "s" if d.get("r") == "s" else "n"
        log("tarefa-resposta", j["resposta"])
    if path == "/tarefa/parar" and j and j["estado"] in ("rodando", "aguardando"):
        j["parar"] = True
        if j.get("proc"):
            matar(j["proc"])
        log("tarefa-parar", j["tarefa"])
    return "/tarefa"
