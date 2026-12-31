
#!/usr/bin/env python3
"""Sistema de memória SQLite da Evelyn."""

import sqlite3
import json
import re
import os
import shutil
from pathlib import Path
from datetime import datetime

HERE = Path(__file__).resolve().parent
DB = HERE / "evelyn_memoria.db"
JSON_MEM = HERE / "evelyn_memoria.json"
BACKUP = HERE / "evelyn_memoria.json.bak"

MAX_MEMORIES = 500

SECRET_RE = re.compile(
    r"(gsk_|AIza|tvly-|sk-)[A-Za-z0-9_\-]{10,}",
    re.I
)


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def words(text):
    return set(re.findall(r"\w+", text.lower()))


def connect():
    existed = DB.exists()
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    con.execute("PRAGMA journal_mode=WAL")

    con.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL UNIQUE,
            category TEXT DEFAULT 'memoria',
            tags TEXT DEFAULT '',
            pinned INTEGER DEFAULT 0,
            source TEXT DEFAULT 'manual',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS memory_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    con.commit()

    if not existed:
        try:
            os.chmod(DB, 0o600)
        except OSError:
            pass

    return con


def insert(con, text, category="memoria",
           tags="", pinned=False, source="manual"):

    text = str(text).strip()

    if not text or SECRET_RE.search(text):
        return False

    timestamp = now()

    cur = con.execute("""
        INSERT OR IGNORE INTO memories
        (text, category, tags, pinned, source,
         created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        text,
        category,
        tags,
        int(bool(pinned)),
        source,
        timestamp,
        timestamp
    ))

    if cur.rowcount == 0 and pinned:
        con.execute(
            "UPDATE memories SET pinned=1 WHERE text=?",
            (text,)
        )

    return cur.rowcount > 0


def initialize():
    """Cria as tabelas e importa os dados antigos."""

    con = connect()

    try:
        # Preserva os registros do banco antigo.
        tables = {
            r["name"] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        if "reg" in tables:
            rows = con.execute(
                "SELECT tipo, texto, tags FROM reg"
            ).fetchall()

            for row in rows:
                insert(
                    con,
                    row["texto"],
                    row["tipo"] or "memoria",
                    row["tags"] or "",
                    source="legacy_sqlite"
                )

        # Importa o JSON somente uma vez.
        marker = con.execute(
            "SELECT value FROM memory_meta "
            "WHERE key='json_import_done'"
        ).fetchone()

        if not marker and JSON_MEM.exists():

            if not BACKUP.exists():
                shutil.copy2(JSON_MEM, BACKUP)

            data = json.loads(
                JSON_MEM.read_text(encoding="utf-8")
            )

            mems = data.get("mems", [])
            pins = set(data.get("pins", []))

            for item in mems:
                insert(
                    con,
                    item,
                    "memoria",
                    "importado_json",
                    item in pins,
                    "legacy_json"
                )

            con.execute("""
                INSERT OR REPLACE INTO memory_meta
                (key, value)
                VALUES ('json_import_done', ?)
            """, (now(),))

        con.commit()

    finally:
        con.close()


def load_state():
    initialize()

    con = connect()

    try:
        rows = con.execute(
            "SELECT text, pinned FROM memories ORDER BY id"
        ).fetchall()

        return {
            "mems": [r["text"] for r in rows],
            "pins": [
                r["text"] for r in rows if r["pinned"]
            ]
        }

    finally:
        con.close()


def save_state(state):
    """Compatibilidade com ev.mem e ev.save_mem."""

    initialize()

    mems = list(dict.fromkeys(
        str(x).strip()
        for x in state.get("mems", [])
        if str(x).strip()
    ))

    pins = set(state.get("pins", []))

    con = connect()

    try:
        con.execute("BEGIN")

        existing = {
            r["text"]
            for r in con.execute("SELECT text FROM memories")
        }

        for item in mems:
            insert(
                con,
                item,
                pinned=item in pins,
                source="compat"
            )

            con.execute("""
                UPDATE memories
                SET pinned=?, updated_at=?
                WHERE text=?
            """, (
                int(item in pins),
                now(),
                item
            ))

        con.commit()

    except Exception:
        con.rollback()
        raise

    finally:
        con.close()


def add_memory(text, category="memoria", tags=""):
    initialize()

    text = str(text).strip().strip('"').strip()

    if not text or SECRET_RE.search(text):
        return False

    con = connect()

    try:
        total = con.execute(
            "SELECT COUNT(*) FROM memories"
        ).fetchone()[0]

        if total >= MAX_MEMORIES:
            return False

        return insert(
            con,
            text,
            category,
            tags,
            source="manual_or_automatic"
        )

    finally:
        con.commit()
        con.close()



def update_memory(old_text, new_text):
    """Atualização automática com proteção contra alterações perigosas."""
    initialize()

    old_text = str(old_text).strip()
    new_text = str(new_text).strip().strip('"').strip()

    if not old_text or not new_text or old_text == new_text:
        return False

    if SECRET_RE.search(new_text) or len(re.findall(r"\w+", new_text)) > 25:
        return False

    con = connect()

    try:
        row = con.execute(
            "SELECT * FROM memories WHERE text=?",
            (old_text,)
        ).fetchone()

        if not row or row["pinned"]:
            return False

        duplicate = con.execute(
            "SELECT id FROM memories WHERE text=? AND id!=?",
            (new_text, row["id"])
        ).fetchone()

        if duplicate:
            return False

        con.execute(
            """UPDATE memories
               SET text=?, updated_at=?
               WHERE id=?""",
            (new_text, now(), row["id"])
        )

        con.commit()
        return True

    except sqlite3.IntegrityError:
        con.rollback()
        return False

    finally:
        con.close()


def delete_memory(index):
    state = load_state()

    if index < 1 or index > len(state["mems"]):
        return None

    target = state["mems"][index - 1]

    con = connect()

    try:
        con.execute(
            "DELETE FROM memories WHERE text=?",
            (target,)
        )
        con.commit()

    finally:
        con.close()

    return target


def search(query, limit=10):
    """Busca lembranças por palavras e relevância."""

    initialize()

    query_words = words(query)

    if not query_words:
        return []

    con = connect()

    try:
        rows = con.execute(
            "SELECT * FROM memories"
        ).fetchall()

        ranked = []

        for row in rows:
            memory_words = words(
                row["text"] + " " +
                row["tags"] + " " +
                row["category"]
            )

            overlap = query_words & memory_words

            if not overlap:
                continue

            score = len(overlap) / len(memory_words)

            if row["pinned"]:
                score += 0.12

            if score >= 0.15:
                ranked.append((score, dict(row)))

        ranked.sort(
            key=lambda x: (x[0], x[1]["id"]),
            reverse=True
        )

        return [
            item for _, item in ranked[:limit]
        ]

    finally:
        con.close()


def context(query, limit=5):
    state = load_state()
    selected = state["pins"][:3]
    for row in search(query, limit=limit * 2):
        item = row["text"]
        if item not in selected:
            selected.append(item)
        if len(selected) >= limit:
            break
    if not selected:
        return ""
    return "\n\nMEMÓRIAS RELEVANTES:\n" + "\n".join(f"- {x}" for x in selected)


def stats():
    initialize()

    con = connect()

    try:
        return {
            "total": con.execute(
                "SELECT COUNT(*) FROM memories"
            ).fetchone()[0],

            "pinned": con.execute(
                "SELECT COUNT(*) FROM memories WHERE pinned=1"
            ).fetchone()[0]
        }

    finally:
        con.close()


# Inicialização segura.
initialize()
