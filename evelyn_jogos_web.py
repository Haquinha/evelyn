#!/usr/bin/env python3
# Jogos com a Evelyn e a Morgana - versão servidor web (roda no Termux, abre no navegador do celular)
# Jogos: jogo da velha, xadrez e Evelyntris (tetris).
#
# Coloque este arquivo na MESMA pasta do evelyn_termux.py (~/evelyn): ele usa a sua Evelyn
# (persona, memórias, Groq/Gemini). A Morgana é carregada da pasta ~/morgana (ou da pasta
# indicada na variável de ambiente MORGANA_DIR). O servidor em si só usa a biblioteca padrão.
#
# Uso:   python evelyn_jogos_web.py
# Depois abra no navegador do celular:  http://localhost:8080
# Para trocar de IA, use o seletor "Evelyn / Morgana" no topo da página.

import json
import os
import pathlib
import random
import re
import sys
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

PORTA = 8080
LINHAS = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]


# =====================================================================
#  LIGUE AQUI A SUA EVELYN (Gemini/Groq + persona)
# =====================================================================
AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))          # este arquivo precisa ficar na mesma pasta do evelyn_termux.py

try:
    import evelyn_termux as ev         # a sua Evelyn (Groq/Gemini, config, memórias)
    PERSONA = (AQUI / "evelyn_persona.txt").read_text(encoding="utf-8")
    IA_OK = True
except Exception as e:
    IA_OK = False
    print(f"(Não consegui carregar a Evelyn: {e}. Vou usar só as respostas prontas.)")


# =====================================================================
#  LIGUE AQUI A SUA MORGANA (módulos da pasta ~/morgana)
# =====================================================================
MORGANA_DIR = pathlib.Path(os.environ.get("MORGANA_DIR", str(AQUI.parent / "morgana"))).expanduser()
MORGANA_OK = False
try:
    sys.path.append(str(MORGANA_DIR))   # no fim da lista, pra não atrapalhar os módulos da Evelyn
    import config as morgana_config                       # config.py da Morgana
    from conversation import responder as morgana_responder
    from memory import Memoria as MorganaMemoria
    MORGANA_OK = True
except Exception as e:
    print(f"(Não consegui carregar a Morgana em {MORGANA_DIR}: {e}. Ela vai usar só respostas prontas.)")


def regras_jogo(nome):
    return (
        "\n\n---\nSITUAÇÃO ATUAL: você e o Luigi estão jogando no navegador do celular dele (jogo da velha, "
        "xadrez ou Tetris; a mensagem [Jogo] diz qual). Na velha ele é o X e você é o O; no xadrez ele joga de "
        "brancas e você de pretas. Mensagens entre colchetes que começam com [Jogo] são avisos do jogo, "
        "não fala do Luigi: reaja a elas no seu jeito. A resposta será falada em voz alta: "
        "no máximo 1 ou 2 frases curtas, sem markdown, sem listas e sem tags entre colchetes."
    )


REGRAS_JOGO = regras_jogo("Evelyn")
REGRAS_JOGO_MORGANA = regras_jogo("Morgana")
REGRAS_SABA = """
Você está participando de Sabá das Sombras, uma batalha espacial com três bruxas.
Reaja aos acontecimentos do jogo com sua personalidade própria.
Responda em uma ou duas frases curtas, sem markdown.
"""
HISTORICO = []        # últimas mensagens da conversa com a Evelyn (só enquanto o servidor está ligado)
TRAVA = threading.Lock()


def limpa_saida(saida):
    # tira tag entre colchetes no começo (ex.: "[feliz]") e asteriscos de ação/markdown
    saida = re.sub(r"^\s*\[[^\]]+\]\s*", "", saida)
    return saida.replace("*", "").strip()


def evelyn_ia(mensagem, contexto, regras=REGRAS_JOGO):
    """Fala com a sua Evelyn de verdade (persona + memórias + Groq/Gemini)."""
    if not IA_OK:
        return None
    prov = ev.cfg.get("provider", "groq")
    if not (os.environ.get(prov.upper() + "_API_KEY") or ev.cfg.get(prov + "_key")):
        raise RuntimeError(f"sem chave do {prov} (rode o evelyn_termux.py uma vez e cole a chave)")

    if mensagem.startswith("[evento]"):
        usuario = ("[Jogo] " + mensagem[len("[evento]"):].strip() + " (" + contexto + ")"
                   + " Reaja em uma frase curta, no seu jeito.")
    else:
        usuario = f"[Jogo] {contexto}\nLuigi diz: {mensagem}"

    with TRAVA:
        msgs = ([{"role": "system", "content": PERSONA + ev.memory_block() + regras}]
                + HISTORICO[-ev.HIST:] + [{"role": "user", "content": usuario}])
        saida = ev.ask(msgs, max_tokens=150)
        HISTORICO.extend([{"role": "user", "content": usuario},
                          {"role": "assistant", "content": saida}])
        del HISTORICO[:-20]
    return limpa_saida(saida)


def morgana_ia(mensagem, contexto, regras=REGRAS_JOGO_MORGANA):
    """Fala com a sua Morgana de verdade (persona + memória SQLite + provedor dela)."""
    if not MORGANA_OK:
        return None
    # a Morgana é a mesma pessoa em qualquer jogo: troca o nome que o jogo/JS possa ter escrito
    mensagem = mensagem.replace("Evelyn", "Morgana")
    contexto = contexto.replace("Evelyn", "Morgana")

    if mensagem.startswith("[evento]"):
        usuario = ("[Jogo] " + mensagem[len("[evento]"):].strip() + " (" + contexto + ")"
                   + " Reaja em uma frase curta, no seu jeito.")
    else:
        usuario = f"[Jogo] {contexto}\nLuigi diz: {mensagem}"

    with TRAVA:
        cfg = morgana_config.carregar()
        # uma conexão nova por chamada: o sqlite não deixa usar a mesma conexão entre threads
        mem = MorganaMemoria(morgana_config.BASE / "database/morgana.db")
        try:
            resposta, _provedor = morgana_responder(mem, cfg, usuario, regras)
        finally:
            fechar = getattr(mem, "fechar", None) or getattr(mem, "close", None)
            if callable(fechar):
                try:
                    fechar()
                except Exception:
                    pass
    return limpa_saida(resposta)


