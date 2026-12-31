#!/usr/bin/env python3
"""
Evelyn Gemini  -  acha clipes engraçados de lives usando o Gemini (só áudio)
============================================================================
Roda no Termux. Você cola o link da live e ele lista os momentos engraçados
com minutagem, nota e o MOTIVO de cada um. Analisa a live TODA.

    python evelyn_gemini.py

Como funciona:
  - baixa só o áudio (yt-dlp) e converte para mono/16 kHz/32 kbps (minúsculo)
  - corta em pedaços de 15 min e manda cada um pro Gemini
  - o Gemini devolve os momentos engraçados (início, fim, motivo, nota)
  - tudo que o Gemini já respondeu fica SALVO em picos_evelyn/ID_gemini.json:
    se a internet cair ou o limite diário acabar, rode de novo e ele CONTINUA
  - rodando de novo a mesma live (já analisada), mostra os PRÓXIMOS clipes
  - cria picos.html: toque no minuto e abre a live nele

Instalar (uma vez):
    pkg install python ffmpeg nodejs
    pip install yt-dlp
(Sem biblioteca do Google: ele fala direto com a API, nada pesado pra instalar.)

Chave do Gemini (grátis no Google AI Studio): ele pergunta na 1ª vez e salva em
~/.evelyn_gemini_key (ou use a variável GEMINI_API_KEY).
Para trocar de modelo:  export GEMINI_MODEL=nome-do-modelo
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SEG = 900              # tamanho de cada pedaço mandado pro Gemini (s)
GAP = 45               # distância mínima entre clipes (s): sem clipes repetidos do mesmo momento
ANTES, DEPOIS = 5, 5   # margem em volta do que o Gemini marcou (ele erra uns segundos)
TELA = 15              # quantos clipes mostrar por rodada (a lista completa vai pro picos.txt)
PAUSA = 5              # pausa entre pedaços (s), para não bater no limite por minuto
VERSAO_CACHE = 1
MODELO = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

PROMPT = """Você é um editor de vídeos de TikTok que procura os MELHORES clipes engraçados dentro do áudio de uma live.
Ouça o áudio inteiro e ache os momentos que dariam um clipe curto e forte: piadas, duplo sentido e piadas de \
conotação sexual, reações exageradas, gritos, risadas contagiantes, falas absurdas, tretas, situações vergonhosas, \
timing cômico perfeito.

Regras:
- Cada clipe deve ter de 15 a 60 segundos e incluir a preparação da piada E a reação/risada depois.
- Os tempos são relativos ao INÍCIO deste áudio, no formato MM:SS (ou HH:MM:SS).
- Devolva no máximo 10 clipes, só os realmente bons. Se não houver nada bom, devolva uma lista vazia.
- Em "motivo", explique em uma frase curta por que é engraçado (o que foi dito/aconteceu).
- "nota" vai de 1 a 10 (10 = clipe que viraliza).

