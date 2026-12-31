#!/usr/bin/env python3
"""
Evelyn Clipe Finder  (v2)
=========================
Acha os melhores momentos (engraçados / duplo sentido / hype) de lives e VODs do
YouTube e Twitch para você fazer vídeos pro TikTok.

Sinais combinados (quanto mais concordam, mais confiança):
  chat   - gente única rindo / pedindo "clipa" / pico local de mensagens
  audio  - picos de volume (grito, gargalhada) em relação ao normal da live
  fala   - o que o(a) streamer disse (Whisper), só nos trechos candidatos
  heat   - gráfico "Mais reproduzidos" do YouTube (quando existir)
  dup    - palavras de duplo sentido (arquivo palavras_duplo_sentido.txt, você edita)

Leve de propósito: o chat é só texto; o áudio é baixo e processado em 8 kHz; a fala
só roda nos ~30 melhores candidatos; o vídeo só é baixado se você usar --cut.

Instalação (PC/Colab):  pip install chat-downloader yt-dlp faster-whisper   (+ ffmpeg)
Teste sem internet:     python evelyn_clipe_finder.py --demo --perfil duplo-sentido
Uso real:               python evelyn_clipe_finder.py "LINK" --audio --fala --perfil duplo-sentido
Cortar em 9:16:         ... --top 5 --cut
Ensinar o programa:     python evelyn_clipe_finder.py --aprender "1:1,4:0" --out clipes_evelyn
                        (clipe 1 foi bom, clipe 4 foi ruim)
"""
import argparse
import array
import bisect
import json
import math
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORDS_FILE = HERE / "palavras_duplo_sentido.txt"
WEIGHTS_FILE = HERE / "pesos.json"
DEFAULT_WEIGHTS = {"chat": 1.0, "audio": 0.8, "dup": 0.0, "heat": 2.5, "fala": 1.0}

# ----------------------------------------------------------------- sinais de texto
LAUGH = re.compile(
    r"(k{3,}|\b(?:ha){2,}|\b(?:he){2,}|(?:rs){2,}|\blol\b|lmao|\blul\b|kekw|omegalul|icant"
    r"|😂|🤣|💀|morri|chorei|socorro|\bpqp\b|\bmds\b|bizarro)",
    re.I,
)
HYPE = re.compile(
    r"(\bclip+a*\b|!clip|pog+|\bgg\b|a{4,}h*|no{4,}|wo{3,}|insano|absurdo|surreal|mentira"
    r"|que isso|\bwtf\b|\bomg\b|cala a boca|calma)",
    re.I,
)
# streamer percebendo a gafe = quase sempre o melhor trecho de duplo sentido
CORRECAO = re.compile(
    r"(sem maldade|nao e isso|nao foi isso|nao to falando|falei besteira|nao pensem besteira"
    r"|nao pensa besteira|foi mal|nao quis dizer|nao e nada disso)"
)

DEFAULT_WORDS = """# Evelyn Clipe Finder - palavras de duplo sentido
# Uma por linha. Acento e maiúscula não importam. Pode colocar emotes/emojis.
# [leve]   = insinuação leve
# [medio]  = bem sugestivo
# [pesado] = pesado demais (o programa marca o clipe pra você decidir/cortar)
# Linhas com # são comentários. Edite à vontade.

[leve]
pensei besteira
pensou besteira
sem maldade
safado
safada
duplo sentido
ata
ei ei
🤨
😏

[medio]
pervertido
pervertida
hentai
nsfw
ecchi
horny
tarado

[pesado]
# coloque aqui o que você considera pesado demais
"""

LEVELS = ["leve", "medio", "pesado"]
LEVEL_W = (1.0, 1.5, 2.0)


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def fmt_time(sec):
    sec = int(sec)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def mmss_tag(sec):
    sec = int(sec)
    return f"{sec // 3600}h{sec % 3600 // 60}m{sec % 60}s"


