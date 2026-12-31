#!/usr/bin/env python3
"""
Evelyn Picos  —  script simples pro celular (Termux)
=====================================================
Você roda, cola o link da live e ele lista as minutagens dos picos
(momentos em que o chat explode e/ou o áudio sobe). Analisa a live TODA.

    python evelyn_picos.py

Feito para lives LONGAS (5h, 12h... sem limite):
  - o chat é lido ao MESMO TEMPO que o áudio é baixado e medido (mais rápido)
  - o chat é resumido na hora (não enche a memória do celular)
  - tudo que foi medido fica SALVO em picos_evelyn/ID_dados.json: se você rodar de
    novo a mesma live, ele usa os dados salvos e termina em segundos
  - se a internet cair no download, rode de novo: ele CONTINUA de onde parou
  - cria picos.html: toque no minuto e abre a live nele (sem copiar link)
  - rodando de novo a mesma live, ele mostra os PRÓXIMOS picos (sem repetir os que já viu)
  - Ctrl+C UMA vez = pula o chat (o áudio segue). Ctrl+C DE NOVO = cancela tudo
  - se o chat falhar, ele avisa e continua só com o áudio

Instalar (uma vez):  pkg install python ffmpeg  &&  pip install chat-downloader yt-dlp
Sem Whisper de propósito (não roda bem no Android).
"""
import array
import json
import math
import os
import random
import re
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

BIN = 5            # segundos por janela
GAP = 45           # distância mínima entre picos (s): ~1 clipe, sem clipes repetidos do mesmo momento
MIN_SCORE = 0.8    # piso bem baixo: o ranking decide, não um limite fixo
ANTES, DEPOIS = 35, 12   # o chat reage DEPOIS do momento: pega o "antes"
TELA = 15          # quantos picos mostrar na tela (a lista completa vai pro picos.txt)
VERSAO_CACHE = 2

LAUGH = re.compile(r"(k{3,}|\b(?:ha){2,}|\b(?:he){2,}|(?:rs){2,}|\blol\b|lmao|\blul\b|kekw|omegalul"
                   r"|icant|😂|🤣|💀|morri|chorei|socorro|\bpqp\b|\bmds\b|bizarro)", re.I)
HYPE = re.compile(r"(\bclip+a*\b|!clip|pog+|\bgg\b|a{4,}h*|no{4,}|wo{3,}|insano|absurdo|surreal"
                  r"|mentira|que isso|\bwtf\b|\bomg\b|cala a boca|calma)", re.I)

# estado compartilhado entre o chat (thread) e o resto
ESTADO = {"pular": False, "total": None, "thread": None, "chat": None}
FILHO = {"p": None}      # processo filho em andamento (yt-dlp / ffmpeg)


def hms(s):
    s = int(s)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def link_em(plat, vid, s):
    s = int(s)
    if plat == "twitch":
        return f"https://www.twitch.tv/videos/{vid}?t={s // 3600}h{s % 3600 // 60}m{s % 60}s"
    return f"https://youtu.be/{vid}?t={s}"


def entender_link(url):
    if "twitch.tv" in url:
        m = re.search(r"/(?:videos|v)/(\d+)", url)
        return "twitch", (m.group(1) if m else None)
    m = re.search(r"(?:v=|youtu\.be/|/live/)([\w-]{11})", url)
    return "youtube", (m.group(1) if m else None)


def sufixo_chat():
    """Mostra o andamento do chat nas barras do áudio, enquanto o chat ainda está sendo lido."""
    th, ch = ESTADO["thread"], ESTADO["chat"]
    if th is not None and th.is_alive() and ch is not None:
        return f" | chat: {ch.n} msgs"
    return ""


def barra(txt, pct):
    sys.stderr.write(f"\r{txt} {pct}%{sufixo_chat()}   ")
    sys.stderr.flush()
    if pct >= 100:
        sys.stderr.write("\n")


def wake(on):
    """Evita o Android pausar o Termux com a tela apagada (só no Termux)."""
    exe = shutil.which("termux-wake-lock" if on else "termux-wake-unlock")
    if exe:
        subprocess.run([exe], capture_output=True)


