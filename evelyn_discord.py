
import asyncio
import json
import os
import pathlib
import platform
import re
import sys
from datetime import datetime

import discord
import evelyn_termux as ev
import evelyn_temas
import chess
from jogos.evelyn_xadrez import Xadrez

HERE = pathlib.Path(__file__).parent
TOKEN_FILE = pathlib.Path.home() / ".evelyn_discord_token"
PERSONA_FILE = HERE / "evelyn_persona.txt"

AUTHORIZED_USER = 1374787104013422612
TOKEN = TOKEN_FILE.read_text(encoding="utf-8").strip()
PERSONA = PERSONA_FILE.read_text(encoding="utf-8")

if not TOKEN:
    raise ValueError("Token do Discord vazio.")

intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)


histories = {}
api_lock = asyncio.Lock()
xadrez_partidas = {}

MAX_ROUNDS = 8
MAX_ACTIONS = 8
CONFIRM_TIMEOUT = 90


async def send_text(channel, text):
    text = str(text).strip() or "(sem resposta)"

    for i in range(0, len(text), 1900):
        await channel.send(text[i:i + 1900])


def describe_action(a):
    action = a.get("action")

    if action == "run":
        return f"Executar comando:\n`{a.get('cmd', '')}`"

    if action == "write":
        content = str(a.get("content", ""))
        return (
            f"Escrever arquivo: `{a.get('path')}`\n"
            f"Conteúdo: {len(content.splitlines())} linhas"
        )

    if action == "register_tool":
        return f"Registrar ferramenta: `{a.get('name')}`"

    if action == "use_tool":
        return (
            f"Executar ferramenta: `{a.get('name')}`\n"
            f"Argumentos: `{a.get('args', [])}`"
        )

    if action == "create_objective":
        return f"Criar objetivo: {a.get('nome')}"

    if action == "update_objective":
        return f"Atualizar objetivo: {a}"

    if action == "search":
        return f"Pesquisar: {a.get('query')}"

    if action == "fetch":
        return f"Abrir página: {a.get('url')}"

    return f"Ação: {action}"


class ApprovalView(discord.ui.View):
    def __init__(self, authorized_user):
        super().__init__(timeout=CONFIRM_TIMEOUT)
        self.authorized_user = authorized_user
        self.decision = None
        self.message = None

    async def interaction_check(self, interaction):
        if interaction.user.id != self.authorized_user:
            await interaction.response.send_message(
                "Somente a pessoa autorizada pode decidir.",
                ephemeral=True
            )
            return False

        return True

    async def finish(self, interaction, decision):
        self.decision = decision

        for item in self.children:
            item.disabled = True

        label = "Ação aprovada." if decision else "Ação recusada."

        await interaction.response.edit_message(
            content=label,
            view=self
        )
        self.stop()

    @discord.ui.button(
        label="Aprovar",
        style=discord.ButtonStyle.success
    )
    async def approve(self, interaction, button):
        await self.finish(interaction, True)

    @discord.ui.button(
        label="Recusar",
        style=discord.ButtonStyle.danger
    )
    async def refuse(self, interaction, button):
        await self.finish(interaction, False)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True

        if self.message:
            try:
                await self.message.edit(
                    content="Confirmação expirou. Ação não executada.",
                    view=self
                )
            except discord.HTTPException:
                pass


async def request_approval(channel, action):
    view = ApprovalView(AUTHORIZED_USER)

    message = await channel.send(
        "**Evelyn precisa da sua autorização.**\n\n"
        + describe_action(action),
        view=view
    )

    view.message = message

    timed_out = await view.wait()

    if timed_out or view.decision is not True:
        return False

    return True


async def discord_info():
    """Consulta informações dos servidores acessíveis à Evelyn."""
    result = []

    for guild in client.guilds:
        data = {
            "servidor": guild.name,
            "id": guild.id,
            "membros": guild.member_count,
            "categorias": [],
            "canais_texto": [],
            "canais_voz": [],
            "cargos": []
        }

        for category in guild.categories:
            data["categorias"].append(category.name)

        for channel in guild.text_channels:
            permissions = channel.permissions_for(guild.me)

            if permissions.view_channel:
                data["canais_texto"].append(channel.name)

        for channel in guild.voice_channels:
            permissions = channel.permissions_for(guild.me)

            if permissions.view_channel:
                data["canais_voz"].append(channel.name)

        for role in guild.roles:
            if role.name != "@everyone":
                data["cargos"].append(role.name)

        result.append(data)

    return json.dumps(result, ensure_ascii=False, indent=2)