# ---------------- respostas prontas (plano B) ----------------
RESPOSTAS = [
    (["oi", "olá", "ola", "eae", "e aí"], ["Oi! Tá pronto pra perder? 😏", "Oii! Bora jogar."]),
    (["vou ganhar", "vou te ganhar", "ganhar"], ["Sonha, Luigi 😎", "Hmm, vamos ver..."]),
    (["trapaça", "trapaca", "roubou", "injusto"], ["Eu não trapaceio! ...muito. 😇", "Você que não sabe perder!"]),
    (["boa", "jogou bem", "parabéns", "parabens"], ["Obrigada! Eu sei 💜", "Eu sei que sou boa, mas valeu."]),
    (["te amo", "gosto de você", "gosto de voce"], ["Aaaw 💜 Agora joga, que tá demorando."]),
    (["quem é você", "quem e voce", "seu nome"], ["Eu sou a Evelyn, a IA mais legal do canal! 💜"]),
    (["difícil", "dificil"], ["Quer que eu pegue leve? Nem pensar 😈"]),
    (["rápido", "rapido", "demora", "demorou"], ["Tô pensando... brincadeira, joga logo!"]),
]
PADRAO = [
    "Hmm, interessante... mas joga logo! 😄",
    "Tá tentando me distrair? Não vai funcionar.",
    "Fala o que quiser, mas é minha vez de ganhar.",
    "Hahaha, tá bom. Sua vez!",
]
EVENTOS = {
    "jogador venceu": ["Você ganhou! Não vale, eu deixei... 😤", "Ok, ok, você ganhou. Revanche!"],
    "evelyn venceu": ["Ganhei! Eu sou boa demais 😎", "Fácil demais! Quer tentar de novo?"],
    "empatou": ["Deu velha! Empatou.", "Empate... Quero revanche!"],
    "partida nova": ["Bora! Vai ser divertido. 💜", "Prepara que eu não vou pegar leve 😈"],
    "xeque": ["Xeque! Olha o rei! 😏", "Xeque! Agora o negócio ficou sério."],
    "dama": ["Eita, rolou captura de dama! 😳", "Dama no chão! Isso mudou o jogo."],
}

# respostas prontas da Morgana (gótica, sarcástica, orgulhosa)
RESPOSTAS_MORGANA = [
    (["oi", "olá", "ola", "eae", "e aí"], ["Oi, Luigi. Veio perder de novo?", "Apareceu. Então joga."]),
    (["vou ganhar", "vou te ganhar", "ganhar"], ["Adoro quando você sonha acordado.", "Tenta. Eu espero."]),
    (["trapaça", "trapaca", "roubou", "injusto"], ["Chamar de injusto não vai te salvar.", "Não preciso trapacear pra te vencer."]),
    (["boa", "jogou bem", "parabéns", "parabens"], ["Eu sei. Mas gosto de ouvir.", "Elogio aceito. Continue."]),
    (["te amo", "gosto de você", "gosto de voce"], ["Hm. Eu também, tá? Agora joga.", "Não fica sentimental no meio da partida."]),
    (["quem é você", "quem e voce", "seu nome"], ["Morgana. Você devia saber disso."]),
    (["difícil", "dificil"], ["Eu não pego leve. Nunca."]),
    (["rápido", "rapido", "demora", "demorou"], ["Pensar é pra quem sabe jogar. Tô pensando."]),
]
PADRAO_MORGANA = [
    "Hm. Interessante. Sua vez.",
    "Tá tentando me distrair? Bonitinho.",
    "Fala o que quiser. Eu continuo ganhando.",
    "Ok. Joga logo.",
]
EVENTOS_MORGANA = {
    "jogador venceu": ["Tá, você ganhou. Não se acostuma.", "Hm. Vou querer revanche."],
    "evelyn venceu": ["Ganhei. Já era esperado.", "Fácil. Quer tentar de novo?"],
    "empatou": ["Empate. Que sem graça.", "Empatou. Revanche, agora."],
    "partida nova": ["Vamos. Não espere piedade.", "Pode começar. Eu vou te destruir."],
    "xeque": ["Xeque. Cuidado com esse rei.", "Xeque. Agora vai ficar interessante."],
    "dama": ["Uma dama caiu. Isso dói.", "Dama capturada. Mudou tudo."],
}


def resposta_pronta(mensagem, ia="evelyn"):
    # na Morgana o JS escreve o nome dela nos eventos; aqui volta pra chave "evelyn venceu"
    t = mensagem.lower().replace("morgana", "evelyn")
    morgana = ia == "morgana"
    eventos = EVENTOS_MORGANA if morgana else EVENTOS
    respostas = RESPOSTAS_MORGANA if morgana else RESPOSTAS
    padrao = PADRAO_MORGANA if morgana else PADRAO
    if t.startswith("[evento]"):
        for chave, falas in eventos.items():
            if chave in t:
                return random.choice(falas)
        return random.choice(padrao)
    for palavras, falas in respostas:
        if any(p in t for p in palavras):
            return random.choice(falas)
    return random.choice(padrao)


def ia_responde(mensagem, contexto, ia="evelyn", regras=None):
    try:
        if regras is None:
            regras = REGRAS_JOGO_MORGANA if ia == "morgana" else REGRAS_JOGO
        r = (
            morgana_ia(mensagem, contexto, regras)
            if ia == "morgana"
            else evelyn_ia(mensagem, contexto, regras)
        )
        if r:
            return str(r)
    except Exception as e:
        print(f"(IA {ia} fora do ar: {e}. Usando respostas prontas.)")
    return resposta_pronta(mensagem, ia)


# ---------------- lógica do jogo da velha ----------------
def fecha(t, simbolo):
    """Casa que completa uma linha pra 'simbolo' (ganhar ou bloquear)."""
    for a, b, c in LINHAS:
        linha = [t[a], t[b], t[c]]
        if linha.count(simbolo) == 2 and linha.count("-") == 1:
            return (a, b, c)[linha.index("-")]
    return None


def jogada_evelyn(t, dificuldade):
    livres = [i for i, c in enumerate(t) if c == "-"]
    if not livres:
        return None
    if dificuldade == 1 and random.random() < 0.6:
        return random.choice(livres)
    g = fecha(t, "O")
    if g is not None:
        return g
    b = fecha(t, "X")
    if b is not None:
        return b
    if dificuldade == 3:
        if 4 in livres:
            return 4
        cantos = [i for i in (0, 2, 6, 8) if i in livres]
        if cantos:
            return random.choice(cantos)
    return random.choice(livres)