# ----------------------------------------------------------------- palavras de duplo sentido
def ensure_words_file():
    if not WORDS_FILE.exists():
        WORDS_FILE.write_text(DEFAULT_WORDS, encoding="utf-8")


def load_dup_patterns():
    """Retorna [regex_leve, regex_medio, regex_pesado] (None se a lista estiver vazia)."""
    ensure_words_file()
    terms = {l: [] for l in LEVELS}
    cur = None
    for line in WORDS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.fullmatch(r"\[(leve|medio|médio|pesado)\]", line.lower())
        if m:
            cur = m.group(1).replace("é", "e")
            continue
        if cur:
            terms[cur].append(re.escape(norm(line)))
    pats = []
    for l in LEVELS:
        if terms[l]:
            pats.append(re.compile(r"(?<!\w)(?:" + "|".join(terms[l]) + r")(?!\w)"))
        else:
            pats.append(None)
    return pats


def dup_level(text, pats):
    """Maior nível de duplo sentido encontrado na mensagem (-1 = nenhum)."""
    n = norm(text)
    for lvl in (2, 1, 0):
        if pats[lvl] and pats[lvl].search(n):
            return lvl
    return -1


def speech_score(text, pats):
    n = norm(text)
    s = 2.0 * len(CORRECAO.findall(n))
    for lvl in range(3):
        if pats[lvl]:
            s += len(pats[lvl].findall(n)) * LEVEL_W[lvl]
    if LAUGH.search(text):
        s += 1.0
    if HYPE.search(text):
        s += 0.5
    return s


# ----------------------------------------------------------------- estatística (sem libs externas)
def smooth_series(raw, k):
    h = k // 2
    n = len(raw)
    out = []
    for i in range(n):
        a, b = max(0, i - h), min(n, i + h + 1)
        out.append(sum(raw[a:b]) / (b - a))
    return out


def local_z(sm, bin_s, guard):
    """Quão acima do 'normal' (±5 min) cada ponto está. Mediana + MAD, recalculado a cada 6 bins."""
    n = len(sm)
    W = 300 // bin_s
    med = [0.0] * n
    mad = [0.0] * n
    for i in range(0, n, 6):
        seg = sm[max(0, i - W): i + W + 1]
        m = statistics.median(seg)
        d = statistics.median([abs(x - m) for x in seg])
        for j in range(i, min(n, i + 6)):
            med[j], mad[j] = m, d
    return [min(15.0, max(0.0, (sm[i] - med[i]) / (1.4826 * mad[i] + guard))) for i in range(n)]


def pick(score, bin_s, n, min_gap, min_score):
    chosen = []
    for i in sorted(range(len(score)), key=lambda k: -score[k]):
        if score[i] < min_score or len(chosen) >= n:
            break
        t = i * bin_s + bin_s / 2
        if all(abs(t - c[1]) >= min_gap for c in chosen):
            chosen.append((i, t))
    return chosen