async def show_discord_history(message, target=""):
    guild = message.guild

    if guild is None:
        await message.reply("Use esse comando dentro de um servidor.")
        return

    channel = None
    target = target.strip()

    if not target:
        if isinstance(message.channel, discord.TextChannel):
            channel = message.channel
    else:
        if target.startswith("<#") and target.endswith(">"):
            try:
                channel = guild.get_channel(int(target[2:-1]))
            except ValueError:
                pass
        else:
            name = target.removeprefix("#").lower()
            channel = discord.utils.get(
                guild.text_channels,
                name=name
            )

    if not isinstance(channel, discord.TextChannel):
        await message.reply("Não encontrei esse canal de texto.")
        return

    permissions = channel.permissions_for(guild.me)

    if not permissions.view_channel or not permissions.read_message_history:
        await message.reply("Não tenho permissão para ler o histórico desse canal.")
        return

    try:
        messages = [
            item async for item in channel.history(limit=20)
        ]
    except discord.Forbidden:
        await message.reply("O Discord não permitiu acessar esse histórico.")
        return

    if not messages:
        await message.reply("Esse canal não tem mensagens recentes.")
        return

    lines = [f"Histórico recente de #{channel.name} (até 20 mensagens):"]

    for item in reversed(messages):
        date = item.created_at.strftime("%d/%m %H:%M")
        content = item.content.strip() or "[sem texto]"
        content = content.replace("@everyone", "@ everyone")
        content = content.replace("@here", "@ here")

        if item.attachments:
            content += " [anexo]"

        lines.append(f"[{date}] {item.author.display_name}: {content}")

    await send_text(message.channel, "\n".join(lines))


async def execute_discord_action(action):
    if action.get("action") == "discord_info":
        return await discord_info()

    return await asyncio.to_thread(ev.do_action, action)


async def ask_evelyn(messages, json_mode=False, max_tokens=700):
    async with api_lock:
        return await asyncio.to_thread(
            ev.ask,
            messages,
            json_mode,
            max_tokens
        )