Responda SOMENTE com JSON, uma lista neste formato:
[{"inicio": "MM:SS", "fim": "MM:SS", "motivo": "texto curto", "nota": 8}]"""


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


def wake(on):
    """Evita o Android pausar o Termux com a tela apagada (só no Termux)."""
    exe = shutil.which("termux-wake-lock" if on else "termux-wake-unlock")
    if exe:
        subprocess.run([exe], capture_output=True)


# ------------------------------------------------------------------ dados salvos
def cache_ler(path):
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if d.get("v") == VERSAO_CACHE else {}
    except Exception:
        return {}


def cache_gravar(path, d):
    d["v"] = VERSAO_CACHE
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


# ------------------------------------------------------------------ áudio
def baixar_audio(url, vid, pasta):
    """Baixa só o áudio. Nome fixo: se a internet cair, rode de novo e ele continua."""
    prontos = [f for f in pasta.glob(f"_audio_{vid}.*") if not f.name.endswith((".part", ".ytdl"))]
    if prontos:
        print("Áudio já baixado antes: reaproveitando.")
        return prontos[0]
    yt = ["yt-dlp"] if shutil.which("yt-dlp") else [sys.executable, "-m", "yt_dlp"]
    if shutil.which("node"):
        yt += ["--js-runtimes", "node"]
    print("Baixando só o áudio (leve). Se a internet cair, rode de novo: ele continua de onde parou.")
    base = ["-f", "worstaudio/worst", "--no-playlist", "-R", "30", "--fragment-retries", "30",
            "-c", "-o", str(pasta / f"_audio_{vid}.%(ext)s"), url]
    tentativas = [[], ["--extractor-args", "youtube:player_client=default,-android_vr"],
                  ["--extractor-args", "youtube:player_client=web,tv"]]
    for extra in tentativas:
        subprocess.run(yt + extra + base)
        ach = [f for f in sorted(pasta.glob(f"_audio_{vid}.*")) if not f.name.endswith((".part", ".ytdl"))]
        if ach:
            return ach[0]
        print("Não deu certo; tentando de outro jeito...")
    sys.exit("\nO YouTube negou o download. Faça isto e rode de novo:\n"
             "  pip install -U yt-dlp\n"
             "  pkg install nodejs")


def cortar_pedacos(audio, vid, pasta):
    """Converte para mono/16 kHz/32 kbps e corta em pedaços de SEG segundos."""
    pdir = pasta / f"_pedacos_{vid}"
    feitos = sorted(pdir.glob("p_*.mp3")) if pdir.is_dir() else []
    if feitos:
        return feitos
    pdir.mkdir(exist_ok=True)
    print("Convertendo e cortando em pedaços...")
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-vn", "-ac", "1", "-ar", "16000",
                        "-b:a", "32k", "-f", "segment", "-segment_time", str(SEG),
                        "-reset_timestamps", "1", str(pdir / "p_%04d.mp3")])
    feitos = sorted(pdir.glob("p_*.mp3"))
    if r.returncode != 0 or not feitos:
        sys.exit("Falha no ffmpeg ao cortar o áudio. Confira: pkg install ffmpeg")
    return feitos


# ------------------------------------------------------------------ Gemini
def chave_api():
    k = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    arq = Path.home() / ".evelyn_gemini_key"
    if not k and arq.exists():
        k = arq.read_text(encoding="utf-8").strip()
    if not k:
        k = input("Cole sua chave da API do Gemini: ").strip()
        if not k:
            sys.exit("Sem chave, sem Gemini. Pegue uma grátis no Google AI Studio.")
        arq.write_text(k, encoding="utf-8")
        try:
            arq.chmod(0o600)
        except OSError:
            pass
        print("Chave salva em ~/.evelyn_gemini_key")
    return k


def criar_cliente():
    """Sem biblioteca: fala direto com a API do Gemini (Python puro, nada para instalar)."""
    return chave_api(), None


def para_segundos(v):
    """'05:32', '1:05:32', '332' ou 332 -> segundos. None se não der."""
    if isinstance(v, (int, float)):
        return float(v)
    try:
        partes = [float(x) for x in str(v).strip().split(":")]
    except ValueError:
        return None
    s = 0.0
    for x in partes:
        s = s * 60 + x
    return s


def interpretar(texto):
    texto = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.M).strip()
    d = json.loads(texto)
    if isinstance(d, dict):
        d = next((v for v in d.values() if isinstance(v, list)), [])
    return d


API = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


def chamar_gemini(chave, arq):
    """Manda o áudio embutido no pedido. Retorna (texto, motivo_se_vazio)."""
    corpo = {"contents": [{"parts": [
                {"inline_data": {"mime_type": "audio/mpeg",
                                 "data": base64.b64encode(Path(arq).read_bytes()).decode()}},
                {"text": PROMPT}]}],
             "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3}}
    req = urllib.request.Request(API.format(MODELO), data=json.dumps(corpo).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": chave})
    with urllib.request.urlopen(req, timeout=300) as r:
        d = json.loads(r.read().decode())
    cands = d.get("candidates") or []
    partes = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
    texto = "".join(p.get("text", "") for p in partes)
    if not texto:
        motivo = (d.get("promptFeedback") or {}).get("blockReason") or \
                 (cands[0].get("finishReason") if cands else "sem resposta")
        return None, motivo
    return texto, None


def analisar_pedaco(chave, _, arq, idx):
    """Manda um pedaço pro Gemini. Retorna lista de clipes (tempos ABSOLUTOS), 'limite' ou None se falhou."""
    deslocamento = idx * SEG
    for tent in range(4):
        try:
            texto, vazio = chamar_gemini(chave, arq)
            if texto is None:
                print(f"\n  o Gemini não devolveu nada neste pedaço ({vazio}); pode ser o filtro de segurança.")
                return []
            clipes = []
            for it in interpretar(texto):
                ini, fim = para_segundos(it.get("inicio")), para_segundos(it.get("fim"))
                if ini is None:
                    continue
                if fim is None or fim <= ini:
                    fim = ini + 30
                try:
                    nota = float(it.get("nota", 5))
                except (TypeError, ValueError):
                    nota = 5.0
                clipes.append({"ini": deslocamento + ini, "fim": deslocamento + fim,
                               "motivo": str(it.get("motivo", "")).strip(), "nota": nota})
            return clipes
        except urllib.error.HTTPError as e:
            corpo = e.read().decode(errors="replace")
            if e.code in (400, 401, 403, 404):
                dica = {404: "O modelo não existe: troque com  export GEMINI_MODEL=nome-do-modelo",
                        400: "Confira a chave (apague ~/.evelyn_gemini_key para colar outra).",
                        401: "Chave inválida (apague ~/.evelyn_gemini_key para colar outra).",
                        403: "Chave sem permissão (apague ~/.evelyn_gemini_key para colar outra)."}[e.code]
                sys.exit(f"\nErro {e.code} do Gemini. {dica}\n{corpo[:300]}")
            if e.code == 429 and ("perday" in corpo.lower() or "per day" in corpo.lower()):
                print("\nO limite DIÁRIO do Gemini acabou. Rode de novo amanhã: ele continua de onde parou.")
                return "limite"
            espera = 30 * (tent + 1)
            print(f"\n  Gemini ocupado/limite (erro {e.code}); tentando de novo em {espera}s...")
            time.sleep(espera)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
            print(f"\n  falha ({type(e).__name__}); tentando de novo em 10s...")
            time.sleep(10)
    print(f"\n  não consegui analisar o pedaço {idx + 1}.")
    return None


# ------------------------------------------------------------------ coleta
def coletar(url, pasta):
    local = Path(url).expanduser()
    if local.exists():
        plat, vid = "local", "local_" + re.sub(r"\W+", "_", local.stem)[:40]
        fonte = local
    else:
        plat, vid = entender_link(url)
        fonte = None
        if not vid:
            sys.exit("Não entendi o link. Cole o link de um VÍDEO/VOD do YouTube ou da Twitch.")
    cpath = pasta / f"{vid}_gemini.json"
    cache = cache_ler(cpath)
    feitos = cache.setdefault("pedacos", {})

    pedacos = []
    n = cache.get("n")
    if not (n and len(feitos) >= n):
        if fonte is None:
            fonte = baixar_audio(url, vid, pasta)
        pedacos = cortar_pedacos(fonte, vid, pasta)
        cache["n"] = n = len(pedacos)
        cache_gravar(cpath, cache)
        if plat != "local":
            Path(fonte).unlink(missing_ok=True)       # o áudio original já virou pedaços
        print(f"{n} pedaços de {SEG // 60} min (~{n * SEG / 3600:.1f} h de live).")
    else:
        print("Esta live já foi toda analisada: usando os dados salvos.")

    if pedacos:
        cli, types = criar_cliente()
        for i, arq in enumerate(pedacos):
            if str(i) in feitos:
                continue
            print(f"Analisando pedaço {i + 1}/{n} ({hms(i * SEG)}) com o Gemini...", flush=True)
            r = analisar_pedaco(cli, types, arq, i)
            if r == "limite":
                break
            if r is None:
                continue                               # não salva: na próxima rodada tenta de novo
            feitos[str(i)] = r
            cache_gravar(cpath, cache)                 # salva a cada pedaço
            print(f"  {len(r)} clipes achados.")
            time.sleep(PAUSA)
        if len(feitos) >= n:
            shutil.rmtree(pasta / f"_pedacos_{vid}", ignore_errors=True)
        else:
            faltam = n - len(feitos)
            print(f"\nAVISO: faltam {faltam} pedaço(s) (erro ou limite). Rode de novo para completar; "
                  "o que já foi analisado está salvo.")
    return plat, vid, cpath, cache


# ------------------------------------------------------------------ resultado
def juntar(cache):
    """Junta os clipes de todos os pedaços, tira repetidos e põe estrelas pelo ranking."""
    todos = [c for lista in cache.get("pedacos", {}).values() for c in lista]
    todos.sort(key=lambda c: -c["nota"])
    out = []
    for c in todos:
        meio = (c["ini"] + c["fim"]) / 2
        if all(abs(meio - (o["ini"] + o["fim"]) / 2) >= GAP for o in out):
            out.append(dict(c))
    for k, c in enumerate(out):
        r = k / max(1, len(out))
        c["est"] = 3 if r < 0.15 else 2 if r < 0.5 else 1
    return out


def linha(n, c, plat, vid):
    ini, fim = max(0, c["ini"] - ANTES), c["fim"] + DEPOIS
    l = f"{n:>3}. {hms(ini)} → {hms(fim)}  {'★' * c['est']:<3}  nota {c['nota']:g}\n     {c['motivo']}"
    if plat != "local":
        l += f"\n     {link_em(plat, vid, ini)}"
    return l


def gerar_html(top, todos, ja, plat, vid, rodada):
    def esc(t):
        return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def item(c, visto=False):
        ini = max(0, c["ini"] - ANTES)
        href = link_em(plat, vid, ini) if plat != "local" else "#"
        return (f'<a class="{"a visto" if visto else "a"}" href="{href}"><div><b>{hms(ini)}</b> → '
                f'{hms(c["fim"] + DEPOIS)}<br><small>{esc(c["motivo"])}</small></div>'
                f'<span>{"★" * c["est"]} {c["nota"]:g}</span></a>')
    h = ['<!doctype html><html lang="pt-br"><head><meta charset="utf-8">'
         '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Clipes</title><style>'
         'body{font-family:sans-serif;background:#111;color:#eee;margin:0;padding:12px}'
         'h2{font-size:16px;margin:18px 4px 8px;color:#bbb}'
         '.a{display:flex;justify-content:space-between;align-items:center;gap:10px;background:#222;color:#fff;'
         'text-decoration:none;padding:14px;border-radius:12px;margin:8px 0;font-size:18px}'
         '.a small{color:#aaa;font-size:13px}.a span{color:#ffd54a;font-size:14px;white-space:nowrap}'
         '.visto{opacity:.45}</style></head><body>',
         f"<h2>Rodada {rodada}: toque para abrir a live nesse minuto</h2>"]
    h += [item(c) for c in top]
    h.append("<h2>Todos os clipes (apagados = já mostrados antes)</h2>")
    h += [item(c, ja(c)) for c in todos]
    h.append("</body></html>")
    return "\n".join(h)


def abrir_pagina(arq):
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
    print("=== Evelyn Gemini ===")
    url = (sys.argv[1] if len(sys.argv) > 1 else input("Cole o link da live: ")).strip().strip('"')
    if not url:
        sys.exit("Nenhum link.")
    pasta = Path.cwd() / "picos_evelyn"
    pasta.mkdir(exist_ok=True)
    wake(True)
    try:
        plat, vid, cpath, cache = coletar(url, pasta)
    except KeyboardInterrupt:
        sys.exit("\nCancelado. O que o Gemini já analisou ficou salvo: rode de novo para continuar.")
    finally:
        wake(False)

    todos = juntar(cache)
    if not todos:
        sys.exit("\nNenhum clipe achado (ou nenhum pedaço foi analisado ainda).")

    # lembra o que já foi mostrado: cada rodada traz os PRÓXIMOS, sem repetir
    vistos = list(cache.get("vistos", []))
    ja = lambda c: any(abs((c["ini"] + c["fim"]) / 2 - v) < GAP for v in vistos)  # noqa: E731
    novos = [c for c in todos if not ja(c)]
    recomecou = False
    if vistos and not novos:
        vistos, novos, recomecou = [], todos, True
    rodada = len(vistos) // TELA + 1 if vistos else 1
    top = sorted(novos[:TELA], key=lambda c: c["ini"])
    restam = len(novos) - len(top)
    cache["vistos"] = vistos + [(c["ini"] + c["fim"]) / 2 for c in top]
    cache_gravar(cpath, cache)

    completo = [f"{len(todos)} clipes (★★★ = melhor). Modelo: {MODELO}\n",
                f"=== RODADA {rodada}: OS {len(top)} DESTA VEZ (em ordem da live) ==="]
    completo += [linha(n, c, plat, vid) for n, c in enumerate(top, 1)]
    completo += ["", "=== TODOS OS CLIPES (em ordem da live; ✓ = já mostrado antes) ==="]
    ordem = sorted(todos, key=lambda c: c["ini"])
    completo += [("✓ " if ja(c) else "  ") + linha(n, c, plat, vid) for n, c in enumerate(ordem, 1)]
    (Path.cwd() / "picos.txt").write_text("\n".join(completo), encoding="utf-8")
    (Path.cwd() / "picos.html").write_text(gerar_html(top, ordem, ja, plat, vid, rodada), encoding="utf-8")

    if recomecou:
        print("\nVocê já tinha visto todos os clipes desta live: recomecei do melhor.")
    print(f"\n{len(todos)} clipes achados. Rodada {rodada}: os {len(top)} "
          f"{'melhores' if rodada == 1 else 'próximos (sem repetir os de antes)'}:\n")
    for n, c in enumerate(top, 1):
        print(linha(n, c, plat, vid))
    if restam > 0:
        print(f"\nAinda faltam {restam} clipes. Rode de novo com a mesma live para ver os próximos.")
    else:
        print("\nEsses foram os últimos! Se rodar de novo, ele recomeça do melhor.")
    if abrir_pagina(Path.cwd() / "picos.html"):
        print("Abri a página: é só tocar num minuto para ir direto na live.")
    else:
        print(f"Página com botões: {Path.cwd() / 'picos.html'}")
    print(f"Lista completa em: {Path.cwd() / 'picos.txt'}")


if __name__ == "__main__":
    main()