# ------------------------------------------------------------------ processos filhos e Ctrl+C
def novo_processo(cmd, **kw):
    """Roda o filho em sessão própria: o Ctrl+C do terminal não o mata sozinho (quem decide é o script)."""
    if os.name == "posix":
        kw["start_new_session"] = True
    p = subprocess.Popen(cmd, **kw)
    FILHO["p"] = p
    return p


def matar_filho():
    p = FILHO["p"]
    if p and p.poll() is None:
        try:
            if os.name == "posix":
                os.killpg(p.pid, signal.SIGTERM)
            else:
                p.kill()
        except Exception:
            pass


def chat_ativo():
    th = ESTADO["thread"]
    return bool(th and th.is_alive())


def _sigint(sig, frame):
    """1º Ctrl+C com o chat rodando = pula o chat. Depois disso (ou sem chat) = cancela tudo."""
    if chat_ativo() and not ESTADO["pular"]:
        ESTADO["pular"] = True
        sys.stderr.write("\nPulando o chat... (aperte Ctrl+C de novo para cancelar tudo)\n")
    else:
        raise KeyboardInterrupt


# ------------------------------------------------------------------ chat (resumido na hora)
class Chat:
    """Guarda só contagens por janela de 5 s: uso de memória baixo mesmo com milhões de mensagens."""

    def __init__(self):
        self.pess, self.rir, self.emp = {}, {}, {}
        self.fixo = None          # depois de 'congelar', só ficam as contagens
        self.n = 0
        self.ult = 0.0

    def add(self, t, txt, who):
        if self.fixo is not None or t < 0:
            return
        i = int(t) // BIN
        h = hash(who)
        self.pess.setdefault(i, set()).add(h)      # conta PESSOAS: 1 spammer não vira pico
        if LAUGH.search(txt):
            self.rir.setdefault(i, set()).add(h)
        if HYPE.search(txt):
            self.emp.setdefault(i, set()).add(h)
        self.n += 1
        if t > self.ult:
            self.ult = t

    def cont(self, i):
        """(pessoas, rindo, empolgadas) na janela i."""
        if self.fixo is not None:
            return self.fixo.get(i, (0, 0, 0))
        return (len(self.pess.get(i, ())), len(self.rir.get(i, ())), len(self.emp.get(i, ())))

    def congelar(self):
        if self.fixo is None:
            chaves = set(list(self.pess)) | set(list(self.rir)) | set(list(self.emp))
            self.fixo = {i: (len(self.pess.get(i, ())), len(self.rir.get(i, ())), len(self.emp.get(i, ())))
                         for i in chaves}
            self.pess, self.rir, self.emp = {}, {}, {}      # libera memória

    def resumo(self, status):
        self.congelar()
        return {"status": status, "n": self.n, "ult": self.ult,
                "cont": {str(i): list(v) for i, v in self.fixo.items()}}

    @classmethod
    def do_cache(cls, d):
        c = cls()
        c.fixo = {int(k): tuple(v) for k, v in d["cont"].items()}
        c.n, c.ult = d["n"], d["ult"]
        return c


def _ler_chat_thread(url, chat, res):
    """Roda em segundo plano. Termina com res['status'] = ok | parcial | falhou | vazio."""
    try:
        from chat_downloader import ChatDownloader
    except ImportError:
        res.update(status="falhou", aviso="chat-downloader não instalado (pip install chat-downloader): "
                                         "sigo só com áudio.")
        return
    try:
        try:
            fonte = ChatDownloader().get_chat(url, message_types=["text_message"], max_attempts=3)
        except TypeError:
            fonte = ChatDownloader().get_chat(url, message_types=["text_message"])
        for m in fonte:
            if ESTADO["pular"]:
                break
            t = m.get("time_in_seconds")
            if t is None:
                continue
            chat.add(t, m.get("message", "") or "", (m.get("author") or {}).get("name", "?"))
        if ESTADO["pular"]:
            res.update(status="parcial", aviso="Você pulou o chat." +
                       (" Usei só o que já tinha lido." if chat.n >= 20 else ""))
        elif chat.n < 20:
            res.update(status="vazio", aviso="Esse VOD não tem chat salvo (ou quase nada). Sigo só com o áudio.")
        else:
            res.update(status="ok")
    except Exception as e:  # noqa: BLE001
        res.update(status="falhou",
                   aviso=f"Não consegui ler o chat dessa live ({type(e).__name__}). Sigo só com o áudio.")