async def run_discord_agent(channel, task):
    os.makedirs(ev.ST["work"], exist_ok=True)

    try:
        listing = ", ".join(
            sorted(os.listdir(ev.ST["work"]))[:30]
        ) or "(vazia)"
    except Exception:
        listing = "?"

    context = (
        f"Tarefa: {task}\n\n"
        f"Ambiente: Termux no Android ({platform.machine()})\n"
        f"Python: {sys.version.split()[0]}\n"
        f"Pasta de trabalho: {ev.ST['work']}\n"
        f"Arquivos: {listing}"
    )

    system = (
        (PERSONA + "\n\n---\n\n" if ev.AGENT_PERSONA else "")
        + ev.AGENT_SYS
        + """

FERRAMENTA EXCLUSIVA DO DISCORD:

Você possui uma ferramenta de consulta chamada discord_info.

Para consultar servidores, categorias, canais de texto,
canais de voz, cargos e quantidade de membros, use:

{"action": "discord_info"}

Use essa ferramenta sempre que o usuário perguntar sobre
informações reais do Discord.

A ferramenta é somente leitura. Não invente informações
sobre servidores ou canais. Aguarde o resultado real antes
de responder.
"""
    )

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": context}
    ]

    somente_leitura = bool(re.search(
        r"não altere|nao altere|não modifique|nao modifique|"
        r"apenas diagnóstico|apenas diagnostico|"
        r"somente diagnóstico|somente diagnostico|sem alterar",
        task.lower()
    ))

    codigo = any(x in task.lower() for x in (
        "criar", "programar", "código", "script",
        "implementar", "escrever", "editar arquivo", "desenvolver"
    ))

    limites = {
        "groq": (1400, 900),
        "gemini": (2200, 1400)
    }

    provider = ev.cfg.get("provider", "groq")
    limit_code, limit_normal = limites.get(
        provider, limites["groq"]
    )
    limit = limit_code if codigo else limit_normal

    total = 0

    for rodada in range(1, MAX_ROUNDS + 1):
        await send_text(
            channel,
            f"**Evelyn · raciocínio {rodada}/{MAX_ROUNDS}**"
        )

        try:
            raw = await ask_evelyn(
                ev.compact(messages),
                json_mode=True,
                max_tokens=limit
            )

            match = re.search(r"\{.*\}", raw, re.S)

            if not match:
                await send_text(
                    channel,
                    "Não consegui interpretar minha decisão."
                )
                return

            plan = json.loads(match.group(0))

        except Exception as error:
            await send_text(
                channel,
                f"Erro ao pensar: {type(error).__name__}: {error}"
            )
            return

        messages.append({
            "role": "assistant",
            "content": raw
        })

        say = str(plan.get("say", "")).strip()

        if say:
            await send_text(channel, f"**Evelyn:** {say}")

        actions = plan.get("actions") or (
            [plan] if plan.get("action") else []
        )

        actions = [
            a for a in actions if isinstance(a, dict)
        ]

        if not actions:
            return

        action_data = actions[0]
        action = action_data.get("action")

        if action == "done":
            final = str(action_data.get("say", "")).strip()

            if final:
                await send_text(channel, f"**Evelyn:** {final}")

            return

        if total >= MAX_ACTIONS:
            await send_text(channel, "Limite de ações atingido.")
            return

        mutating = action in (
            "write", "register_tool", "use_tool",
            "create_objective", "update_objective"
        ) or (
            action == "run"
            and not ev.safe_read_command(
                str(action_data.get("cmd", ""))
            )
        )

        if somente_leitura and mutating:
            result = (
                "AÇÃO BLOQUEADA: o usuário pediu somente análise."
            )

        else:
            needs_confirm = (
                ev.is_risky(action_data)
                or action not in ("read", "ls", "tools", "run", "discord_info")
                or (
                    action == "run"
                    and not ev.safe_read_command(
                        str(action_data.get("cmd", ""))
                    )
                )
            )

            if needs_confirm:
                approved = await request_approval(
                    channel,
                    action_data
                )

                if not approved:
                    result = (
                        "AÇÃO NÃO EXECUTADA: recusada ou "
                        "confirmação expirada."
                    )
                else:
                    result = await execute_discord_action(action_data)
            else:
                result = await execute_discord_action(action_data)

        total += 1

        await send_text(
            channel,
            f"**Resultado da ação {total}:**\n"
            f"```text\n{ev.clip(str(result), 1200)}\n```"
        )

        messages.append({
            "role": "user",
            "content": (
                f"RESULTADO REAL DA AÇÃO {total}:\n"
                f"{ev.clip(str(result), 1200)}\n\n"
                "Analise o resultado antes de escolher outra ação. "
                "Não afirme que algo foi feito se não foi executado."
            )
        })

    await send_text(channel, "Limite de rodadas atingido.")


async def evelyn_jogar_xadrez(channel, game):
    legais = game.movimentos_legais()

    if not legais:
        await send_text(channel, "A partida terminou. Não tenho mais movimentos.")
        return

    mensagens = [
        {
            "role": "system",
            "content": PERSONA + """
Você está jogando xadrez como uma jogadora real.
Analise a posição e escolha seu próprio movimento.
Escolha SOMENTE um movimento da lista de movimentos legais.
Responda em JSON: {"move": "e7e5", "reason": "explicação curta"}.
"""
        },
        {
            "role": "user",
            "content": (
                f"Tabuleiro:\n{game.tabuleiro()}\n"
                f"FEN: {game.fen()}\n"
                f"Movimentos legais: {', '.join(legais)}"
            )
        }
    ]

    try:
        raw = await ask_evelyn(
            mensagens,
            json_mode=True,
            max_tokens=200
        )

        match = re.search(r"\{.*\}", str(raw), re.S)
        if not match:
            raise ValueError("Resposta sem JSON válido.")

        escolha = json.loads(match.group(0))
        movimento = str(escolha.get("move", "")).lower()

        if movimento not in legais:
            raise ValueError("Evelyn escolheu um movimento ilegal.")

        motivo = str(escolha.get("reason", "")).strip()
        game.jogar(movimento)

        await send_text(
            channel,
            f"**Evelyn jogou {movimento}.**\n"
            f"{motivo}\n\n"
            f"```\n{game.tabuleiro()}\n```\n"
            f"{game.estado()}"
        )

    except Exception as error:
        print("Erro no xadrez da Evelyn:", error)
        await send_text(
            channel,
            "Não consegui decidir um movimento válido. A posição continua igual."
        )



TEMAS_DIARIO_HORA = "09:00"  # troque por None para desligar o aviso diário
temas_iniciado = False


def llm_temas(prompt):
    return ev.ask(
        [
            {
                "role": "system",
                "content": "Você responde exatamente no formato pedido, sem texto extra."
            },
            {"role": "user", "content": prompt}
        ],
        False,
        1800
    )