# ----------------------------------------------------------------- núcleo
def analyze(msgs, audio_db=None, heat=None, duration=None, pats=None, weights=None,
            speech_fn=None, bin_s=5, smooth=3, top=10, min_gap=90, min_score=2.0,
            pre=35, post=12):
    """
    msgs: [(segundos, texto, autor)]   audio_db: dB por segundo   heat: [(ini, fim, 0-1)]
    speech_fn: função(lista de (ini,fim)) -> lista de textos (ou None)
    """
    W = dict(DEFAULT_WEIGHTS)
    W.update(weights or {})
    pats = pats or [None, None, None]
    has_dup_words = any(pats)

    has_chat = len(msgs) >= 20
    msgs = sorted(m for m in msgs if m[0] >= 0) if has_chat else []
    has_audio = bool(audio_db)
    if not has_chat and not has_audio:
        return []

    last = max(int(msgs[-1][0]) if msgs else 0, (len(audio_db) - 1) if has_audio else 0)
    nb = last // bin_s + 1

    # ---- chat
    zc = [0.0] * nb
    zd = [0.0] * nb
    if has_chat:
        auth = [set() for _ in range(nb)]
        laugh_a = [set() for _ in range(nb)]
        hype_a = [set() for _ in range(nb)]
        dup_a = [[set(), set(), set()] for _ in range(nb)] if has_dup_words else None
        for t, text, who in msgs:
            i = int(t) // bin_s
            auth[i].add(who)
            # conta PESSOAS únicas: 1 spammer não vira "momento"
            if LAUGH.search(text):
                laugh_a[i].add(who)
            if HYPE.search(text):
                hype_a[i].add(who)
            if has_dup_words:
                lv = dup_level(text, pats)
                if lv >= 0:
                    dup_a[i][lv].add(who)
        raw = [len(auth[i]) + 1.5 * len(laugh_a[i]) + 2.5 * len(hype_a[i]) for i in range(nb)]
        zc = local_z(smooth_series(raw, smooth), bin_s, 1.0)
        if has_dup_words:
            rawd = [sum(LEVEL_W[l] * len(dup_a[i][l]) for l in range(3)) for i in range(nb)]
            zd = local_z(smooth_series(rawd, smooth), bin_s, 1.0)

    # ---- áudio (dB por segundo -> média por bin)
    za = [0.0] * nb
    if has_audio:
        base = statistics.median(audio_db)
        bins = []
        for i in range(nb):
            seg = audio_db[i * bin_s:(i + 1) * bin_s]
            bins.append(sum(seg) / len(seg) if seg else base)
        za = local_z(smooth_series(bins, smooth), bin_s, 2.0)

    # ---- heatmap do YouTube
    heat_bin = [0.0] * nb
    if heat:
        for s, e, v in heat:
            for i in range(int(s) // bin_s, min(nb, int(e) // bin_s + 1)):
                heat_bin[i] = max(heat_bin[i], v)

    score = [W["chat"] * zc[i] + W["audio"] * za[i] + W["dup"] * zd[i] + W["heat"] * heat_bin[i]
             for i in range(nb)]

    # ---- candidatos (+ fala só neles)
    pool_n = top * 3 if speech_fn else top * 2
    pool = pick(score, bin_s, pool_n, min_gap, min_score)
    sp, sp_text = {}, {}
    has_speech = False
    if speech_fn and pool:
        wins = []
        for i, t in pool:
            end = t + post
            wins.append((max(0, t - pre), min(end, duration) if duration else end))
        texts = speech_fn(wins)
        if texts:
            has_speech = True
            for (i, t), tx in zip(pool, texts):
                sp[i] = speech_score(tx, pats)
                sp_text[i] = tx
            pool.sort(key=lambda c: -(score[c[0]] + W["fala"] * min(sp.get(c[0], 0), 4)))

    times = [m[0] for m in msgs]
    avail = sum([has_chat, has_audio, bool(heat), has_speech])
    out = []
    for i, t in pool:
        final = score[i] + (W["fala"] * min(sp.get(i, 0), 4) if has_speech else 0)
        win = msgs[bisect.bisect_left(times, t - 12):bisect.bisect_right(times, t + 12)] if has_chat else []
        n = max(1, len(win))
        laugh_pct = 100 * sum(1 for m in win if LAUGH.search(m[1])) / n
        hype_n = sum(1 for m in win if HYPE.search(m[1]))
        common = Counter(m[1].strip().lower() for m in win if 2 < len(m[1].strip()) < 25)

        # nível de duplo sentido (chat da janela + fala; fala pesa 3x)
        cnt = [0, 0, 0]
        for m in win:
            lv = dup_level(m[1], pats) if has_dup_words else -1
            if lv >= 0:
                cnt[lv] += 1
        if i in sp_text:
            nt = norm(sp_text[i])
            for l in range(3):
                if pats[l]:
                    cnt[l] += 3 * len(pats[l].findall(nt))
        if cnt[2] >= 2:
            nivel = "pesado"
        elif cnt[1] >= 2:
            nivel = "médio"
        elif cnt[0] >= 3 or cnt[1] >= 1 or cnt[2] >= 1:
            nivel = "leve"
        else:
            nivel = "nenhum"

        fontes = []
        if zc[i] >= 3:
            fontes.append("chat")
        if za[i] >= 3:
            fontes.append("áudio")
        if heat and heat_bin[i] >= 0.6:
            fontes.append("heatmap")
        if sp.get(i, 0) > 0:
            fontes.append("fala")
        k = len(fontes)
        if avail >= 2 and k >= min(3, avail):
            conf = "alta"
        elif k >= 2 or (avail == 1 and final >= 6):
            conf = "média"
        else:
            conf = "baixa"

        start = max(0, t - pre)
        end = t + post
        if duration:
            end = min(end, duration)
        out.append({
            "pico": fmt_time(t),
            "inicio": fmt_time(start),
            "fim": fmt_time(end),
            "inicio_s": round(start),
            "fim_s": round(end),
            "duracao_s": round(end - start),
            "score": round(final, 1),
            "confianca": conf,
            "fontes": fontes,
            "nivel_duplo_sentido": nivel,
            "risada_pct": round(laugh_pct),
            "clipa_pog": hype_n,
            "chat_dizia": [w for w, _ in common.most_common(3)],
            "fala": (sp_text.get(i, "").strip()[:140] or None),
            "sinais": {"chat": round(zc[i], 2), "audio": round(za[i], 2), "dup": round(zd[i], 2),
                       "heat": round(heat_bin[i], 2), "fala": round(min(sp.get(i, 0), 4), 2)},
            "nota": None,
        })
    out.sort(key=lambda c: -c["score"])
    return out


# ----------------------------------------------------------------- fontes de dados
def parse_url(url):
    if "twitch.tv" in url:
        m = re.search(r"/(?:videos|v)/(\d+)", url)
        return "twitch", m.group(1) if m else None
    m = re.search(r"(?:v=|youtu\.be/|/live/)([\w-]{11})", url)
    return "youtube", m.group(1) if m else None


def link_at(platform, vid, sec):
    if platform == "twitch":
        return f"https://www.twitch.tv/videos/{vid}?t={mmss_tag(sec)}"
    return f"https://youtu.be/{vid}?t={int(sec)}"


def load_chat(url, limit_min=None, on_progress=None, should_stop=None):
    try:
        from chat_downloader import ChatDownloader
    except ImportError:
        raise RuntimeError("Falta instalar: pip install chat-downloader yt-dlp")
    print("Lendo o chat (só texto, é leve)...", file=sys.stderr)
    try:
        # poucas tentativas: se a plataforma mudou o formato, não fica preso em loop
        chat = ChatDownloader().get_chat(url, message_types=["text_message"], max_attempts=3)
    except TypeError:
        chat = ChatDownloader().get_chat(url, message_types=["text_message"])
    msgs = []
    for m in chat:
        t = m.get("time_in_seconds")
        if t is None:
            continue
        if limit_min and t > limit_min * 60:
            break
        msgs.append((t, m.get("message", ""), (m.get("author") or {}).get("name", "?")))
        if len(msgs) % 300 == 0:
            if should_stop and should_stop():
                raise Cancelled()
            if on_progress:
                on_progress(len(msgs), t)
    print(f"{len(msgs)} mensagens lidas.", file=sys.stderr)
    return msgs


def load_chat_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [(d["t"], d["msg"], d.get("author", "?")) for d in data]


def youtube_info(url):
    if not shutil.which("yt-dlp"):
        return None, None
    try:
        r = subprocess.run(["yt-dlp", "-J", "--skip-download", "--no-playlist", url],
                           capture_output=True, text=True, timeout=180)
        info = json.loads(r.stdout)
        hm = info.get("heatmap")
        heat = [(x["start_time"], x["end_time"], x["value"]) for x in hm] if hm else None
        return heat, info.get("duration")
    except Exception:
        return None, None


# ----------------------------------------------------------------- áudio e fala
def download_audio(url, outdir, limit_min=None):
    """Baixa só o áudio, na menor qualidade (leve). Volume não precisa de qualidade."""
    if not shutil.which("yt-dlp"):
        raise RuntimeError("Falta o yt-dlp (pip install yt-dlp)")
    outdir.mkdir(exist_ok=True)
    for old in outdir.glob("_audio.*"):
        old.unlink()
    cmd = ["yt-dlp", "-f", "worstaudio/worst", "--no-playlist", "-o", str(outdir / "_audio.%(ext)s"), url]
    if limit_min:
        cmd += ["--download-sections", f"*0-{limit_min * 60}"]
    subprocess.run(cmd, check=False)
    found = sorted(outdir.glob("_audio.*"))
    if not found:
        raise RuntimeError("Não consegui baixar o áudio.")
    return str(found[0])


def audio_duration(path, limit_min=None):
    """Duração do áudio em segundos (para mostrar a porcentagem). None se não souber."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", path], capture_output=True, text=True, timeout=60)
        d = float(r.stdout.strip())
        return min(d, limit_min * 60) if limit_min else d
    except Exception:
        return None


class Cancelled(Exception):
    """Lançada quando a interface visual pede para cancelar."""


PROGRESS_HOOK = None   # a interface visual coloca aqui uma função(label, pct)
CANCEL_HOOK = None     # e aqui uma função() -> True se o usuário cancelou


def show_progress(label, pct):
    if PROGRESS_HOOK:
        PROGRESS_HOOK(label, pct)
        return
    sys.stderr.write(f"\r{label} {pct}%   ")
    sys.stderr.flush()
    if pct >= 100:
        sys.stderr.write("\n")


def audio_levels_fast(path, limit_min=None):
    """Volume (dB) por segundo medido pelo próprio ffmpeg (em C: bem mais rápido no celular)."""
    total = audio_duration(path, limit_min)
    last = -1
    cmd = ["ffmpeg", "-v", "error", "-i", path]
    if limit_min:
        cmd += ["-t", str(limit_min * 60)]
    cmd += ["-vn", "-ac", "1", "-ar", "8000", "-af",
            "asetnsamples=n=8000:p=0,astats=metadata=1:reset=1,"
            "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
            "-f", "null", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
    levels = []
    for line in p.stdout:
        if CANCEL_HOOK and CANCEL_HOOK():
            p.kill()
            raise Cancelled()
        if "RMS_level=" in line:
            v = line.split("=", 1)[1].strip()
            try:
                levels.append(max(-90.0, float(v)))
            except ValueError:
                levels.append(-90.0)  # silêncio total ("-inf")
            if total:
                pct = min(100, int(len(levels) * 100 / total))
                if pct != last:
                    last = pct
                    show_progress("Medindo volume...", pct)
    p.wait()
    if total and last < 100:
        show_progress("Medindo volume...", 100)
    return levels


def audio_levels(path, limit_min=None):
    """Volume (dB) por segundo. Tenta o jeito rápido (ffmpeg); se falhar, cai no jeito em Python."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("Falta o ffmpeg")
    try:
        fast = audio_levels_fast(path, limit_min)
        if len(fast) > 5:
            return fast
        print("\nO método rápido não funcionou neste ffmpeg; usando o método lento "
              "(pode demorar bastante em lives longas).", file=sys.stderr)
    except Exception as e:
        print(f"\nMétodo rápido falhou ({e}); usando o método lento.", file=sys.stderr)
    total = audio_duration(path, limit_min)
    last = -1
    cmd = ["ffmpeg", "-v", "error", "-i", path]
    if limit_min:
        cmd += ["-t", str(limit_min * 60)]
    cmd += ["-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    per_sec = 8000 * 2
    levels, buf = [], b""
    while True:
        if CANCEL_HOOK and CANCEL_HOOK():
            p.kill()
            raise Cancelled()
        chunk = p.stdout.read(per_sec * 30)
        if not chunk:
            break
        buf += chunk
        while len(buf) >= per_sec:
            a = array.array("h")
            a.frombytes(buf[:per_sec])
            buf = buf[per_sec:]
            ms = sum(x * x for x in a) / len(a)
            levels.append(10 * math.log10(ms + 1))
        if total:
            pct = min(100, int(len(levels) * 100 / total))
        else:
            pct = None
        if pct is not None and pct != last:
            last = pct
            show_progress("Medindo volume (lento)...", pct)
        elif pct is None and len(levels) % 600 < 30:
            sys.stderr.write(f"\rMedindo volume (lento)... {len(levels) // 60} min lidos   ")
            sys.stderr.flush()
    p.wait()
    sys.stderr.write("\n")
    return levels


def make_whisper_fn(audio_path, model_name):
    """Transcreve só as janelas candidatas (leve). None se o Whisper não estiver instalado."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("faster-whisper não instalado (pip install faster-whisper): seguindo sem fala.",
              file=sys.stderr)
        return None
    model = WhisperModel(model_name, device="cpu", compute_type="int8")

    def run(windows):
        texts = []
        for s, e in windows:
            with tempfile.TemporaryDirectory() as td:
                wav = str(Path(td) / "w.wav")
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(s), "-t", str(max(1, e - s)),
                                "-i", audio_path, "-ac", "1", "-ar", "16000", wav], check=False)
                segs, _ = model.transcribe(wav, language="pt", vad_filter=True)
                texts.append(" ".join(sg.text for sg in segs))
        return texts

    return run


# ----------------------------------------------------------------- corte vertical (opcional)
def cut_clip(url, clip, outdir, idx):
    if not (shutil.which("yt-dlp") and shutil.which("ffmpeg")):
        print("  (precisa de yt-dlp e ffmpeg pra cortar)", file=sys.stderr)
        return
    raw = outdir / f"_raw_{idx}.mp4"
    final = outdir / f"clipe_{idx:02d}_{clip['inicio'].replace(':', '-')}.mp4"
    subprocess.run(["yt-dlp", "-f", "best[height<=720]/best", "--download-sections",
                    f"*{clip['inicio_s']}-{clip['fim_s']}", "--force-keyframes-at-cuts",
                    "-o", str(raw), url], check=False)
    if not raw.exists():
        return
    vf = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg];"
          "[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    subprocess.run(["ffmpeg", "-y", "-i", str(raw), "-filter_complex", vf, "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "23", "-c:a", "aac", str(final)], check=False)
    raw.unlink(missing_ok=True)
    print(f"  cortado: {final}")


# ----------------------------------------------------------------- aprendizado simples
def load_weights():
    w = dict(DEFAULT_WEIGHTS)
    if WEIGHTS_FILE.exists():
        try:
            w.update(json.loads(WEIGHTS_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return w


def learn(outdir, notas):
    """notas = '1:1,4:0' (rank:1 bom / 0 ruim). Ajusta pesos: sinais mais fortes nos bons sobem."""
    f = Path(outdir) / "clipes.json"
    clips = json.loads(f.read_text(encoding="utf-8"))
    for par in notas.split(","):
        r, v = par.split(":")
        for c in clips:
            if c["rank"] == int(r):
                c["nota"] = int(v)
    f.write_text(json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")
    good = [c["sinais"] for c in clips if c.get("nota") == 1]
    bad = [c["sinais"] for c in clips if c.get("nota") == 0]
    if not good or not bad:
        print("Notas salvas. Para ajustar os pesos preciso de pelo menos 1 bom (1) e 1 ruim (0).")
        return
    w = load_weights()
    for k in ("chat", "audio", "dup", "heat", "fala"):
        mg = sum(s[k] for s in good) / len(good)
        mb = sum(s[k] for s in bad) / len(bad)
        scale = max(abs(mg), abs(mb), 1.0)
        base = w[k] if w[k] > 0 else 0.3
        w[k] = round(min(3.0, max(0.2, base * (1 + 0.3 * (mg - mb) / scale))), 3)
    WEIGHTS_FILE.write_text(json.dumps(w, indent=2), encoding="utf-8")
    print(f"Pesos ajustados e salvos em {WEIGHTS_FILE.name}: {w}")


# ----------------------------------------------------------------- demo
def demo_data(seed=7):
    """Live fake de 2h: 4 momentos no chat+áudio, 1 só de áudio, 1 spammer, duplo sentido em 2890."""
    rnd = random.Random(seed)
    names = [f"user{i}" for i in range(300)]
    filler = ["oi", "boa noite", "que jogo", "to vendo", "eita", "boa", "hmm", "isso ai", "show"]
    msgs = []
    for sec in range(7200):
        if rnd.random() < 0.35:
            msgs.append((sec, rnd.choice(filler), rnd.choice(names)))
    for center in (1210, 2890, 4400, 6010):
        for _ in range(rnd.randint(260, 380)):
            txt = rnd.choice(["KKKKKKKK", "kkkkkkkkk", "CLIPA", "LUL", "KEKW", "morri", "mds", "AAAAAA"])
            msgs.append((center + rnd.uniform(0, 25), txt, rnd.choice(names)))
    for _ in range(120):  # duplo sentido no momento 2890
        msgs.append((2890 + rnd.uniform(0, 20), rnd.choice(["pensei besteira", "safado", "🤨", "sem maldade"]),
                     rnd.choice(names)))
    for k in range(400):  # spammer sozinho (não deve virar clipe)
        msgs.append((5200 + k * 0.1, "kkkkkkkk", "spammer"))
    audio = [45 + rnd.uniform(-1.5, 1.5) for _ in range(7200)]
    for center in (1210, 2890, 4400, 6010, 3300):  # 3300 = só áudio, chat quieto
        for s in range(center - 3, center + 8):
            audio[s] += 14 + rnd.uniform(-2, 2)

    def fake_speech(windows):
        out = []
        for s, e in windows:
            if s <= 2890 <= e:
                out.append("ai gente sem maldade, falei besteira kkkk")
            else:
                out.append("e aí pessoal vamos continuar o jogo")
        return out

    return msgs, audio, fake_speech


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Evelyn Clipe Finder")
    ap.add_argument("url", nargs="?", help="link do VOD/live (YouTube ou Twitch)")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--pre", type=int, default=35, help="segundos ANTES do pico")
    ap.add_argument("--post", type=int, default=12, help="segundos DEPOIS do pico")
    ap.add_argument("--min-gap", type=int, default=90, help="distância mínima entre clipes (s)")
    ap.add_argument("--min-score", type=float, default=2.0, help="sensibilidade (menor = mais clipes)")
    ap.add_argument("--limit-min", type=int, help="analisar só os primeiros N minutos")
    ap.add_argument("--chat-json", help="usar chat salvo [{t,msg,author}]")
    ap.add_argument("--no-heatmap", action="store_true")
    ap.add_argument("--sem-chat", action="store_true", help="não ler o chat (usa só áudio)")
    ap.add_argument("--audio", action="store_true", help="usar picos de volume da live")
    ap.add_argument("--audio-file", help="usar um arquivo de áudio/vídeo local")
    ap.add_argument("--fala", action="store_true", help="transcrever os candidatos (Whisper)")
    ap.add_argument("--whisper", default="small", help="modelo: tiny/base/small/medium")
    ap.add_argument("--perfil", choices=["duplo-sentido"], help="prioriza humor de duplo sentido")
    ap.add_argument("--so-duplo", action="store_true", help="só clipes com algum duplo sentido")
    ap.add_argument("--sem-pesado", action="store_true", help="esconde clipes de nível pesado")
    ap.add_argument("--cut", action="store_true", help="baixar e cortar em 9:16")
    ap.add_argument("--out", default="clipes_evelyn")
    ap.add_argument("--aprender", help="notas dos clipes, ex: '1:1,4:0' (1 bom, 0 ruim)")
    ap.add_argument("--demo", action="store_true", help="testa com dados simulados")
    a = ap.parse_args()

    if a.aprender:
        learn(a.out, a.aprender)
        return

    weights = load_weights()
    if a.perfil == "duplo-sentido" and weights["dup"] <= 0:
        weights["dup"] = 0.8
    pats = load_dup_patterns()

    outdir = Path(a.out)
    outdir.mkdir(exist_ok=True)
    heat = duration = audio_db = speech_fn = None
    platform, vid = "youtube", "DEMO"

    if a.demo:
        msgs, audio_db, speech_fn = demo_data()
    else:
        if not a.url and not (a.audio_file and a.chat_json):
            ap.error("passe o link do VOD ou use --demo")
        msgs = []
        if a.url:
            platform, vid = parse_url(a.url)
        try:
            if a.sem_chat:
                a.audio = True
            msgs = load_chat_json(a.chat_json) if a.chat_json else (
                load_chat(a.url, a.limit_min) if (a.url and not a.sem_chat) else [])
        except Exception as e:
            if not (a.audio or a.audio_file):
                sys.exit(f"Não consegui ler o chat: {e}. Tente --audio para usar só o som.")
            print(f"Chat indisponível ({e}); seguindo só com áudio.", file=sys.stderr)
        if a.url and platform == "youtube" and not a.no_heatmap:
            heat, duration = youtube_info(a.url)
            if heat:
                print("Usando também o 'Mais reproduzidos' do YouTube.", file=sys.stderr)
        audio_path = a.audio_file
        if (a.audio or a.fala) and not audio_path and a.url:
            print("Baixando só o áudio (leve)...", file=sys.stderr)
            audio_path = download_audio(a.url, outdir, a.limit_min)
        if audio_path and (a.audio or a.audio_file or a.fala):
            print("Medindo volume...", file=sys.stderr)
            audio_db = audio_levels(audio_path, a.limit_min)
            duration = duration or len(audio_db)
        if a.fala and audio_path:
            speech_fn = make_whisper_fn(audio_path, a.whisper)

    clips = analyze(msgs, audio_db=audio_db, heat=heat, duration=duration, pats=pats, weights=weights,
                    speech_fn=speech_fn, top=a.top * 2, min_gap=a.min_gap, min_score=a.min_score,
                    pre=a.pre, post=a.post)
    if a.sem_pesado:
        clips = [c for c in clips if c["nivel_duplo_sentido"] != "pesado"]
    if a.so_duplo:
        clips = [c for c in clips if c["nivel_duplo_sentido"] != "nenhum"]
    clips = clips[:a.top]
    if not clips:
        sys.exit("Nenhum pico claro. Tente --min-score 1.5, --audio, ou confira se o VOD tem chat salvo.")

    md = ["# Clipes encontrados\n"]
    print(f"\n{'#':>2}  {'início':8} {'fim':8} {'score':>5}  {'conf.':6} {'duplo':7} fontes")
    for r, c in enumerate(clips, 1):
        c["rank"] = r
        c["link"] = link_at(platform, vid, c["inicio_s"])
        print(f"{r:>2}  {c['inicio']} {c['fim']} {c['score']:>5}  {c['confianca']:6} "
              f"{c['nivel_duplo_sentido']:7} {'+'.join(c['fontes']) or '-'}")
        md.append(f"{r}. **{c['inicio']} → {c['fim']}** (score {c['score']}, confiança {c['confianca']}, "
                  f"duplo sentido: {c['nivel_duplo_sentido']}, fontes: {', '.join(c['fontes']) or '-'}) "
                  f"— {c['link']}")
    (outdir / "clipes.json").write_text(json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "clipes.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\nSalvo em {outdir}/clipes.md e clipes.json. Abra os links e confira.")
    print("Depois: --aprender \"1:1,4:0\" (1 = bom, 0 = ruim) pra ele aprender o seu gosto.")

    if a.cut and a.url:
        for c in clips:
            cut_clip(a.url, c, outdir, c["rank"])


if __name__ == "__main__":
    main()