def esperar_chat(chat, res):
    """Espera o chat terminar mostrando o andamento. Ctrl+C = pula o chat."""
    th = ESTADO["thread"]
    if th is None:
        return
    while th.is_alive():
        th.join(2)
        if ESTADO["pular"]:
            th.join(5)          # dá uns segundos para ele parar; se estiver travado na rede, segue sem ele
            break
        if th.is_alive():
            total = ESTADO["total"]
            pc = f" ({min(99, int(chat.ult * 100 / total))}% da live)" if total else ""
            sys.stderr.write(f"\rLendo o chat... {chat.n} mensagens, até {hms(chat.ult)}{pc}"
                             f"  | Ctrl+C = pular o chat   ")
            sys.stderr.flush()
    sys.stderr.write("\n")
    if th.is_alive():                       # travado: usa o que já leu
        res.update(status="parcial", aviso="O chat travou; usei só o que já tinha lido." if chat.n >= 20
                   else "O chat travou. Sigo só com o áudio.")
    chat.congelar()


# ------------------------------------------------------------------ dados salvos (cache)
def cache_ler(path):
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if d.get("v") == VERSAO_CACHE else {}
    except Exception:
        return {}


def cache_gravar(path, d):
    d["v"] = VERSAO_CACHE
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


# ------------------------------------------------------------------ áudio
def baixar_audio(url, vid, pasta):
    """Baixa só o áudio. O nome fixo permite CONTINUAR se a internet cair (é só rodar de novo)."""
    prontos = [f for f in pasta.glob(f"_audio_{vid}.*") if not f.name.endswith((".part", ".ytdl"))]
    if prontos:
        print("Áudio já baixado antes: reaproveitando.")
        return str(prontos[0])
    yt = ["yt-dlp"] if shutil.which("yt-dlp") else [sys.executable, "-m", "yt_dlp"]
    if shutil.which("node"):
        yt += ["--js-runtimes", "node"]          # o YouTube exige um "motor JavaScript" (node) para liberar o áudio
    print("Baixando só o áudio (leve). Se a internet cair, rode de novo: ele continua de onde parou.")
    base = ["-f", "worstaudio/worst", "--no-playlist", "-R", "30", "--fragment-retries", "30",
            "-c", "-o", str(pasta / f"_audio_{vid}.%(ext)s"), url]
    # 1ª tentativa normal; se o YouTube negar (403), tenta de novo sem o cliente que costuma dar 403
    tentativas = [[], ["--extractor-args", "youtube:player_client=default,-android_vr"],
                  ["--extractor-args", "youtube:player_client=web,tv"]]
    for extra in tentativas:
        p = novo_processo(yt + extra + base)
        p.wait()
        ach = [f for f in sorted(pasta.glob(f"_audio_{vid}.*")) if not f.name.endswith((".part", ".ytdl"))]
        if ach:
            return str(ach[0])
        if ESTADO["pular"] and not chat_ativo():
            break
        print("Não deu certo; tentando de outro jeito...")
    print("\nO YouTube negou o download. Faça isto e rode de novo:\n"
          "  pip install -U yt-dlp\n"
          "  pkg install nodejs")
    return None


def duracao(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                           capture_output=True, text=True, timeout=120)
        return float(r.stdout.strip())
    except Exception:
        return None


def ajustar_ao_tempo(niveis, total):
    """Trava de segurança: se o nº de medidas não bate com a duração real, reescala para 1 por segundo."""
    if not total or abs(len(niveis) - total) <= max(5, 0.03 * total):
        return niveis
    n = int(total)
    f = len(niveis) / n
    return [sum(niveis[int(i * f):max(int(i * f) + 1, int((i + 1) * f))]) /
            len(niveis[int(i * f):max(int(i * f) + 1, int((i + 1) * f))]) for i in range(n)]