async def gerar_temas(destino):
    await send_text(destino, "Buscando o que está em alta...")

    try:
        async with api_lock:
            texto = await asyncio.to_thread(
                evelyn_temas.gerar_ideias,
                llm_temas
            )

        await send_text(destino, texto)

    except Exception as error:
        print("Erro nos temas:", error)
        await send_text(destino, "Não consegui buscar os temas agora.")


async def temas_diarios():
    await client.wait_until_ready()
    ultimo_dia = None

    while not client.is_closed():
        agora = datetime.now()

        if agora.strftime("%H:%M") == TEMAS_DIARIO_HORA and ultimo_dia != agora.date():
            ultimo_dia = agora.date()

            try:
                usuario = await client.fetch_user(AUTHORIZED_USER)
                await gerar_temas(usuario)
            except Exception as error:
                print("Erro no aviso diário de temas:", error)

        await asyncio.sleep(20)


@client.event
async def on_ready():
    global temas_iniciado
    if TEMAS_DIARIO_HORA and not temas_iniciado:
        temas_iniciado = True
        asyncio.create_task(temas_diarios())
    print(f"Evelyn conectada como {client.user}")
    print("Conversa e agente Discord disponíveis.")


@client.event
async def on_message(message):
    if message.author.bot:
        return

    if message.author.id != AUTHORIZED_USER:
        return

    content = message.content.strip()

    if content.lower() in ("!groq", "!gemini"):
        ev.cfg["provider"] = content.lower()[1:]
        await message.reply(
            f"Agora estou usando **{ev.cfg['provider'].upper()}**."
        )
        return

    if content.lower().startswith("!historico"):
        target = content[len("!historico"):].strip()

        if target.lower() in ("limpar", "clear"):
            histories.pop(message.channel.id, None)
            await message.reply("Histórico desta conversa limpo! 🧹")
            return

        await show_discord_history(message, target)
        return

    if content.lower().startswith("!temas"):
        await gerar_temas(message.channel)
        return

    if content.startswith("!tarefa"):
        task = content[len("!tarefa"):].strip()

        if not task:
            await message.reply(
                "Use assim: `!tarefa analise meu workspace`"
            )
            return

        await run_discord_agent(message.channel, task)
        return


    image_notes = []

    for attachment in message.attachments[:3]:
        mime = (attachment.content_type or "").lower().split(";")[0]

        if not mime:
            ext = pathlib.Path(attachment.filename).suffix.lower()
            mime = {
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp"
            }.get(ext, "")

        if not mime.startswith("image/"):
            continue

        if mime not in ("image/png", "image/jpeg", "image/webp"):
            continue

        if attachment.size > 10 * 1024 * 1024:
            image_notes.append("[Imagem ignorada: arquivo maior que 10 MB.]")
            continue

        try:
            image_bytes = await attachment.read()
            async with api_lock:
                description = await asyncio.to_thread(
                    ev.ask_gemini_image,
                    content or "Descreva esta imagem com detalhes úteis.",
                    image_bytes,
                    mime,
                    500
                )
            image_notes.append(description)
        except Exception as error:
            print("Erro ao analisar imagem:", error)
            image_notes.append("[Não consegui analisar uma das imagens.]")

    if not content and not image_notes:
        return

    user_content = content or "O que você consegue observar nesta imagem?"

    if image_notes:
        user_content += "\n\n[Análise visual feita pelo Gemini:\n"
        user_content += "\n\n".join(image_notes)
        user_content += "\n]"

    channel_id = message.channel.id
    history = histories.setdefault(channel_id, [])

    memory = ev.memory_block()

    system = PERSONA

    if memory:
        system += "\n\nMemória atual:\n" + memory

    messages = [
        {"role": "system", "content": system},
        *history,
        {"role": "user", "content": user_content}
    ]

    try:
        async with message.channel.typing():
            answer = await ask_evelyn(
                messages,
                json_mode=False,
                max_tokens=700
            )

        answer = str(answer).strip()

        if not answer:
            answer = "Não consegui formular uma resposta."

        history.append({
            "role": "user",
            "content": user_content
        })
        history.append({
            "role": "assistant",
            "content": answer
        })

        histories[channel_id] = history[-12:]

        await send_text(message.channel, answer)


    except Exception as error:
        print("Erro:", error)
        await message.reply(
            "Tive um problema ao processar sua mensagem."
        )


client.run(TOKEN)

