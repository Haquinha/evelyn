"""
evelyn_temas.py — módulo plug-in da Evelyn: acha temas de vídeo todo dia.

Não mexe no código da Evelyn. Basta importar e ligar em poucas linhas
(veja o fim do arquivo). Só precisa de:  pip install requests

O módulo busca o que está em alta na cultura nerd e geek em geral
(anime, games, filmes, séries, quadrinhos, tecnologia) no Reddit, AniList
e Google Trends e,
se você passar a função de IA da Evelyn, transforma isso em ideias.
Sem IA, ele devolve só a lista bruta de tendências.
"""

import json
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import requests

# ----------------------- CONFIG (mexa só aqui) -----------------------
FOCO = "cultura nerd e geek em geral (anime, mangá, games, filmes, séries, quadrinhos, tecnologia)"
SUBREDDITS = ["anime", "manga", "gaming", "Games", "movies", "television",
              "marvelstudios", "DC_Cinematic", "StarWars", "nintendo",
              "pcgaming", "comicbooks", "technology"]
PAIS_TRENDS = "BR"
IDEIAS_POR_DIA = 5
ARQUIVO_USADOS = Path(__file__).with_name("temas_usados.json")
HEADERS = {"User-Agent": "evelyn-temas/1.0"}
# ---------------------------------------------------------------------


def _reddit():
    itens = []
    for sub in SUBREDDITS:
        try:
            r = requests.get(
                f"https://www.reddit.com/r/{sub}/top.json?t=day&limit=6",
                headers=HEADERS, timeout=15,
            )
            for p in r.json()["data"]["children"]:
                d = p["data"]
                itens.append(f"[r/{sub}] {d['title']} ({d['score']} votos)")
        except Exception:
            continue
    return itens


def _anilist():
    """Animes em alta agora."""
    q = """query { Page(perPage: 10) { media(sort: TRENDING_DESC, type: ANIME) {
           title { romaji english } } } }"""
    try:
        r = requests.post("https://graphql.anilist.co", json={"query": q}, timeout=15)
        midia = r.json()["data"]["Page"]["media"]
        return [f"[AniList em alta] {m['title']['english'] or m['title']['romaji']}"
                for m in midia]
    except Exception:
        return []


def _google_trends():
    try:
        r = requests.get(
            f"https://trends.google.com/trending/rss?geo={PAIS_TRENDS}",
            headers=HEADERS, timeout=15,
        )
        raiz = ET.fromstring(r.content)
        return [f"[Google Trends] {i.findtext('title')}"
                for i in raiz.iter("item")][:10]
    except Exception:
        return []


def buscar_tendencias():
    """Lista bruta do que está em alta agora."""
    return _reddit() + _anilist() + _google_trends()


def _carregar_usados():
    try:
        return json.loads(ARQUIVO_USADOS.read_text(encoding="utf-8"))
    except Exception:
        return []


def _salvar_usados(titulos):
    antigos = _carregar_usados()
    ARQUIVO_USADOS.write_text(
        json.dumps((antigos + titulos)[-100:], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def gerar_ideias(llm=None, n=IDEIAS_POR_DIA):
    """
    llm: função da Evelyn que recebe um texto (prompt) e devolve texto.
         Ex.: llm = lambda prompt: evelyn.responder(prompt)
    Devolve um texto pronto para mandar no Discord.
    """
    tendencias = buscar_tendencias()
    if not tendencias:
        return "Não consegui buscar tendências agora (sem internet ou fontes fora do ar)."

    if llm is None:
        return "Em alta agora:\n" + "\n".join(tendencias[:25])

    usados = _carregar_usados()[-30:]
    foco = f"Foque em: {FOCO}.\n" if FOCO else "Qualquer assunto serve.\n"
    prompt = f"""Você ajuda o canal "Luigi e Evelyn" a achar temas de vídeo.
{foco}Formatos possíveis: NARRAÇÃO (contar/explicar algo) e REAÇÃO (reagir a algo).
Vídeos verticais 9:16 de até 60 segundos.

Tendências de hoje:
{chr(10).join(tendencias)}

Ideias que já sugeri (NÃO repita nem sugira algo muito parecido):
{json.dumps(usados, ensure_ascii=False)}

Das tendências acima, ignore o que não for cultura nerd/geek. Escolha os {n} temas mais
interessantes ou virais, misturando áreas (anime, games, filmes, séries, quadrinhos, tech)
e sem ficar preso a um título só. Evite tragédias e temas sensíveis.
Responda SOMENTE com um JSON, sem texto extra, neste formato:
[{{"titulo": "...", "formato": "narração ou reação", "gancho": "frase dos primeiros 3 segundos", "roteiro": "roteiro curto em 3 a 5 linhas"}}]"""

    resposta = llm(prompt)
    try:
        bruto = re.search(r"\[.*\]", resposta, re.S).group(0)
        ideias = json.loads(bruto)
    except Exception:
        return resposta  # se a IA não devolveu JSON, manda como veio

    _salvar_usados([i["titulo"] for i in ideias])
    linhas = [f"Ideias de vídeo — {datetime.now():%d/%m}"]
    for k, i in enumerate(ideias, 1):
        linhas.append(
            f"\n**{k}. {i['titulo']}** ({i['formato']})\n"
            f"Gancho: {i['gancho']}\n{i['roteiro']}"
        )
    return "\n".join(linhas)


def responder(texto, llm=None):
    """
    Use dentro do on_message da Evelyn. Devolve a resposta se a mensagem
    for um pedido de temas; senão devolve None (e a Evelyn segue normal).
    """
    t = texto.lower()
    if t.startswith("!temas") or ("tema" in t and "vídeo" in t) or "ideia de vídeo" in t:
        return gerar_ideias(llm)
    return None


def agendar_diario(enviar, llm=None, hora="09:00"):
    """
    Todo dia, na hora indicada, chama enviar(texto).
    enviar: função que manda a mensagem (ver exemplo abaixo).
    """
    def loop():
        ultimo_dia = None
        while True:
            agora = datetime.now()
            if agora.strftime("%H:%M") == hora and ultimo_dia != agora.date():
                ultimo_dia = agora.date()
                try:
                    enviar(gerar_ideias(llm))
                except Exception as e:
                    print("evelyn_temas: erro ao enviar:", e)
            time.sleep(20)

    threading.Thread(target=loop, daemon=True).start()


# ----------------------------------------------------------------------
# COMO LIGAR NA EVELYN (no evelyn_discord.py, só 3 pontos):
#
# 1) No topo do arquivo:
#        import evelyn_temas
#
# 2) No começo do seu on_message (antes do resto), depois de ignorar
#    mensagens do próprio bot:
#        resp = evelyn_temas.responder(message.content, llm=SUA_FUNCAO_DE_IA)
#        if resp:
#            await message.channel.send(resp)
#            return
#
# 3) (opcional, aviso automático todo dia) no on_ready:
#        canal = bot.get_channel(ID_DO_CANAL)
#        evelyn_temas.agendar_diario(
#            lambda txt: asyncio.run_coroutine_threadsafe(canal.send(txt), bot.loop),
#            llm=SUA_FUNCAO_DE_IA, hora="09:00")
#
# SUA_FUNCAO_DE_IA é a função que a Evelyn já usa para falar com a IA:
# recebe um texto e devolve o texto da resposta.
# ----------------------------------------------------------------------