def volume_por_segundo(path, total):
    """dB por segundo. Tenta o jeito rápido (ffmpeg); senão, o lento em Python. Com porcentagem."""
    niveis, ult = [], -1
    try:
        # aresample PRIMEIRO: sem isso, áudio de 44,1/48 kHz gerava horários 5-6x errados
        p = novo_processo(
            ["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-af",
             "aresample=8000,asetnsamples=n=8000:p=0,astats=metadata=1:reset=1,"
             "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-", "-f", "null", "-"],
            stdout=subprocess.PIPE, text=True)
        for linha in p.stdout:
            if "RMS_level=" in linha:
                try:
                    niveis.append(max(-90.0, float(linha.split("=", 1)[1])))
                except ValueError:
                    niveis.append(-90.0)
                if total:
                    pc = min(100, int(len(niveis) * 100 / total))
                    if pc != ult:
                        ult = pc
                        barra("Medindo o volume...", pc)
        p.wait()
        if total and ult < 100:
            barra("Medindo o volume...", 100)
        if len(niveis) > 5:
            return ajustar_ao_tempo(niveis, total)
    except FileNotFoundError:
        sys.exit("Falta o ffmpeg: rode  pkg install ffmpeg")
    print("O jeito rápido não funcionou; usando o lento (em live longa pode demorar bastante)...")
    niveis, ult, buf = [], -1, b""
    p = novo_processo(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "8000",
                       "-f", "s16le", "-"], stdout=subprocess.PIPE)
    while True:
        ch = p.stdout.read(16000 * 30)
        if not ch:
            break
        buf += ch
        while len(buf) >= 16000:
            a = array.array("h")
            a.frombytes(buf[:16000])
            buf = buf[16000:]
            niveis.append(10 * math.log10(sum(x * x for x in a) / len(a) + 1))
        if total:
            pc = min(100, int(len(niveis) * 100 / total))
            if pc != ult:
                ult = pc
                barra("Medindo o volume (lento)...", pc)
    return niveis


# ------------------------------------------------------------------ detecção
def suavizar(v, k=3):
    h = k // 2
    return [sum(v[max(0, i - h):i + h + 1]) / len(v[max(0, i - h):i + h + 1]) for i in range(len(v))]


def z_local(v, folga):
    """Quanto cada ponto passa do 'normal' dos ±5 min em volta (mediana + MAD). Serve para live de qualquer tamanho."""
    n, W = len(v), 300 // BIN
    med, mad = [0.0] * n, [0.0] * n
    for i in range(0, n, 6):
        seg = v[max(0, i - W):i + W + 1]
        m = statistics.median(seg)
        d = statistics.median([abs(x - m) for x in seg])
        for j in range(i, min(n, i + 6)):
            med[j], mad[j] = m, d
    return [min(15.0, max(0.0, (v[i] - med[i]) / (1.4826 * mad[i] + folga))) for i in range(n)]


