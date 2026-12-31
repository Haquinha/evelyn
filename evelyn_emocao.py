"""Núcleo emocional da Evelyn: estado persistente e memória emocional.
Tudo é calculado aqui; o modelo só marca acontecimentos com <emo>...</emo>."""
import json
import re
import sqlite3
import time

import evelyn_memory

MAX_CHARS = 620          # limite do bloco enviado ao modelo (~180 tokens)
LIMITE_PASSO = 0.30      # mudança máxima de uma dimensão por mensagem

# dimensão: (valor base, meia-vida em horas)
DIMS = {
    "disposicao": (0.60, 12), "energia": (0.60, 2), "irritacao": (0.20, 8),
    "entusiasmo": (0.40, 2), "curiosidade": (0.55, 6), "afeto": (0.60, 72),
    "confianca": (0.65, 72), "frustracao": (0.10, 12), "tranquilidade": (0.55, 6),
}

EVENTOS = {
    "conflito": {"irritacao": .35, "frustracao": .2, "tranquilidade": -.25,
                 "disposicao": -.15, "confianca": -.08},
    "frustracao": {"frustracao": .35, "irritacao": .15, "energia": -.1, "disposicao": -.1},
    "desanimo": {"energia": -.25, "disposicao": -.2, "entusiasmo": -.2, "afeto": .05},
    "diversao": {"disposicao": .2, "entusiasmo": .2, "energia": .15,
                 "irritacao": -.12, "afeto": .05},
    "conquista": {"entusiasmo": .3, "disposicao": .25, "confianca": .08, "frustracao": -.25},
    "carinho": {"afeto": .15, "disposicao": .15, "confianca": .06, "irritacao": -.15},
    "curiosidade": {"curiosidade": .35, "entusiasmo": .12, "energia": .08},
    "reconciliacao": {"irritacao": -.35, "frustracao": -.3, "tranquilidade": .2,
                      "confianca": .06, "afeto": .08},
}
NEGATIVOS = ("conflito", "frustracao", "desanimo")

NOMES = {
    "disposicao": ("bem-disposta", "desanimada"), "energia": ("elétrica", "sem energia"),
    "irritacao": ("irritada", "sem implicância"), "entusiasmo": ("empolgada", "apática"),
    "curiosidade": ("curiosa", "entediada"), "afeto": ("afetuosa", "distante"),
    "confianca": ("confiante no Luigi", "desconfiada"),
    "frustracao": ("frustrada", "aliviada"), "tranquilidade": ("calma", "inquieta"),
}

TAG = re.compile(r"<emo>(.*?)</emo>", re.I | re.S)
SOBRA = re.compile(r"\s*<\s*/?\s*(e|em|emo\b.*)?$", re.I | re.S)


def _con():
    con = sqlite3.connect(evelyn_memory.DB)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS emo_estado (id INTEGER PRIMARY KEY, dados TEXT, ts REAL)")
    con.execute("""CREATE TABLE IF NOT EXISTS emo_memoria (
        id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, resumo TEXT, contexto TEXT,
        intensidade INTEGER, criado REAL, atualizado REAL, resolvida INTEGER DEFAULT 0)""")
    con.execute("CREATE TABLE IF NOT EXISTS emo_eventos (tipo TEXT, ts REAL)")
    return con


def _estado(con, agora):
    """Estado salvo, já com a passagem do tempo aplicada."""
    linha = con.execute("SELECT dados, ts FROM emo_estado WHERE id=1").fetchone()
    if not linha:
        return {d: b for d, (b, _) in DIMS.items()}
    dados = json.loads(linha["dados"])
    horas = max(0, agora - linha["ts"]) / 3600
    return {d: b + (dados.get(d, b) - b) * 0.5 ** (horas / meia)
            for d, (b, meia) in DIMS.items()}


def _descrever(estado):
    desvios = sorted(((estado[d] - DIMS[d][0], d) for d in DIMS),
                     key=lambda x: abs(x[0]), reverse=True)
    partes = [NOMES[d][0 if v > 0 else 1] + (" (forte)" if abs(v) > .3 else " (leve)")
              for v, d in desvios if abs(v) >= .1]
    return ", ".join(partes[:3]) or "seu normal"


def _influencia(m, agora):
    horas = max(0, agora - m["atualizado"]) / 3600
    peso = m["intensidade"] / 3 * 0.5 ** (horas / 72)
    return peso * (0.2 if m["resolvida"] else 1)


def _palavras(texto):
    return {p for p in re.findall(r"\w+", texto.lower()) if len(p) > 3}


def _lembrancas(con, mensagem, agora):
    alvo = _palavras(mensagem)
    achadas = []
    for m in con.execute("SELECT * FROM emo_memoria"):
        comum = len(alvo & _palavras(m["resumo"] + " " + m["contexto"]))
        peso = _influencia(m, agora)
        pendente = not m["resolvida"] and peso >= .25
        if pendente or comum >= 2:
            achadas.append((peso + comum * .3, m["id"], m))
    achadas.sort(key=lambda x: x[:2], reverse=True)
    return [m for *_, m in achadas[:2]]


