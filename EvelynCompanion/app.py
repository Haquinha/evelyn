
from flask import Flask, render_template_string, request, jsonify
import sys
import time
from pathlib import Path

# Importa o cérebro original da Evelyn
sys.path.insert(0, str(Path.home() / "evelyn"))
import evelyn_termux as ev

BASE = Path.home() / "evelyn"
persona = (BASE / "evelyn_persona.txt").read_text(encoding="utf-8")
history = []
last_user_activity = time.time()
last_autonomy_check = time.time()
AUTONOMY_INTERVAL = 60

app = Flask(__name__)

HTML = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta charset="UTF-8">
<title>Evelyn Companion</title>

<style>
* { box-sizing: border-box; }

body {
    margin: 0;
    background: #100d16;
    color: #eee;
    font-family: sans-serif;
}

header {
    background: #1b1425;
    padding: 18px;
    display: flex;
    align-items: center;
    gap: 12px;
    border-bottom: 1px solid #49305f;
}

.avatar {
    width: 48px;
    height: 48px;
    border-radius: 50%;
    overflow: hidden;
    background: #38234e;
    flex-shrink: 0;
}

.avatar img {
    width: 100%;
    height: 100%;
    object-fit: cover;
}

.status { color: #b58bd6; font-size: 12px; }

#messages {
    padding: 15px;
    height: calc(100dvh - 145px);
    overflow-y: auto;
}

.msg {
    padding: 12px 15px;
    border-radius: 14px;
    margin-bottom: 12px;
    max-width: 85%;
    line-height: 1.4;
}

.evelyn {
    background: #281b36;
    border: 1px solid #49305f;
}

.user {
    background: #49305f;
    margin-left: auto;
}

footer {
    position: fixed;
    bottom: 0;
    width: 100%;
    display: flex;
    padding: 12px;
    gap: 8px;
    background: #1b1425;
}

input {
    flex: 1;
    min-width: 0;
    padding: 13px;
    border: 1px solid #49305f;
    border-radius: 20px;
    background: #100d16;
    color: white;
}

button {
    border: 0;
    border-radius: 20px;
    background: #75469a;
    color: white;
    padding: 0 20px;
}
</style>
</head>

<body>

<header>
    <div class="avatar"><img src="/static/evelyn.jpg" alt="Evelyn"></div>
    <div>
        <strong>Evelyn</strong><br>
        <span class="status">Sua companhia digital</span>
    </div>
</header>

<div id="messages">
    <div class="msg evelyn">
        E aí, mortal. Finalmente resolveu me tirar dessa tela pequena? KKKKK.
        O que tá fazendo?
    </div>
</div>

<footer>
    <input id="message" placeholder="Converse com Evelyn...">
    <button onclick="send()">Enviar</button>
</footer>

<script>
async function send() {
    const input = document.getElementById("message");
    const text = input.value.trim();

    if (!text) return;

    const box = document.getElementById("messages");

    box.innerHTML += `<div class="msg user"></div>`;
    box.lastElementChild.textContent = text;
    input.value = "";

    const response = await fetch("/chat", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({message: text})
    });

    const data = await response.json();

    const msg = document.createElement("div");
    msg.className = "msg evelyn";
    msg.textContent = data.reply;
    box.appendChild(msg);

    box.scrollTop = box.scrollHeight;
}

async function checkInitiative() {
    if (document.visibilityState !== "visible") return;

    try {
        const response = await fetch("/initiative");
        const data = await response.json();

        if (data.reply) {
            const box = document.getElementById("messages");
            const msg = document.createElement("div");
            msg.className = "msg evelyn";
            msg.textContent = data.reply;
            box.appendChild(msg);
            box.scrollTop = box.scrollHeight;
        }
    } catch (e) {}
}

setInterval(checkInitiative, 60000);

document.getElementById("message").addEventListener("keydown", e => {
    if (e.key === "Enter") send();
});
</script>

</body>
</html>
"""

@app.route("/")
def home():
    return render_template_string(HTML)

@app.route("/chat", methods=["POST"])
def chat():
    global history, last_user_activity

    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()

    if not message:
        return jsonify({"reply": "Vai mandar mensagem vazia mesmo, mortal?"})

    last_user_activity = time.time()

    try:
        messages = [
            {"role": "system", "content": persona + ev.memory_block()}
        ] + history[-4:] + [
            {"role": "user", "content": message}
        ]

        reply = ev.ask(messages, max_tokens=250)

        history.extend([
            {"role": "user", "content": message},
            {"role": "assistant", "content": reply}
        ])

        return jsonify({"reply": reply})

    except Exception as e:
        print("Erro na Evelyn Companion:", repr(e))
        return jsonify({
            "reply": "Deu algum problema aqui, mortal. Tenta de novo daqui a pouco."
        }), 500


@app.route("/initiative")
def initiative():
    global last_autonomy_check

    now = time.time()

    if now - last_user_activity < AUTONOMY_INTERVAL:
        return jsonify({"reply": ""})

    if now - last_autonomy_check < AUTONOMY_INTERVAL:
        return jsonify({"reply": ""})

    last_autonomy_check = now

    prompt = (
        "Você está acompanhando Luigi na Evelyn Companion. "
        "Já faz um tempo que ele não conversa com você. "
        "Decida se existe algo genuinamente interessante para dizer agora. "
        "Pode puxar assunto, comentar algo da conversa anterior ou fazer "
        "uma observação espontânea no seu jeito habitual. "
        "Não invente acontecimentos nem finja saber o que ele está fazendo. "
        "Não fale apenas para preencher silêncio. "
        "Se não tiver nada interessante, responda exatamente [SILENCIO]."
    )

    try:
        messages = [
            {"role": "system", "content": persona + ev.memory_block()}
        ] + history[-4:] + [
            {"role": "user", "content": prompt}
        ]

        reply = ev.ask(messages, max_tokens=120).strip()

        if not reply or "[SILENCIO]" in reply.upper():
            return jsonify({"reply": ""})

        history.append({"role": "assistant", "content": reply})
        return jsonify({"reply": reply})

    except Exception as e:
        print("Erro na iniciativa:", repr(e))
        return jsonify({"reply": ""})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

