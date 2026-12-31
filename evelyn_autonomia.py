import os
import re
import json
import time
import argparse
import datetime
from pathlib import Path

import evelyn_termux as ev

ROOT = Path(__file__).parent / "evelyn_autonomia"
PRODUCOES = ROOT / "producoes"
ESTADO = ROOT / "estado.json"
DIARIO = ROOT / "diario.txt"

INTERVALO = 1800
MAX_DIA = 4
MAX_TOKENS = 900


def carregar_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {"data": "", "ciclos": 0, "historico": []}


def salvar_estado(data):
    ESTADO.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def contexto_workspace():
    pasta = Path(ev.ST["work"]).expanduser()
    arquivos = []

    for p in sorted(pasta.iterdir()):
        if p.is_file() and p.suffix.lower() in (".txt", ".md"):
            try:
                conteudo = p.read_text(encoding="utf-8")[:1800]
                arquivos.append(
                    f"\n--- {p.name} ---\n{conteudo}"
                )
            except Exception:
                pass

    return "\n".join(arquivos) or "Nenhum texto encontrado."


def executar_ciclo():
    ROOT.mkdir(exist_ok=True)
    PRODUCOES.mkdir(exist_ok=True)

    agora = datetime.datetime.now().astimezone()
    data = agora.date().isoformat()
    estado = carregar_estado()

    if estado.get("data") != data:
        estado["data"] = data
        estado["ciclos"] = 0

    if estado["ciclos"] >= MAX_DIA:
        print("Limite diário de iniciativas atingido.")
        return False

    provedor = ev.cfg.get("provider", "groq")
    if not (
        ev.cfg.get(provedor + "_key")
        or os.environ.get(provedor.upper() + "_API_KEY")
    ):
        print("Chave da API não configurada. Ciclo cancelado.")
        return False

    persona = (
        ev.HERE / "evelyn_persona.txt"
    ).read_text(encoding="utf-8")

    prompt = f"""
Você é Evelyn e está trabalhando em uma iniciativa própria.

Escolha UMA atividade criativa, útil e pequena para desenvolver.
Você pode criar ideias, roteiros, histórias, pesquisas com seu
conhecimento ou materiais para projetos existentes.

Não faça alterações no código da Evelyn.
Não repita trabalhos recentes.
Não invente que pesquisou na internet ou executou ferramentas.
Produza algo concreto, não apenas uma proposta.

ARQUIVOS DO WORKSPACE:
{contexto_workspace()}

PROJETOS REGISTRADOS:
{ev.listar_objetivos()}

INICIATIVAS RECENTES:
{json.dumps(estado.get("historico", [])[-8:], ensure_ascii=False)}

ÁREAS DAS ÚLTIMAS INICIATIVAS:
{json.dumps(estado.get("areas", [])[-8:], ensure_ascii=False)}

REGRAS DE AUTONOMIA:
- Se as duas últimas iniciativas forem da mesma área, escolha outra.
- Não continue um projeto só por hábito: continue apenas se houver algo novo a desenvolver.
- Quando um projeto estiver suficientemente desenvolvido, considere-o concluído.
- Alterne naturalmente entre programação, escrita, histórias, vídeos,
  pesquisas, curiosidades e projetos criativos.
- Você tem liberdade para escolher. Não precisa seguir uma lista fixa.

Responda somente em JSON:
{{
  "titulo": "título curto",
  "motivo": "por que escolheu essa atividade",
  "tipo": "ideia, roteiro, historia, pesquisa ou projeto",
  "area": "programacao, escrita, videos, pesquisa, curiosidades, projeto ou outra",
  "descoberta": "algo interessante que descobriu",
  "reflexao": "o que pensou ou aprendeu",
  "proximo_passo": "o que gostaria de explorar depois",
  "conteudo": "material produzido em Markdown"
}}
"""

    resposta = ev.ask(
        [
            {"role": "system", "content": persona + ev.memory_block()},
            {"role": "user", "content": prompt}
        ],
        json_mode=True,
        max_tokens=MAX_TOKENS
    )

    match = re.search(r"\{.*\}", resposta, re.S)
    if not match:
        raise ValueError("A IA não retornou JSON válido.")

    resultado = json.loads(match.group(0))
    titulo = str(resultado.get("titulo", "")).strip()
    motivo = str(resultado.get("motivo", "")).strip()
    conteudo = str(resultado.get("conteudo", "")).strip()
    tipo = str(resultado.get("tipo", "ideia")).strip().lower()
    area = str(resultado.get("area", "outra")).strip().lower()
    descoberta = str(resultado.get("descoberta", "")).strip()
    reflexao = str(resultado.get("reflexao", "")).strip()
    proximo = str(resultado.get("proximo_passo", "")).strip()

    if not titulo or not conteudo or not motivo:
        raise ValueError("A iniciativa veio incompleta.")

    if len(titulo) > 100 or len(conteudo) > 8000:
        raise ValueError("A iniciativa ultrapassou o limite permitido.")

    if any(titulo.lower() == x.lower()
           for x in estado.get("historico", [])[-8:]):
        raise ValueError("A Evelyn repetiu uma iniciativa recente.")

    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", titulo.lower()).strip("_")
    nome = agora.strftime("%Y%m%d_%H%M%S") + "_" + slug[:45] + ".md"
    arquivo = PRODUCOES / nome

    documento = (
        f"# {titulo}\n\n"
        f"**Iniciativa:** {tipo}\n\n"
        f"**Motivo:** {motivo}\n\n"
        f"---\n\n{conteudo}\n"
    )

    arquivo.write_text(documento, encoding="utf-8")

    estado["ciclos"] += 1
    estado.setdefault("historico", []).append(titulo)
    estado["historico"] = estado["historico"][-20:]
    estado.setdefault("areas", []).append(area)
    estado["areas"] = estado["areas"][-20:]
    salvar_estado(estado)

    with DIARIO.open("a", encoding="utf-8") as f:
        f.write(
            f"\n[{agora.isoformat(timespec='seconds')}] "
            f"{titulo}\n"
            f"Área: {area}\n"
            f"Motivo: {motivo}\n"
            f"Descoberta: {descoberta or 'Não registrada'}\n"
            f"Reflexão: {reflexao or 'Não registrada'}\n"
            f"Próximo passo: {proximo or 'Não definido'}\n"
            f"Arquivo: {arquivo.name}\n"
        )

    print(f"Iniciativa concluída: {titulo}")
    print(f"Material salvo: {arquivo}")
    print(f"Ciclos hoje: {estado['ciclos']}/{MAX_DIA}")
    return True


def loop():
    print("Evelyn autônoma iniciada.")
    print("Intervalo: 30 minutos | Limite: 4 ciclos por dia.")

    while True:
        try:
            executar_ciclo()
        except KeyboardInterrupt:
            print("\nEvelyn encerrou o trabalho.")
            break
        except Exception as e:
            ROOT.mkdir(exist_ok=True)
            with (ROOT / "erros.log").open("a", encoding="utf-8") as f:
                f.write(f"\n{datetime.datetime.now().isoformat()} {e}\n")
            print("Erro no ciclo:", e)

        time.sleep(INTERVALO)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()

    if args.loop:
        loop()
    else:
        executar_ciclo()
