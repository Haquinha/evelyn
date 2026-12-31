import os, json, asyncio, urllib.request, urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import edge_tts

PASTA = os.path.dirname(os.path.abspath(__file__))
PORTA = 8765
IA = os.environ.get("EVELYN_IA", "gemini")  # gemini ou groq
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
VOZ = os.environ.get("EVELYN_VOZ", "pt-BR-FranciscaNeural")


def persona(extra="", curto=True, ctx=""):
    p = os.path.join(PASTA, "evelyn_persona_video.txt")
    if extra.strip():
        base = extra
    elif os.path.exists(p):
        base = open(p, encoding="utf-8").read()
    else:
        base = "Você é Evelyn, uma bruxa gótica sarcástica e carismática."
    if ctx.strip():
        base += ("\n\nCONTEXTO DO VÍDEO (obrigatório): " + ctx.strip() +
                 "\nMantenha-se sempre dentro deste tema e deste contexto. Se a conversa fugir dele, "
                 "traga de volta com naturalidade, sem dizer que existe um contexto.")
    if not curto:
        return base + "\nVocê está escrevendo um roteiro de falas curtas para serem lidas em voz alta: sem emojis, sem markdown e sem ações entre asteriscos."
    return base + "\nSuas falas serão lidas em voz alta: responda curto (1 a 3 frases), sem emojis, sem markdown e sem ações entre asteriscos."


def post_json(url, dados, headers=None):
    h = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    h.update(headers or {})
    req = urllib.request.Request(url, json.dumps(dados).encode(), h)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def chat(msgs, extra="", ia=None, mx=250, curto=True, ctx="", img=None):
    if (ia or IA) == "groq":
        if img:
            raise Exception("Imagem só funciona com o Gemini. Troque em Cérebro.")
        r = post_json(
            "https://api.groq.com/openai/v1/chat/completions",
            {"model": GROQ_MODEL, "max_tokens": mx,
             "messages": [{"role": "system", "content": persona(extra, curto, ctx)}] + msgs},
            {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]})
        return r["choices"][0]["message"]["content"].strip()
    contents = [{"role": "user" if m["role"] == "user" else "model",
                 "parts": [{"text": m["content"]}]} for m in msgs]
    if img and contents:
        contents[-1]["parts"].append({"inline_data": {"mime_type": "image/jpeg", "data": img}})
    url = ("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s"
           % (GEMINI_MODEL, os.environ["GEMINI_API_KEY"]))
    r = post_json(url, {"system_instruction": {"parts": [{"text": persona(extra, curto, ctx)}]},
                        "contents": contents,
                        "generationConfig": {"maxOutputTokens": mx + 150}})
    return r["candidates"][0]["content"]["parts"][0]["text"].strip()


async def tts(texto, voz, rate="+0%", pitch="+0Hz"):
    audio = b""
    async for c in edge_tts.Communicate(texto, voz, rate=rate, pitch=pitch).stream():
        if c["type"] == "audio":
            audio += c["data"]
    return audio


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=PASTA, **k)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def resp(self, codigo, tipo, corpo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path != "/tts":
            return super().do_GET()
        q = urllib.parse.parse_qs(u.query)
        try:
            audio = asyncio.run(tts(q.get("text", [""])[0], q.get("voz", [VOZ])[0], q.get("rate", ["+0%"])[0], q.get("pitch", ["+0Hz"])[0]))
            self.resp(200, "audio/mpeg", audio)
        except Exception as e:
            print("ERRO tts:", e)
            self.resp(500, "text/plain; charset=utf-8", str(e).encode())

    def do_POST(self):
        if self.path != "/chat":
            return self.resp(404, "text/plain", b"nao encontrado")
        try:
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            corpo = json.dumps({"texto": chat(d["mensagens"], d.get("persona", ""), d.get("ia"), int(d.get("max", 250)), not d.get("roteiro"), d.get("contexto", ""), d.get("imagem"))}).encode()
            self.resp(200, "application/json", corpo)
        except Exception as e:
            print("ERRO chat:", e)
            self.resp(500, "text/plain; charset=utf-8", str(e).encode())


if __name__ == "__main__":
    print("Evelyn Studio em http://localhost:%d  (IA: %s)" % (PORTA, IA))
    ThreadingHTTPServer(("127.0.0.1", PORTA), H).serve_forever()