# ---------------- página (HTML/JS) ----------------
PAGINA = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jogos com a Evelyn</title>
<style>
  :root { --bg:#14101f; --card:#201a33; --roxo:#a78bfa; --texto:#f1ecff; --suave:#8f86ad; }
  body.morgana { --bg:#0b0709; --card:#1a0f14; --roxo:#b3203f; --texto:#e6dfe3; --suave:#9a8b93; }
  body.morgana button { color:#fff; }
  body.morgana button.sec { color:var(--texto); }
  body.morgana .m.eu { background:#2b1520; }
  body.morgana .m.ev { background:#1f0d14; border-color:#6b1a2e; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--texto); font-family:system-ui,sans-serif;
         display:flex; flex-direction:column; min-height:100dvh; padding:12px; gap:12px; }
  h1 { font-size:18px; margin:0; text-align:center; }
  .topo { display:flex; gap:8px; justify-content:center; align-items:center; flex-wrap:wrap; }
  select, button, input { font:inherit; border-radius:10px; border:1px solid #3a2f5c;
         background:var(--card); color:var(--texto); padding:10px 12px; }
  button { background:var(--roxo); color:#14101f; font-weight:600; border:none; }
  button.sec { background:var(--card); color:var(--texto); border:1px solid #3a2f5c; }
  #status { text-align:center; color:var(--suave); min-height:22px; }
  /* jogo da velha */
  #tab { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; width:min(86vw,320px); margin:0 auto; }
  .casa { aspect-ratio:1; font-size:44px; font-weight:700; background:var(--card); color:var(--texto);
          border:1px solid #3a2f5c; border-radius:14px; padding:0; }
  .casa.x { color:#7dd3fc; } .casa.o { color:#f0abfc; }
  .casa.venceu { background:#3b2a6b; }
  /* xadrez */
  #xadrez { display:none; grid-template-columns:repeat(8,1fr); width:min(96vw,420px); margin:0 auto;
            border-radius:8px; overflow:hidden; }
  .q { aspect-ratio:1; border:none; border-radius:0; padding:0; font-size:min(8.6vw,36px); line-height:1;
       background:#c9b8f5; color:#000; position:relative; display:flex; align-items:center; justify-content:center; }
  .q.esc { background:#7a63c2; }
  .q.ult { box-shadow: inset 0 0 0 3px #facc15cc; }
  .q.sel { box-shadow: inset 0 0 0 3px #22d3ee; }
  .q.dest::after { content:''; position:absolute; width:30%; height:30%; border-radius:50%; background:#22d3ee99; }
  .q.xeq { background:#ef4444 !important; }
  .pb { color:#fff; text-shadow:0 0 2px #000,0 0 2px #000,0 0 1px #000; }
  .pp { color:#1b1230; text-shadow:0 0 2px #e5dcff; }
  #promo { display:none; justify-content:center; gap:8px; }
  #promo button { font-size:26px; padding:6px 14px; }
  /* chat */
  #chat { flex:1; display:flex; flex-direction:column; background:var(--card); border-radius:14px;
          padding:10px; min-height:180px; max-height:38dvh; }
  #msgs { flex:1; overflow-y:auto; display:flex; flex-direction:column; gap:6px; }
  .m { padding:8px 12px; border-radius:14px; max-width:85%; line-height:1.3; }
  .m.eu { align-self:flex-end; background:#3a2f5c; }
  .m.ev { align-self:flex-start; background:#2b2150; border:1px solid #4b3a85; }
  form { display:flex; gap:6px; margin-top:8px; }
  form input { flex:1; min-width:0; }
</style>
</head>
<body>
<h1 id="titulo">💜 Jogos com a Evelyn</h1>
<div class="topo">
  <select id="ia">
    <option value="evelyn">💜 Evelyn</option>
    <option value="morgana">🦇 Morgana</option>
  </select>
  <select id="jogo">
    <option value="velha">Jogo da velha</option>
    <option value="xadrez">Xadrez</option>
    <option value="tetris">🧱 Evelyntris</option>
    <option value="saba">🌙 Sabá das Sombras</option>
  </select>
  <select id="dif">
    <option value="1">Fácil</option>
    <option value="2" selected>Médio</option>
    <option value="3">Difícil</option>
  </select>
  <button id="novo">Novo jogo</button>
  <button id="voz" class="sec">🔊 Voz: ligada</button>
</div>
<div id="status"></div>
<div id="tab"></div>
<div id="xadrez"></div>
<div id="promo"></div>
<div id="tetris" style="display:none"></div>
<div id="saba" style="display:none"></div>
<div id="chat">
  <div id="msgs"></div>
  <form id="f">
    <input id="txt" placeholder="Fale com a Evelyn..." autocomplete="off">
    <button type="button" id="mic" class="sec">🎤</button>
    <button type="submit">Enviar</button>
  </form>
</div>

<script>
// ===== MOTOR DE XADREZ (sem DOM) =====
const Xadrez = (function () {
  const P = 1, N = 2, B = 3, R = 4, Q = 5, K = 6;
  const VAL = [0, 100, 320, 330, 500, 900, 0];
  const KN = [[-2,-1],[-2,1],[-1,-2],[-1,2],[1,-2],[1,2],[2,-1],[2,1]];
  const KG = [[-1,-1],[-1,0],[-1,1],[0,-1],[0,1],[1,-1],[1,0],[1,1]];
  const DIAG = [[-1,-1],[-1,1],[1,-1],[1,1]];
  const ORTO = [[-1,0],[1,0],[0,-1],[0,1]];
  const INF = 1e9, MATE = 100000;

  // Tabelas de posição (visão das brancas; índice 0 = a8)
  const PST = [];
  PST[P] = [0,0,0,0,0,0,0,0, 50,50,50,50,50,50,50,50, 10,10,20,30,30,20,10,10, 5,5,10,25,25,10,5,5,
            0,0,0,20,20,0,0,0, 5,-5,-10,0,0,-10,-5,5, 5,10,10,-20,-20,10,10,5, 0,0,0,0,0,0,0,0];
  PST[N] = [-50,-40,-30,-30,-30,-30,-40,-50, -40,-20,0,0,0,0,-20,-40, -30,0,10,15,15,10,0,-30,
            -30,5,15,20,20,15,5,-30, -30,0,15,20,20,15,0,-30, -30,5,10,15,15,10,5,-30,
            -40,-20,0,5,5,0,-20,-40, -50,-40,-30,-30,-30,-30,-40,-50];
  PST[B] = [-20,-10,-10,-10,-10,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,10,10,5,0,-10,
            -10,5,5,10,10,5,5,-10, -10,0,10,10,10,10,0,-10, -10,10,10,10,10,10,10,-10,
            -10,5,0,0,0,0,5,-10, -20,-10,-10,-10,-10,-10,-10,-20];
  PST[K] = [-30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30,
            -30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30,
            -20,-30,-30,-40,-40,-30,-30,-20, -10,-20,-20,-20,-20,-20,-20,-10,
            20,20,0,0,0,0,20,20, 20,30,10,0,0,10,30,20];

  function novoEstado() {
    const b = new Array(64).fill(0);
    const back = [R, N, B, Q, K, B, N, R];
    for (let c = 0; c < 8; c++) { b[c] = -back[c]; b[8 + c] = -P; b[48 + c] = P; b[56 + c] = back[c]; }
    return { b, turn: 1, castle: 15, ep: -1, half: 0, full: 1 };
  }

  function dentro(r, c) { return r >= 0 && r < 8 && c >= 0 && c < 8; }

  function atacada(b, sq, by) {
    const r = sq >> 3, c = sq & 7;
    const pr = r + by;
    if (pr >= 0 && pr < 8) {
      if (c > 0 && b[pr * 8 + c - 1] === by * P) return true;
      if (c < 7 && b[pr * 8 + c + 1] === by * P) return true;
    }
    for (let k = 0; k < 8; k++) {
      let rr = r + KN[k][0], cc = c + KN[k][1];
      if (dentro(rr, cc) && b[rr * 8 + cc] === by * N) return true;
      rr = r + KG[k][0]; cc = c + KG[k][1];
      if (dentro(rr, cc) && b[rr * 8 + cc] === by * K) return true;
    }
    for (let k = 0; k < 4; k++) {
      let rr = r + DIAG[k][0], cc = c + DIAG[k][1];
      while (dentro(rr, cc)) {
        const p = b[rr * 8 + cc];
        if (p) { if (p === by * B || p === by * Q) return true; break; }
        rr += DIAG[k][0]; cc += DIAG[k][1];
      }
      rr = r + ORTO[k][0]; cc = c + ORTO[k][1];
      while (dentro(rr, cc)) {
        const p = b[rr * 8 + cc];
        if (p) { if (p === by * R || p === by * Q) return true; break; }
        rr += ORTO[k][0]; cc += ORTO[k][1];
      }
    }
    return false;
  }

  function emXeque(s, cor) {
    const k = s.b.indexOf(cor * K);
    return k < 0 ? false : atacada(s.b, k, -cor);
  }

  function mv(f, t, p, cap, pr, fl) { return { f, t, p, cap, pr, fl }; }
  function add(out, f, t, p, cap, promo, fl) {
    if (promo) { for (const pr of [Q, R, B, N]) out.push(mv(f, t, p, cap, pr, fl)); }
    else out.push(mv(f, t, p, cap, 0, fl));
  }

  // Lances pseudo-legais (caps = só capturas)
  function gerar(s, caps) {
    const b = s.b, t = s.turn, out = [];
    for (let i = 0; i < 64; i++) {
      const p = b[i];
      if (p === 0 || (p > 0 ? 1 : -1) !== t) continue;
      const tp = p > 0 ? p : -p, r = i >> 3, c = i & 7;
      if (tp === P) {
        const r1 = r - t;
        if (r1 < 0 || r1 > 7) continue;
        const promo = (r1 === 0 || r1 === 7);
        if (!caps && b[r1 * 8 + c] === 0) {
          add(out, i, r1 * 8 + c, P, 0, promo, '');
          if (r === (t === 1 ? 6 : 1) && b[(r1 - t) * 8 + c] === 0) out.push(mv(i, (r1 - t) * 8 + c, P, 0, 0, 'd'));
        }
        for (let dc = -1; dc <= 1; dc += 2) {
          const cc = c + dc;
          if (cc < 0 || cc > 7) continue;
          const to = r1 * 8 + cc, q = b[to];
          if (q !== 0 && (q > 0 ? 1 : -1) === -t) add(out, i, to, P, q > 0 ? q : -q, promo, '');
          else if (q === 0 && to === s.ep) out.push(mv(i, to, P, P, 0, 'e'));
        }
      } else if (tp === N || tp === K) {
        const offs = tp === N ? KN : KG;
        for (let k = 0; k < 8; k++) {
          const rr = r + offs[k][0], cc = c + offs[k][1];
          if (!dentro(rr, cc)) continue;
          const to = rr * 8 + cc, q = b[to];
          if (q === 0) { if (!caps) out.push(mv(i, to, tp, 0, 0, '')); }
          else if ((q > 0 ? 1 : -1) === -t) out.push(mv(i, to, tp, q > 0 ? q : -q, 0, ''));
        }
        if (tp === K && !caps) {
          if (t === 1 && i === 60) {
            if ((s.castle & 1) && b[61] === 0 && b[62] === 0 && b[63] === R &&
                !atacada(b, 60, -1) && !atacada(b, 61, -1) && !atacada(b, 62, -1)) out.push(mv(60, 62, K, 0, 0, 'k'));
            if ((s.castle & 2) && b[59] === 0 && b[58] === 0 && b[57] === 0 && b[56] === R &&
                !atacada(b, 60, -1) && !atacada(b, 59, -1) && !atacada(b, 58, -1)) out.push(mv(60, 58, K, 0, 0, 'q'));
          } else if (t === -1 && i === 4) {
            if ((s.castle & 4) && b[5] === 0 && b[6] === 0 && b[7] === -R &&
                !atacada(b, 4, 1) && !atacada(b, 5, 1) && !atacada(b, 6, 1)) out.push(mv(4, 6, K, 0, 0, 'k'));
            if ((s.castle & 8) && b[3] === 0 && b[2] === 0 && b[1] === 0 && b[0] === -R &&
                !atacada(b, 4, 1) && !atacada(b, 3, 1) && !atacada(b, 2, 1)) out.push(mv(4, 2, K, 0, 0, 'q'));
          }
        }
      } else {
        const dirs = tp === B ? DIAG : tp === R ? ORTO : DIAG.concat(ORTO);
        for (let k = 0; k < dirs.length; k++) {
          let rr = r + dirs[k][0], cc = c + dirs[k][1];
          while (dentro(rr, cc)) {
            const to = rr * 8 + cc, q = b[to];
            if (q === 0) { if (!caps) out.push(mv(i, to, tp, 0, 0, '')); }
            else { if ((q > 0 ? 1 : -1) === -t) out.push(mv(i, to, tp, q > 0 ? q : -q, 0, '')); break; }
            rr += dirs[k][0]; cc += dirs[k][1];
          }
        }
      }
    }
    return out;
  }

  function fazer(s, m) {
    const b = s.b.slice(), t = s.turn;
    b[m.t] = m.pr ? t * m.pr : b[m.f];
    b[m.f] = 0;
    if (m.fl === 'e') b[m.t + (t === 1 ? 8 : -8)] = 0;
    else if (m.fl === 'k') { b[m.t - 1] = b[m.t + 1]; b[m.t + 1] = 0; }
    else if (m.fl === 'q') { b[m.t + 1] = b[m.t - 2]; b[m.t - 2] = 0; }
    let cr = s.castle;
    if (m.p === K) cr &= (t === 1) ? ~3 : ~12;
    if (m.f === 63 || m.t === 63) cr &= ~1;
    if (m.f === 56 || m.t === 56) cr &= ~2;
    if (m.f === 7 || m.t === 7) cr &= ~4;
    if (m.f === 0 || m.t === 0) cr &= ~8;
    return {
      b, turn: -t, castle: cr,
      ep: m.fl === 'd' ? (m.f + m.t) / 2 : -1,
      half: (m.p === P || m.cap) ? 0 : s.half + 1,
      full: s.full + (t === -1 ? 1 : 0)
    };
  }

  function legais(s) {
    const out = [];
    for (const m of gerar(s, false)) if (!emXeque(fazer(s, m), s.turn)) out.push(m);
    return out;
  }

  function perft(s, d) {
    if (d === 0) return 1;
    let n = 0;
    for (const m of legais(s)) n += d === 1 ? 1 : perft(fazer(s, m), d - 1);
    return n;
  }

  // ----- fim de jogo -----
  function materialInsuficiente(b) {
    let menores = 0;
    for (let i = 0; i < 64; i++) {
      const tp = Math.abs(b[i]);
      if (tp === 0 || tp === K) continue;
      if (tp === P || tp === R || tp === Q) return false;
      menores++;
    }
    return menores <= 1;
  }

  function chave(s) { return s.b.join(',') + '|' + s.turn + '|' + s.castle + '|' + s.ep; }

  // chaves = lista das posições já ocorridas (incluindo a atual)
  function estadoFim(s, chaves) {
    const ms = legais(s);
    if (ms.length === 0) return { tipo: emXeque(s, s.turn) ? 'mate' : 'afogamento' };
    if (s.half >= 100) return { tipo: '50' };
    if (materialInsuficiente(s.b)) return { tipo: 'material' };
    if (chaves) {
      const k = chave(s);
      let n = 0;
      for (const x of chaves) if (x === k) n++;
      if (n >= 3) return { tipo: 'repeticao' };
    }
    return null;
  }

  // ----- avaliação e busca -----
  let RUIDO = 0, nos = 0, prazo = 0;

  function avaliar(s) {
    let sc = 0;
    const b = s.b;
    for (let i = 0; i < 64; i++) {
      const p = b[i];
      if (!p) continue;
      const tp = p > 0 ? p : -p;
      const v = VAL[tp] + (PST[tp] ? PST[tp][p > 0 ? i : i ^ 56] : 0);
      sc += p > 0 ? v : -v;
    }
    sc *= s.turn;
    if (RUIDO) sc += (Math.random() - 0.5) * RUIDO;
    return sc;
  }

  function ordenar(ms) {
    for (const m of ms) m.o = (m.cap ? 10 * VAL[m.cap] - VAL[m.p] : 0) + (m.pr ? VAL[m.pr] : 0);
    return ms.sort((a, b) => b.o - a.o);
  }

  function quiesce(s, alfa, beta, qd) {
    const stand = avaliar(s);
    if (stand >= beta) return beta;
    if (stand > alfa) alfa = stand;
    if (qd >= 4) return alfa;
    for (const m of ordenar(gerar(s, true))) {
      const ns = fazer(s, m);
      if (emXeque(ns, s.turn)) continue;
      const sc = -quiesce(ns, -beta, -alfa, qd + 1);
      if (sc >= beta) return beta;
      if (sc > alfa) alfa = sc;
    }
    return alfa;
  }

  function buscar(s, prof, alfa, beta, ply) {
    if ((++nos & 511) === 0 && Date.now() > prazo) throw 'tempo';
    if (s.half >= 100) return 0;
    const ms = legais(s);
    if (ms.length === 0) return emXeque(s, s.turn) ? -MATE + ply : 0;
    if (prof <= 0) return quiesce(s, alfa, beta, 0);
    for (const m of ordenar(ms)) {
      const sc = -buscar(fazer(s, m), prof - 1, -beta, -alfa, ply + 1);
      if (sc >= beta) return beta;
      if (sc > alfa) alfa = sc;
    }
    return alfa;
  }

  // nivel 1 = fraca, 2 = média, 3 = difícil
  function melhorLance(s, nivel) {
    const ms = legais(s);
    if (ms.length === 0) return null;
    const cfg = { 1: [1, 160, 800], 2: [3, 15, 1200], 3: [5, 0, 2500] }[nivel] || [3, 15, 1200];
    const maxProf = cfg[0];
    RUIDO = cfg[1];
    prazo = Date.now() + cfg[2];
    let melhor = ordenar(ms)[0];
    for (let d = 1; d <= maxProf; d++) {
      nos = 0;
      let bm = null, ba = -INF;
      const ord = ordenar(ms.slice());
      const idx = ord.indexOf(melhor);
      if (idx > 0) { ord.splice(idx, 1); ord.unshift(melhor); }
      try {
        for (const m of ord) {
          const sc = -buscar(fazer(s, m), d - 1, -INF, -ba, 1);
          if (bm === null || sc > ba) { ba = sc; bm = m; }
        }
        melhor = bm;
        if (ba > MATE - 100) break;
      } catch (e) {
        if (e !== 'tempo') throw e;
        break;
      }
    }
    RUIDO = 0;
    return melhor;
  }

  // ----- utilidades -----
  const LETRAS = ' PNBRQK';
  function casa(i) { return 'abcdefgh'[i & 7] + (8 - (i >> 3)); }
  function nomeLance(m) { return casa(m.f) + casa(m.t) + (m.pr ? 'qrbn'[[Q, R, B, N].indexOf(m.pr)] : ''); }

  function fen(s) {
    let out = '';
    for (let r = 0; r < 8; r++) {
      let vazio = 0;
      for (let c = 0; c < 8; c++) {
        const p = s.b[r * 8 + c];
        if (!p) { vazio++; continue; }
        if (vazio) { out += vazio; vazio = 0; }
        const l = LETRAS[Math.abs(p)];
        out += p > 0 ? l : l.toLowerCase();
      }
      if (vazio) out += vazio;
      if (r < 7) out += '/';
    }
    const cr = (s.castle & 1 ? 'K' : '') + (s.castle & 2 ? 'Q' : '') + (s.castle & 4 ? 'k' : '') + (s.castle & 8 ? 'q' : '');
    return out + ' ' + (s.turn === 1 ? 'w' : 'b') + ' ' + (cr || '-') + ' ' + (s.ep >= 0 ? casa(s.ep) : '-') + ' ' + s.half + ' ' + s.full;
  }

  function deFEN(f) {
    const [pos, vez, cr, ep, half, full] = f.split(' ');
    const b = new Array(64).fill(0);
    let i = 0;
    for (const ch of pos) {
      if (ch === '/') continue;
      if (/\d/.test(ch)) { i += +ch; continue; }
      const tp = LETRAS.indexOf(ch.toUpperCase());
      b[i++] = ch === ch.toUpperCase() ? tp : -tp;
    }
    let castle = 0;
    if (cr.includes('K')) castle |= 1; if (cr.includes('Q')) castle |= 2;
    if (cr.includes('k')) castle |= 4; if (cr.includes('q')) castle |= 8;
    const epi = ep === '-' ? -1 : (8 - +ep[1]) * 8 + 'abcdefgh'.indexOf(ep[0]);
    return { b, turn: vez === 'w' ? 1 : -1, castle, ep: epi, half: +(half || 0), full: +(full || 1) };
  }

  return { P, N, B, R, Q, K, novoEstado, legais, fazer, emXeque, melhorLance, estadoFim, chave, fen, deFEN, perft, nomeLance, casa };
})();
if (typeof module !== 'undefined') module.exports = Xadrez;

</script>
<script>
const $ = id => document.getElementById(id);
let jogo = 'velha', vozLigada = true, ger = 0;

// ---------- quem está jogando com você: Evelyn ou Morgana ----------
let ia = 'evelyn';
try { if (localStorage.getItem('jogos_ia') === 'morgana') ia = 'morgana'; } catch (e) {}
function nomeIA() { return ia === 'morgana' ? 'Morgana' : 'Evelyn'; }
function aplicarIA() {
  const n = nomeIA();
  document.body.classList.toggle('morgana', ia === 'morgana');
  $('ia').value = ia;
  $('titulo').textContent = (ia === 'morgana' ? '🦇 Jogos com a ' : '💜 Jogos com a ') + n;
  document.title = 'Jogos com a ' + n;
  $('txt').placeholder = 'Fale com a ' + n + '...';
  $('jogo').options[2].textContent = ia === 'morgana' ? '🧱 Morgantris' : '🧱 Evelyntris';
  trocarNomeTetris($('tetris'));
}

// troca o nome nos textos do Evelyntris (escritos "Evelyn" no tetris.js)
function trocarNomeTetris(raiz) {
  const n = nomeIA();
  const jogoNome = ia === 'morgana' ? 'Morgantris' : 'Evelyntris';
  const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
  let no;
  while ((no = w.nextNode())) {
    const novo = no.nodeValue
      .replace(/Evelyntris|Morgantris/g, jogoNome)
      .replace(/Evelyn|Morgana/g, n);
    if (novo !== no.nodeValue) no.nodeValue = novo;
  }
  raiz.querySelectorAll('[placeholder],[title],[aria-label]').forEach(el => {
    ['placeholder', 'title', 'aria-label'].forEach(a => {
      const v = el.getAttribute(a);
      if (!v) return;
      const novo = v.replace(/Evelyntris|Morgantris/g, jogoNome).replace(/Evelyn|Morgana/g, n);
      if (novo !== v) el.setAttribute(a, novo);
    });
  });
}
let obsTetris = null;
function vigiarTetris() {
  if (obsTetris) return;
  obsTetris = new MutationObserver(() => trocarNomeTetris($('tetris')));
  obsTetris.observe($('tetris'), {childList: true, subtree: true, characterData: true});
}

// ---------- comum ----------
function contexto() {
  if (jogo === 'tetris') return tetrisContexto();
  if (jogo === 'saba') return typeof sabaContexto === "function" ? sabaContexto() : "Sabá das Sombras";
  if (jogo === 'velha') return 'Jogo da velha. Tabuleiro (X=jogador, O=' + nomeIA() + ', -=vazio): ' + tab.join('');
  const ult = xHist.slice(-10).join(' ');
  return 'Xadrez. O Luigi joga de brancas e a ' + nomeIA() + ' de pretas. FEN: ' + Xadrez.fen(xs) + (ult ? ' Últimos lances: ' + ult : '');
}
function msg(texto, quem) {
  const d = document.createElement('div');
  d.className = 'm ' + quem; d.textContent = texto;
  $('msgs').appendChild(d); $('msgs').scrollTop = $('msgs').scrollHeight;
}
function falar(texto) {
  if (!vozLigada || !('speechSynthesis' in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(texto.replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu, ''));
  u.lang = 'pt-BR'; u.rate = 1.05; u.pitch = ia === 'morgana' ? 0.85 : 1.15;
  speechSynthesis.speak(u);
}
async function api(rota, corpo) {
  const r = await fetch(rota, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(Object.assign({ia}, corpo))});
  return r.json();
}
async function evelynDiz(mensagem, comentarioJogo = false) {
  try {
    const r = await api('/api/chat', {mensagem, contexto: contexto()});

    if (comentarioJogo && jogo === 'tetris' &&
        typeof tetrisMostrarComentario === 'function') {
      tetrisMostrarComentario(r.resposta);
    } else {
      msg(r.resposta, 'ev');
    }

    falar(r.resposta);
  } catch (e) {
    msg('(' + nomeIA() + ' ficou sem sinal...)', 'ev');
  }
}

// ---------- jogo da velha ----------
const LINHAS = [[0,1,2],[3,4,5],[6,7,8],[0,3,6],[1,4,7],[2,5,8],[0,4,8],[2,4,6]];
let tab = Array(9).fill('-'), acabou = false, vezJogador = true, ocupado = false;

function vencedor(t) {
  for (const [a,b,c] of LINHAS) if (t[a] !== '-' && t[a] === t[b] && t[b] === t[c]) return {quem:t[a], linha:[a,b,c]};
  return null;
}
function render(linhaVenc) {
  const el = $('tab'); el.innerHTML = '';
  tab.forEach((v, i) => {
    const b = document.createElement('button');
    b.className = 'casa' + (v === 'X' ? ' x' : v === 'O' ? ' o' : '') + (linhaVenc && linhaVenc.includes(i) ? ' venceu' : '');
    b.textContent = v === '-' ? '' : v;
    b.onclick = () => clicar(i);
    el.appendChild(b);
  });
}
function novaVelha() {
  tab = Array(9).fill('-'); acabou = false; ocupado = false;
  vezJogador = Math.random() < 0.5;
  render();
  evelynDiz('[evento] Começou uma partida nova de jogo da velha. ' + (vezJogador ? 'O jogador começa.' : 'A ' + nomeIA() + ' começa.'));
  if (vezJogador) $('status').textContent = 'Sua vez!';
  else evelynJoga();
}
function checarFim() {
  const v = vencedor(tab);
  if (v) {
    acabou = true; render(v.linha);
    if (v.quem === 'X') { $('status').textContent = 'Você ganhou! 🎉'; evelynDiz('[evento] O jogador venceu a partida.'); }
    else { $('status').textContent = 'A ' + nomeIA() + ' ganhou 😎'; evelynDiz('[evento] A ' + nomeIA() + ' venceu a partida.'); }
    return true;
  }
  if (!tab.includes('-')) {
    acabou = true; $('status').textContent = 'Deu velha!';
    evelynDiz('[evento] A partida empatou (deu velha).');
    return true;
  }
  return false;
}
function clicar(i) {
  if (acabou || !vezJogador || ocupado || tab[i] !== '-') return;
  tab[i] = 'X'; render();
  if (checarFim()) return;
  vezJogador = false;
  evelynJoga();
}
async function evelynJoga() {
  const g = ger;
  ocupado = true; $('status').textContent = nomeIA() + ' tá pensando...';
  await new Promise(r => setTimeout(r, 600));
  if (g !== ger) return;
  try {
    const r = await api('/api/jogada', {tabuleiro: tab.join(''), dificuldade: +$('dif').value});
    if (g !== ger) return;
    tab[r.pos] = 'O'; render();
  } catch (e) { $('status').textContent = 'Erro ao falar com o servidor.'; ocupado = false; return; }
  ocupado = false;
  if (checarFim()) return;
  vezJogador = true; $('status').textContent = 'Sua vez!';
}

// ---------- xadrez (você = brancas, IA = pretas) ----------
let xs, xSel = -1, xDest = [], xHist = [], xKeys = [], xUlt = null, xAcabou = false, xOcupado = false, xPromo = null;
const GLIFO = {1:'♟', 2:'♞', 3:'♝', 4:'♜', 5:'♛', 6:'♚'};

function novoXadrez() {
  xs = Xadrez.novoEstado(); xSel = -1; xDest = []; xHist = []; xKeys = [Xadrez.chave(xs)];
  xUlt = null; xAcabou = false; xOcupado = false; xPromo = null;
  $('promo').style.display = 'none';
  xRender();
  $('status').textContent = 'Sua vez! Você joga de brancas.';
  evelynDiz('[evento] Começou uma partida nova de xadrez. O jogador joga de brancas e começa.');
}
function xRender() {
  const el = $('xadrez'); el.innerHTML = '';
  const xeq = Xadrez.emXeque(xs, xs.turn) ? xs.b.indexOf(xs.turn * 6) : -1;
  for (let i = 0; i < 64; i++) {
    const r = i >> 3, c = i & 7, p = xs.b[i];
    const b = document.createElement('button');
    b.className = 'q' + ((r + c) % 2 ? ' esc' : '') + (xUlt && (xUlt.f === i || xUlt.t === i) ? ' ult' : '')
      + (i === xSel ? ' sel' : '') + (xDest.some(m => m.t === i) ? ' dest' : '') + (i === xeq ? ' xeq' : '');
    if (p) {
      const s = document.createElement('span');
      s.className = p > 0 ? 'pb' : 'pp';
      s.textContent = GLIFO[Math.abs(p)] + '\uFE0E';
      b.appendChild(s);
    }
    b.onclick = () => xClicar(i);
    el.appendChild(b);
  }
}
function xClicar(i) {
  if (xAcabou || xOcupado || xPromo) return;
  if (xSel >= 0) {
    const mv = xDest.filter(m => m.t === i);
    if (mv.length) {
      if (mv.length > 1) { xPromo = mv; mostrarPromo(); return; }
      xJogar(mv[0]); return;
    }
  }
  if (xs.b[i] > 0) { xSel = i; xDest = Xadrez.legais(xs).filter(m => m.f === i); }
  else { xSel = -1; xDest = []; }
  xRender();
}
function mostrarPromo() {
  const d = $('promo'); d.style.display = 'flex'; d.innerHTML = '';
  for (const t of [5, 4, 3, 2]) {
    const b = document.createElement('button');
    b.className = 'sec'; b.textContent = GLIFO[t] + '\uFE0E';
    b.onclick = () => { const m = xPromo.find(x => x.pr === t); xPromo = null; d.style.display = 'none'; xJogar(m); };
    d.appendChild(b);
  }
}
function xAplicar(m) {
  xHist.push(Xadrez.nomeLance(m));
  xs = Xadrez.fazer(xs, m); xKeys.push(Xadrez.chave(xs));
  xUlt = {f: m.f, t: m.t}; xSel = -1; xDest = [];
  xRender();
}
function xJogar(m) { xAplicar(m); xAposLance(m, 'jogador'); }
function xEvelynJoga() {
  if (xAcabou) return;
  const m = Xadrez.melhorLance(xs, +$('dif').value);
  if (!m) return;
  xAplicar(m); xAposLance(m, 'evelyn');
}
const TEXTO_FIM = {
  afogamento: 'afogamento', '50': 'regra dos 50 lances', material: 'material insuficiente', repeticao: 'repetição de posição'
};
function xAposLance(m, quem) {
  const fim = Xadrez.estadoFim(xs, xKeys);
  const emXeque = Xadrez.emXeque(xs, xs.turn);
  const n = nomeIA();
  const evs = [];
  if (m.cap === 5) evs.push(quem === 'jogador' ? 'A dama da ' + n + ' foi capturada pelo jogador.' : 'A dama do jogador foi capturada pela ' + n + '.');
  if (fim) {
    xAcabou = true; xOcupado = false;
    if (fim.tipo === 'mate') {
      $('status').textContent = quem === 'jogador' ? 'Xeque-mate! Você ganhou! 🎉' : 'Xeque-mate! A ' + n + ' ganhou 😎';
      evs.push('A partida terminou em xeque-mate. ' + (quem === 'jogador' ? 'O jogador venceu a partida.' : 'A ' + n + ' venceu a partida.'));
    } else {
      $('status').textContent = 'Empate (' + TEXTO_FIM[fim.tipo] + ').';
      evs.push('A partida empatou (' + TEXTO_FIM[fim.tipo] + ').');
    }
  } else {
    if (emXeque) evs.push('Xeque! ' + (quem === 'jogador' ? 'O jogador deu xeque na ' + n + '.' : 'A ' + n + ' deu xeque no jogador.'));
    if (quem === 'jogador') {
      xOcupado = true; $('status').textContent = n + ' tá pensando...';
      const g = ger;
      setTimeout(() => { if (g === ger) xEvelynJoga(); }, 150);
    } else {
      xOcupado = false;
      $('status').textContent = 'Sua vez!' + (emXeque ? ' Você está em xeque!' : '');
    }
  }
  if (evs.length) evelynDiz('[evento] ' + evs.join(' '));
}


// ---------- controles ----------
function novoJogo() {
  ger++;
  if (typeof tetrisDesativar === 'function') tetrisDesativar();
  if (typeof sabaDesativar === 'function') sabaDesativar();
  $('msgs').innerHTML = '';
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  $('tab').style.display = jogo === 'velha' ? 'grid' : 'none';
  $('xadrez').style.display = jogo === 'xadrez' ? 'grid' : 'none';
  $('promo').style.display = 'none';
  $('tetris').style.display = jogo === 'tetris' ? 'block' : 'none';
  $('saba').style.display = jogo === 'saba' ? 'block' : 'none';
  if (jogo === 'velha') novaVelha();
  else if (jogo === 'xadrez') novoXadrez();
  else if (jogo === 'tetris') tetrisAtivar();
  else if (jogo === 'saba') sabaAtivar();
}
$('f').onsubmit = async e => {
  e.preventDefault();
  const t = $('txt').value.trim(); if (!t) return;
  $('txt').value = ''; msg(t, 'eu');
  await evelynDiz(t);
};
$('novo').onclick = () => { novoJogo(); };
$('jogo').onchange = () => { jogo = $('jogo').value; novoJogo(); };
// troca de IA no meio da partida: o jogo continua, só muda quem fala e joga com você
$('ia').onchange = () => {
  ia = $('ia').value === 'morgana' ? 'morgana' : 'evelyn';
  try { localStorage.setItem('jogos_ia', ia); } catch (e) {}
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  aplicarIA();
  evelynDiz('[evento] ' + nomeIA() + ' entrou no jogo e agora é ela quem joga e conversa com o Luigi. Cumprimente ele.');
};
$('voz').onclick = () => {
  vozLigada = !vozLigada;
  $('voz').textContent = vozLigada ? '🔊 Voz: ligada' : '🔇 Voz: desligada';
  if (!vozLigada && 'speechSynthesis' in window) speechSynthesis.cancel();
};

// Microfone (reconhecimento de voz do navegador, funciona no Chrome do Android)
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!SR) { $('mic').style.display = 'none'; }
else {
  $('mic').onclick = () => {
    const rec = new SR(); rec.lang = 'pt-BR'; rec.interimResults = false;
    $('mic').textContent = '🔴';
    rec.onresult = ev => { $('txt').value = ev.results[0][0].transcript; $('f').requestSubmit(); };
    rec.onend = () => { $('mic').textContent = '🎤'; };
    rec.onerror = () => { $('mic').textContent = '🎤'; };
    rec.start();
  };
}

aplicarIA();
vigiarTetris();
novoJogo();
</script>
<script src="/tetris.js"></script>
<script src="/saba.js"></script>
</body>
</html>
"""


# ---------------- servidor ----------------
class Handler(BaseHTTPRequestHandler):
    def _enviar(self, codigo, tipo, corpo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._enviar(200, "text/html; charset=utf-8", PAGINA.encode("utf-8"))
        elif self.path == "/tetris.js":
            self._enviar(200, "application/javascript; charset=utf-8", (AQUI / "tetris.js").read_bytes())
        elif self.path == "/saba.js":
            self._enviar(200, "application/javascript; charset=utf-8", (AQUI / "saba.js").read_bytes())
        elif self.path == "/bruxas.png" and (AQUI / "bruxas.png").exists():
            self._enviar(200, "image/png", (AQUI / "bruxas.png").read_bytes())
        else:
            self._enviar(404, "text/plain; charset=utf-8", b"Nao encontrado")

    def do_POST(self):
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
        except Exception:
            self._enviar(400, "application/json", b'{"erro":"json invalido"}')
            return

        if self.path == "/api/jogada":
            t = str(dados.get("tabuleiro", "-" * 9))
            if len(t) != 9 or any(c not in "XO-" for c in t):
                self._enviar(400, "application/json", b'{"erro":"tabuleiro invalido"}')
                return
            pos = jogada_evelyn(list(t), int(dados.get("dificuldade", 2)))
            self._enviar(200, "application/json", json.dumps({"pos": pos}).encode())
        elif self.path == "/api/saba":
            quem = str(dados.get("quem", "evelyn")).lower()
            quem = "morgana" if quem == "morgana" else "evelyn"
            mensagem = str(dados.get("mensagem", ""))[:1000]
            contexto = str(dados.get("contexto", ""))[:1500]
            r = ia_responde(mensagem, contexto, quem, REGRAS_SABA)
            self._enviar(200, "application/json", json.dumps({"resposta": r}).encode("utf-8"))
        elif self.path == "/api/chat":
            ia = "morgana" if dados.get("ia") == "morgana" else "evelyn"
            r = ia_responde(str(dados.get("mensagem", ""))[:1000], str(dados.get("contexto", ""))[:900], ia)
            self._enviar(200, "application/json", json.dumps({"resposta": r}).encode("utf-8"))
        else:
            self._enviar(404, "application/json", b'{"erro":"rota"}')

    def log_message(self, *args):  # silencia o log de cada requisição
        pass


def main():
    servidor = ThreadingHTTPServer(("127.0.0.1", PORTA), Handler)
    print(f"💜 Evelyn e 🦇 Morgana estão prontas! Abra no navegador do celular: http://localhost:{PORTA}")
    print(f"   Evelyn: {'ok' if IA_OK else 'só respostas prontas'} | Morgana: {'ok' if MORGANA_OK else 'só respostas prontas'}")
    print("Pra desligar, aperte Ctrl+C.")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nAté mais!")


if __name__ == "__main__":
    main()
