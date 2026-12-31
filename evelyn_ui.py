#!/usr/bin/env python3
"""Evelyn UI: interface limpa, sem cores, por cima do Evelyn+ (evelyn.py).

Não modifica nenhum arquivo seu. Coloque na mesma pasta do evelyn.py e rode:
    python evelyn_ui.py                      (aceita os mesmos argumentos: --provider, --debug, --voz, --manual)

Usa só caracteres de moldura, negrito e texto apagado: funciona em qualquer terminal.
"""
import sys, io, re, shutil, textwrap, builtins, contextlib

# o evelyn.py imprime o banner antigo ao ser importado: engolimos essa saída
with contextlib.redirect_stdout(io.StringIO()):
    try:
        import evelyn as plus
    except ImportError:
        import evelyn_plus as plus
ev = plus.ev

NOME = "Luigi"

OFF = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"

# o evelyn_termux.py usa estas constantes ao imprimir; sem cor, só negrito/apagado
ev.PINK, ev.GRAY, ev.CYAN, ev.YEL, ev.RED, ev.OFF = BOLD, DIM, "", "", BOLD, OFF

_real_input = builtins.input
_orig_main = ev.main

def tw():
    return shutil.get_terminal_size((48, 24)).columns

# ───────────────────────── banner ─────────────────────────

def make_art(width):
    try:
        from pyfiglet import Figlet
    except Exception:
        return ["E V E L Y N"]
    for font in ("ansi_shadow", "big", "small", "mini"):
        try:
            lines = Figlet(font=font, width=200).renderText("EVELYN").splitlines()
        except Exception:
            continue
        lines = [l.rstrip() for l in lines]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        if lines and max(len(l) for l in lines) <= width:
            return lines
    return ["E V E L Y N"]

def box(title, rows, width):
    inner = width - 4
    t = f" {title} "
    print("╭─" + BOLD + t + OFF + "─" * (width - 3 - len(t)) + "╮")
    for segs in rows:
        used, parts = 0, []
        for text, style in segs:
            room = inner - used
            if room <= 0:
                break
            if len(text) > room:
                text = text[:max(0, room - 1)] + "…"
            parts.append(style + text + OFF)
            used += len(text)
        print("│ " + "".join(parts) + " " * (inner - used) + " │")
    print("╰" + "─" * (width - 2) + "╯")

def banner():
    w = tw()
    print()
    art = make_art(w - 2)
    aw = max(len(l) for l in art)
    pad = " " * max(0, (w - aw) // 2)
    for l in art:
        print(pad + BOLD + l + OFF)
    print()

    active = ev.cfg.get("provider", "groq")
    def model_row(key, name, model, first):
        on = active == key
        return [("modelo  " if first else "        ", DIM),
                (("● " if on else "○ ") + f"{name:<8}", BOLD if on else ""),
                (model, "" if on else DIM)]
    work = str(ev.ST["work"]).replace(str(ev.HOME), "~")
    rows = [
        model_row("gemini", "gemini", ev.cfg.get("gemini_model", "?"), True),
        model_row("groq", "groq", ev.cfg.get("groq_model", "?"), False),
        [("busca   ", DIM), ("tavily" if ev.cfg.get("tavily_key") else "duckduckgo", "")],
        [("pasta   ", DIM), (work, "")],
    ]
    box("EVELYN", rows, min(w, 56))

# ───────────────────────── tokens ─────────────────────────

BASE = {"in": 0, "out": 0, "calls": 0}

def num(n):
    return f"{n:,}".replace(",", ".")

def footer(attached=True):
    """Tokens gastos desde o último rodapé. attached=True fecha a fala; False cobre turnos do /termux."""
    u = ev.USE
    d_in, d_out, d_calls = u["in"] - BASE["in"], u["out"] - BASE["out"], u["calls"] - BASE["calls"]
    if d_calls <= 0:
        if attached:
            print("╰─")
        return
    BASE.update({"in": u["in"], "out": u["out"], "calls": u["calls"]})
    extra = ""
    if tw() >= 60:
        prov = ev.cfg.get("provider", "groq")
        model = ev.cfg.get("gemini_model" if prov == "gemini" else "groq_model", "").split("/")[-1]
        extra = f" · {prov}/{model}"
    lead = "╰─ " if attached else "   "
    print(f"{lead}{BOLD}{num(d_in + d_out)} tokens{OFF}"
          f"{DIM} · ↑{num(d_in)} ↓{num(d_out)} · sessão {num(u['in'] + u['out'])}{extra}{OFF}")

# ───────────────────────── fala e prompt ─────────────────────────

def reply(text):
    text = re.sub(r"^\s*\[[^\]]+\]\s*", "", text).strip()
    width = max(24, min(tw(), 76) - 3)
    print(f"\n╭─ {BOLD}Evelyn{OFF}")
    for para in text.split("\n"):
        for line in (textwrap.wrap(para, width) or [""]):
            print(f"│ {line}")
    footer(attached=True)

def ui_input(prompt=""):
    if "Você:" in prompt:                 # prompt principal
        footer(attached=False)            # tokens de turnos que não passaram por say (ex.: /termux)
        print(f"\n╭─ {BOLD}{NOME}{OFF}")
        return _real_input("╰─› ")
    return _real_input(f"{BOLD}{prompt}{OFF}")   # confirmações e outras perguntas

def ui_main():
    banner()
    real_print = builtins.print
    def once(*a, **k):                    # esconde só a primeira linha simples "Evelyn (provider) · /ajuda..."
        builtins.print = real_print
        if a and str(a[0]).startswith("Evelyn ("):
            return
        real_print(*a, **k)
    builtins.print = once
    _orig_main()

if __name__ == "__main__":
    builtins.input = ui_input      # o Evelyn+ captura este como o "input real" e põe o roteador por cima
    plus._say = reply              # o say() do Evelyn+ passa a imprimir com o visual novo
    ev.main = ui_main
    plus.main()