def z_audio(a):
    """Detecta REAÇÕES: o volume dos próximos 4 s comparado com os ~60 s ANTERIORES (por segundo).
    Trecho alto sustentado (jogo/música) não conta depois do começo; subida brusca (grito/risada) conta."""
    n = len(a)
    cum = [0.0]
    for x in a:
        cum.append(cum[-1] + x)
    # variação normal da voz do(a) streamer (MAD) a cada 30 s, em ±5 min
    spread = [3.0] * (n // 30 + 1)
    for b in range(len(spread)):
        c = b * 30
        seg = a[max(0, c - 300):c + 300]
        if len(seg) > 20:
            m = statistics.median(seg)
            spread[b] = 1.4826 * statistics.median([abs(x - m) for x in seg]) + 1.5
    out = [0.0] * n
    for t in range(n):
        ant = a[max(0, t - 65):max(t - 5, 0)]
        if len(ant) < 15:
            continue
        base = statistics.median(ant)
        fut = (cum[min(n, t + 4)] - cum[t]) / max(1, min(n, t + 4) - t)
        out[t] = min(15.0, max(0.0, (fut - base) / spread[t // 30]))
    return out


def achar_picos(chat, audio):
    """Retorna (picos ordenados por tempo, avisos). Devolve sempre os MELHORES colocados (sem limite fixo)."""
    avisos = []
    tem_chat, tem_audio = chat.n >= 20, bool(audio)
    if not (tem_chat or tem_audio):
        return [], ["Sem chat e sem áudio: nada para analisar."]
    fim = max(int(chat.ult) if tem_chat else 0, len(audio) - 1 if tem_audio else 0)
    nb = fim // BIN + 1

    zc = [0.0] * nb
    if tem_chat:
        raw = []
        for i in range(nb):
            pe, ri, em = chat.cont(i)
            raw.append(pe + 1.5 * ri + 2.5 * em)
        zc = z_local(suavizar(raw), 1.0)

    za = [0.0] * nb
    if tem_audio:
        zs = z_audio(audio)
        za = [max(zs[i * BIN:(i + 1) * BIN] or [0.0]) for i in range(nb)]   # melhor segundo de cada janela

    # chat que cobre só parte da live: não deixa ele engolir o resto
    if tem_chat and tem_audio and chat.ult < 0.8 * len(audio):
        p99 = lambda v: sorted(v)[int(0.99 * (len(v) - 1))] if v else 0.0  # noqa: E731
        pc, pa = p99(zc[:int(chat.ult) // BIN + 1]), p99(za)
        if pc > pa > 0:
            zc = [x * pa / pc for x in zc]
        avisos.append(f"O chat só cobre até {hms(chat.ult)} (a live tem {hms(len(audio))}). "
                      "Depois disso os picos vêm só do áudio.")

    score = [zc[i] + za[i] for i in range(nb)]
    horas = max(1.0, nb * BIN / 3600)
    limite = int(max(80, 60 * horas))           # até ~60 por hora (5h = 300): pega o máximo possível
    picos = []
    for i in sorted(range(nb), key=lambda k: -score[k]):
        if score[i] < MIN_SCORE or len(picos) >= limite:
            break
        t = i * BIN + BIN / 2
        if t < 30:
            continue                              # efeito de borda do começo da live
        if all(abs(t - p["t"]) >= GAP for p in picos):
            quem = [n for n, z in (("chat", zc[i]), ("áudio", za[i])) if z >= 1.5]
            picos.append({"t": t, "score": score[i], "fontes": quem or ["fraco"]})
    # estrelas pela POSIÇÃO no ranking (não por um valor fixo): top 15% ★★★, próximos 35% ★★, resto ★
    ordem = sorted(picos, key=lambda p: -p["score"])
    for k, p in enumerate(ordem):
        r = k / max(1, len(ordem))
        p["est"] = 3 if r < 0.15 else 2 if r < 0.5 else 1
    picos.sort(key=lambda p: p["t"])
    return picos, avisos


# ------------------------------------------------------------------ demo
def dados_demo():
    rnd = random.Random(7)
    nomes = [f"u{i}" for i in range(300)]
    chat = Chat()
    for s in range(7200):
        if rnd.random() < .35:
            chat.add(s, "oi", rnd.choice(nomes))
    for c in (1210, 2890, 4400, 6010):
        for _ in range(300):
            chat.add(c + rnd.uniform(0, 25), rnd.choice(["KKKKK", "LUL", "clipa", "morri"]), rnd.choice(nomes))
    for k in range(400):
        chat.add(5200 + k * .1, "kkkkkkk", "spammer")
    audio = [45 + rnd.uniform(-1.5, 1.5) for _ in range(7200)]
    for c in (1210, 2890, 3300, 4400, 6010):
        for s in range(c - 3, c + 8):
            audio[s] += 14
    return chat, audio


# ------------------------------------------------------------------ main
def linha_pico(n, p, plat, vid):
    ini, fim = max(0, p["t"] - ANTES), p["t"] + DEPOIS
    l = f"{n:>3}. {hms(ini)} → {hms(fim)}  {'★' * p['est']:<3}  [{'+'.join(p['fontes'])}]"
    if vid != "DEMO":
        l += f"\n     {link_em(plat, vid, ini)}"
    return l


def coletar(url, pasta, avisos):
    """Pega chat + áudio de um link (os dois ao mesmo tempo) e usa/atualiza os dados salvos."""
    plat, vid = entender_link(url)
    if not vid:
        sys.exit("Não entendi o link. Cole o link de um VÍDEO/VOD do YouTube ou da Twitch.")
    cpath = pasta / f"{vid}_dados.json"
    cache = cache_ler(cpath)
    usados = []

    chat, res = Chat(), {"status": "rodando"}
    if "chat" in cache:
        chat = Chat.do_cache(cache["chat"])
        res["status"] = cache["chat"].get("status", "ok")
        usados.append("chat")
    else:
        ESTADO["chat"] = chat
        th = threading.Thread(target=_ler_chat_thread, args=(url, chat, res), daemon=True)
        ESTADO["thread"] = th
        print("Lendo o chat em segundo plano (Ctrl+C UMA vez = pular o chat).")
        th.start()

    audio, total, caminho = None, cache.get("total"), None
    if "audio" in cache:
        audio = cache["audio"]
        ESTADO["total"] = total
        usados.append("áudio")
    else:
        caminho = baixar_audio(url, vid, pasta)
        total = duracao(caminho) if caminho else None
        ESTADO["total"] = total
        if total:
            print(f"Live de {hms(total)} ({total / 3600:.1f} h).")
        audio = volume_por_segundo(caminho, total) if caminho else None
        if audio:
            cache["audio"] = [round(x, 1) for x in audio]
            cache["total"] = total
            cache_gravar(cpath, cache)                     # salva já: não perde se algo falhar depois
            Path(caminho).unlink(missing_ok=True)          # só apaga depois de medir e salvar
    if usados:
        print(f"Usando dados salvos desta live ({' e '.join(usados)}). "
              f"Para refazer do zero, apague o arquivo picos_evelyn/{vid}_dados.json")

    if ESTADO["thread"] is not None:
        esperar_chat(chat, res)
        if res.get("aviso"):
            avisos.append(res["aviso"])
        if res["status"] in ("ok", "parcial", "vazio"):    # 'falhou' não salva: na próxima ele tenta de novo
            cache["chat"] = chat.resumo(res["status"])
            cache_gravar(cpath, cache)
    elif chat.n and res["status"] == "parcial":
        avisos.append("O chat salvo é parcial (você pulou ou ele travou). Para tentar de novo, apague "
                      f"picos_evelyn/{vid}_dados.json")

    if not audio:
        if chat.n < 20:
            sys.exit("Não consegui baixar o áudio nem ler o chat. Confira se é um VOD (live já "
                     "terminada) e rode de novo: se a internet caiu, ele continua de onde parou.")
        avisos.append("Não consegui baixar o áudio. Usei só o chat.")
    return plat, vid, chat, audio


def gerar_html(top, picos, ja, plat, vid, rodada):
    """Página com os picos como botões: tocou, abre a live já no minuto certo."""
    def item(n, p, visto=False):
        ini = max(0, p["t"] - ANTES)
        href = link_em(plat, vid, ini) if vid != "DEMO" else "#"
        cls = "a visto" if visto else "a"
        return (f'<a class="{cls}" href="{href}"><b>{hms(ini)}</b> → {hms(p["t"] + DEPOIS)}'
                f'<span>{"★" * p["est"]} {"+".join(p["fontes"])}</span></a>')
    h = ['<!doctype html><html lang="pt-br"><head><meta charset="utf-8">'
         '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Picos</title><style>'
         'body{font-family:sans-serif;background:#111;color:#eee;margin:0;padding:12px}'
         'h2{font-size:16px;margin:18px 4px 8px;color:#bbb}'
         '.a{display:flex;justify-content:space-between;align-items:center;background:#222;color:#fff;'
         'text-decoration:none;padding:16px;border-radius:12px;margin:8px 0;font-size:18px}'
         '.a span{color:#ffd54a;font-size:14px}.visto{opacity:.45}'
         '</style></head><body>']
    h.append(f"<h2>Rodada {rodada}: toque para abrir a live nesse minuto</h2>")
    h += [item(n, p) for n, p in enumerate(top, 1)]
    h.append("<h2>Todos os picos (apagados = já mostrados antes)</h2>")
    h += [item(n, p, ja(p)) for n, p in enumerate(picos, 1)]
    h.append("</body></html>")
    return "\n".join(h)


def abrir_pagina(arq):
    """No Termux abre a página no navegador; também copia para Downloads (abre pelo gerenciador de arquivos)."""
    dl = Path.home() / "storage" / "downloads"
    if dl.is_dir():
        try:
            shutil.copy(arq, dl / "picos.html")
        except OSError:
            pass
    exe = shutil.which("termux-open")
    if exe:
        subprocess.run([exe, str(arq)], capture_output=True)
        return True
    return False


def main():
    print("=== Evelyn Picos ===")
    url = (sys.argv[1] if len(sys.argv) > 1 else input("Cole o link da live: ")).strip().strip('"')
    if not url:
        sys.exit("Nenhum link.")
    pasta = Path.cwd() / "picos_evelyn"
    pasta.mkdir(exist_ok=True)
    signal.signal(signal.SIGINT, _sigint)
    wake(True)
    avisos, plat, vid = [], "youtube", "DEMO"
    try:
        if url.lower() == "demo":
            chat, audio = dados_demo()
        else:
            local = Path(url).expanduser()
            if local.exists():
                chat, audio = Chat(), volume_por_segundo(str(local), duracao(str(local)))
                avisos.append("Arquivo local: sem chat, só áudio.")
            else:
                plat, vid, chat, audio = coletar(url, pasta, avisos)
        picos, av2 = achar_picos(chat, audio)
        avisos += av2
    except KeyboardInterrupt:
        matar_filho()
        sys.exit("\nCancelado. O que já tinha sido medido ficou salvo: rode de novo para continuar.")
    finally:
        wake(False)

    print()
    print(f"Dados usados: chat = {chat.n} mensagens"
          f"{' (até ' + hms(chat.ult) + ')' if chat.n else ''} | áudio = {len(audio) if audio else 0} s"
          f"{' (' + hms(len(audio)) + ')' if audio else ''}")
    for a in avisos:
        print(f"AVISO: {a}")
    if not picos:
        sys.exit("\nNenhum pico claro. Confira se a live tem chat salvo e áudio.")

    melhores = sorted(picos, key=lambda p: -p["score"])
    # lembra quais picos já foram mostrados desta live: cada rodada traz os PRÓXIMOS, sem repetir
    cpath = pasta / f"{vid}_dados.json" if vid != "DEMO" else None
    dados = cache_ler(cpath) if cpath and cpath.exists() else {}
    vistos = list(dados.get("vistos", []))
    ja = lambda p: any(abs(p["t"] - v) < GAP for v in vistos)  # noqa: E731
    novos = [p for p in melhores if not ja(p)]
    recomecou = False
    if vistos and not novos:
        vistos, novos, recomecou = [], melhores, True
    rodada = len(vistos) // TELA + 1 if vistos else 1
    top = sorted(novos[:TELA], key=lambda p: p["t"])
    restam = len(novos) - len(top)
    if dados and ("audio" in dados or "chat" in dados):
        dados["vistos"] = vistos + [p["t"] for p in top]
        cache_gravar(cpath, dados)

    completo = [f"{len(picos)} picos (★★★ = mais forte). Clipe = {ANTES} s antes até {DEPOIS} s depois do pico.\n",
                f"=== RODADA {rodada}: OS {len(top)} DESTA VEZ (em ordem da live) ==="]
    completo += [linha_pico(n, p, plat, vid) for n, p in enumerate(top, 1)]
    completo += ["", "=== TODOS OS PICOS (em ordem da live; ✓ = já mostrado em rodada anterior) ==="]
    completo += [("✓ " if ja(p) else "  ") + linha_pico(n, p, plat, vid) for n, p in enumerate(picos, 1)]
    (Path.cwd() / "picos.txt").write_text("\n".join(completo), encoding="utf-8")
    (Path.cwd() / "picos.html").write_text(gerar_html(top, picos, ja, plat, vid, rodada), encoding="utf-8")

    if recomecou:
        print("Você já tinha visto todos os picos desta live: recomecei do mais forte.\n")
    print(f"{len(picos)} picos encontrados. Rodada {rodada}: os {len(top)} "
          f"{'mais fortes' if rodada == 1 else 'próximos (sem repetir os de antes)'} (★★★ = melhor):\n")
    for n, p in enumerate(top, 1):
        print(linha_pico(n, p, plat, vid))
    if restam > 0:
        print(f"\nAinda faltam {restam} picos. Rode de novo com a mesma live para ver os próximos.")
    else:
        print("\nEsses foram os últimos! Se rodar de novo, ele recomeça do mais forte.")
    if abrir_pagina(Path.cwd() / "picos.html"):
        print("Abri a página com os picos: é só tocar num minuto para ir direto na live.")
    else:
        print(f"Página com botões: {Path.cwd() / 'picos.html'} (abra no navegador e toque no minuto)")
    print(f"\nLista completa ({len(picos)} picos) salva em: {Path.cwd() / 'picos.txt'}")
    print("Para ver de novo:  cat picos.txt     (ou:  less picos.txt)")


if __name__ == "__main__":
    main()