def contexto(mensagem):
    """Bloco curto que vai no fim do prompt de sistema."""
    global _ultima
    _ultima = mensagem
    try:
        agora = time.time()
        con = _con()
        try:
            estado = _estado(con, agora)
            linhas = [f"#{m['id']} {'resolvido' if m['resolvida'] else 'em aberto'}: {m['resumo']}"
                      for m in _lembrancas(con, mensagem, agora)]
        finally:
            con.close()
        while True:
            bloco = ("\n\nESTADO AGORA (mostre no jeito de falar, sem anunciar): "
                     + _descrever(estado)
                     + ("\nVOCÊ LEMBRA: " + "; ".join(linhas) if linhas else "")
                     + "\nSó se esta mensagem marcar de verdade, termine com "
                       "<emo>tipo|1-3|resumo curto|nº ou -</emo>. Tipos: " + ",".join(EVENTOS)
                     + ". Zoeira entre vocês é diversao. Nunca cite a etiqueta.")
            if len(bloco) <= MAX_CHARS or not linhas:
                return bloco
            linhas.pop()
    except Exception as e:
        print(f"  [emoção: {e}]")
        return ""


_ultima = ""


def _aplicar(tipo, nivel, resumo, ref):
    agora = time.time()
    con = _con()
    try:
        with con:
            estado = _estado(con, agora)
            repetidos = con.execute("SELECT COUNT(*) FROM emo_eventos WHERE tipo=? AND ts>?",
                                    (tipo, agora - 3600)).fetchone()[0]
            forca = (0.4, 0.7, 1.0)[nivel - 1] / (1 + 0.6 * repetidos)
            if tipo in NEGATIVOS:      # pesa mais com frustração, menos com confiança
                forca *= 1 + estado["frustracao"] * .6 - (estado["confianca"] - .5) * .8
            else:                      # custa mais alegrar quando está irritada
                forca *= 1 - max(0, estado["irritacao"] - DIMS["irritacao"][0]) * .6
            for dim, delta in EVENTOS[tipo].items():
                passo = max(-LIMITE_PASSO, min(LIMITE_PASSO, delta * forca))
                estado[dim] = max(0.0, min(1.0, estado[dim] + passo))
            con.execute("INSERT OR REPLACE INTO emo_estado VALUES (1, ?, ?)",
                        (json.dumps(estado), agora))
            con.execute("INSERT INTO emo_eventos VALUES (?, ?)", (tipo, agora))
            con.execute("DELETE FROM emo_eventos WHERE ts<?", (agora - 86400,))

            if tipo == "reconciliacao":
                if ref:
                    con.execute("UPDATE emo_memoria SET resolvida=1, atualizado=? WHERE id=?",
                                (agora, ref))
                else:
                    con.execute("""UPDATE emo_memoria SET resolvida=1, atualizado=? WHERE id=
                        (SELECT id FROM emo_memoria WHERE resolvida=0 AND tipo IN (?,?,?)
                         ORDER BY atualizado DESC LIMIT 1)""", (agora, *NEGATIVOS))
            elif nivel >= 2 and resumo and not evelyn_memory.SECRET_RE.search(resumo):
                novas = _palavras(resumo)
                for m in con.execute("SELECT * FROM emo_memoria WHERE tipo=? AND resolvida=0",
                                     (tipo,)).fetchall():
                    antigas = _palavras(m["resumo"])
                    if ref == m["id"] or len(novas & antigas) >= .5 * max(1, len(novas | antigas)):
                        con.execute("UPDATE emo_memoria SET resumo=?, intensidade=?, atualizado=? WHERE id=?",
                                    (resumo, max(nivel, m["intensidade"]), agora, m["id"]))
                        break
                else:
                    con.execute("""INSERT INTO emo_memoria
                        (tipo, resumo, contexto, intensidade, criado, atualizado)
                        VALUES (?,?,?,?,?,?)""",
                        (tipo, resumo, _ultima[:160], nivel, agora, agora))
    finally:
        con.close()


def processar(resposta):
    """Retira a etiqueta da resposta e atualiza o estado."""
    marcas = TAG.findall(resposta)
    limpa = SOBRA.sub("", TAG.sub("", resposta)).strip()
    if marcas:
        try:
            campos = [c.strip() for c in marcas[0].split("|")] + [""] * 4
            tipo = campos[0].lower()
            if tipo in EVENTOS:
                nivel = int(campos[1]) if campos[1] in ("1", "2", "3") else 1
                ref = campos[3].lstrip("#")
                _aplicar(tipo, nivel, campos[2][:120], int(ref) if ref.isdigit() else None)
        except Exception as e:
            print(f"  [emoção: {e}]")
    return limpa


def resumo():
    agora = time.time()
    con = _con()
    try:
        estado = _estado(con, agora)
        linhas = ["  agora: " + _descrever(estado)]
        linhas += [f"  {d:<14}{'#' * round(v * 20)}" for d, v in estado.items()]
        for m in con.execute("SELECT * FROM emo_memoria ORDER BY id DESC LIMIT 8"):
            linhas.append(f"  #{m['id']} [{'resolvida' if m['resolvida'] else 'aberta'}] "
                          f"{m['resumo']} (peso {_influencia(m, agora):.2f})")
    finally:
        con.close()
    return "\n".join(linhas)
