#!/usr/bin/env python3
"""Memória local da Evelyn (SQLite). Não chama IA, não gasta token."""
import sqlite3, sys, json, re, os, pathlib, datetime

HERE = pathlib.Path(__file__).resolve().parent
DB = HERE / "evelyn_memoria.db"
JSON_MEM = HERE / "evelyn_memoria.json"
TIPOS = ("projeto", "decisao", "nota", "memoria")
SEGREDO = re.compile(r"(gsk_|AIza|tvly-|sk-)[A-Za-z0-9_\-]{10,}")

def conn():
    novo = not DB.exists()
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS reg (id INTEGER PRIMARY KEY, "
              "tipo TEXT NOT NULL, texto TEXT NOT NULL, "
              "tags TEXT DEFAULT '', criado TEXT NOT NULL)")
    if novo:
        os.chmod(DB, 0o600)
    return c

def add(tipo, texto, tags=""):
    if tipo not in TIPOS:
        return print("tipo deve ser um destes:", ", ".join(TIPOS))
    if SEGREDO.search(texto):
        return print("recusado: parece uma chave de API. Não guardo segredos.")
    c = conn()
    if c.execute("SELECT 1 FROM reg WHERE texto=?", (texto,)).fetchone():
        return print("já existe um registro igual.")
    c.execute("INSERT INTO reg (tipo,texto,tags,criado) VALUES (?,?,?,?)",
              (tipo, texto, tags, datetime.datetime.now().isoformat(timespec="seconds")))
    c.commit()
    print("guardado.")

def mostrar(linhas):
    for i, t, x, g, d in linhas:
        print(f"#{i} [{t}] {x}" + (f"  ({g})" if g else "") + f"  {d[:10]}")
    if not linhas:
        print("nada encontrado.")

def buscar(termo):
    q = f"%{termo}%"
    mostrar(conn().execute("SELECT id,tipo,texto,tags,criado FROM reg "
                           "WHERE texto LIKE ? OR tags LIKE ? ORDER BY id DESC", (q, q)).fetchall())

def listar(tipo=None):
    sql, args = "SELECT id,tipo,texto,tags,criado FROM reg", ()
    if tipo:
        sql, args = sql + " WHERE tipo=?", (tipo,)
    mostrar(conn().execute(sql + " ORDER BY id DESC", args).fetchall())

def importar():
    if not JSON_MEM.exists():
        return print("sem evelyn_memoria.json.")
    for m in json.loads(JSON_MEM.read_text(encoding="utf-8")).get("mems", []):
        add("memoria", m, "importado")

def apagar(i):
    if input(f"apagar o registro #{i}? (s/n) ").strip().lower() == "s":
        c = conn()
        c.execute("DELETE FROM reg WHERE id=?", (i,))
        c.commit()
        print("apagado.")

def main():
    a = sys.argv[1:]
    tags = ""
    for x in list(a):
        if x.startswith("--tags="):
            tags = x[7:]
            a.remove(x)
    if not a:
        return print("uso: add <tipo> <texto> [--tags=a,b] | buscar <termo> | listar [tipo] | importar | apagar <id>")
    cmd = a[0]
    if cmd == "add" and len(a) >= 3: add(a[1], " ".join(a[2:]), tags)
    elif cmd == "buscar" and len(a) >= 2: buscar(" ".join(a[1:]))
    elif cmd == "listar": listar(a[1] if len(a) > 1 else None)
    elif cmd == "importar": importar()
    elif cmd == "apagar" and len(a) == 2 and a[1].isdigit(): apagar(int(a[1]))
    else: print("comando inválido. Rode sem argumentos para ver o uso.")

if __name__ == "__main__":
    main()
