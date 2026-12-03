# ============================================================
# Desafio 02 – Central de Demandas Ambientais com n8n
# Módulo: Agentes Autônomos | Curso: Formação em IA – UNEMAT/RISC
# Envio das demandas hipotéticas ao webhook do n8n e conferência com o gabarito
# Etapa 1 do enunciado
# Requisitos: pip install httpx python-dotenv
# ============================================================
"""Envia as demandas de dados/demandas.json ao webhook de recepção do n8n.

Cada demanda vai em uma requisição POST separada, como faria um portal de
atendimento. A chave do webhook é lida da variável DESAFIO02_CHAVE_WEBHOOK, no
.env da raiz do curso, e enviada no cabeçalho X-Chave-Central; o endereço do
n8n vem de N8N_URL, com o padrão local.

Ao final, o script compara a resposta de cada envio com dados/gabarito.csv e
grava tudo em dados/resultado_envio.json.

Uso:
    python3 enviar_demandas.py                  # URL de produção (workflow publicado)
    python3 enviar_demandas.py --teste          # URL de teste (botão de escuta no editor)
    python3 enviar_demandas.py --somente PORTAL-2026-1001 EMAIL-2026-0458
    python3 enviar_demandas.py --caminho outro-caminho-do-webhook
"""
import argparse
import csv
import json
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
load_dotenv(BASE.parents[2] / ".env")


def carregar_gabarito() -> list[dict]:
    with (BASE / "dados" / "gabarito.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def conferir(esperado: dict, status: int, corpo: dict) -> list[str]:
    """Devolve a lista de divergências entre a resposta e o gabarito."""
    if esperado["envio"] == "invalida":
        return [] if status == 422 else [f"esperado HTTP 422, recebido {status}"]
    if esperado["envio"] == "duplicada":
        return [] if corpo.get("situacao") == "DUPLICADA" else ["reenvio não reconhecido como duplicado"]
    erros = []
    for campo in ("categoria", "prioridade"):
        if corpo.get(campo) != esperado[campo]:
            erros.append(f"{campo}: {corpo.get(campo)} (gabarito {esperado[campo]})")
    if bool(corpo.get("escalonado")) != (esperado["escalonar"] == "sim"):
        erros.append(f"escalonado: {corpo.get('escalonado')} (gabarito {esperado['escalonar']})")
    return erros


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--teste", action="store_true", help="usa a URL de teste (/webhook-test/)")
    parser.add_argument("--caminho", default="desafio02-demandas", help="caminho (path) do nó Webhook")
    parser.add_argument("--somente", nargs="*", help="envia apenas os id_externo indicados")
    args = parser.parse_args()

    raiz = os.environ.get("N8N_URL", "http://127.0.0.1:5678")
    url = f"{raiz}/{'webhook-test' if args.teste else 'webhook'}/{args.caminho}"
    cabecalhos = {"X-Chave-Central": os.environ["DESAFIO02_CHAVE_WEBHOOK"]}

    demandas = json.loads((BASE / "dados" / "demandas.json").read_text(encoding="utf-8"))
    gabarito = carregar_gabarito()
    resultados, acertos, conferidas, inicio_total = [], 0, 0, time.perf_counter()

    with httpx.Client(timeout=180) as cliente:
        for demanda, esperado in zip(demandas, gabarito):
            if args.somente and demanda["id_externo"] not in args.somente:
                continue
            inicio = time.perf_counter()
            r = cliente.post(url, json=demanda, headers=cabecalhos)
            segundos = time.perf_counter() - inicio
            try:
                corpo = r.json()
            except ValueError:
                corpo = {"texto": r.text}
            divergencias = conferir(esperado, r.status_code, corpo)
            conferidas += 1
            acertos += not divergencias
            marca = "ok " if not divergencias else "DIF"
            print(f"{marca} {demanda['id_externo']:17} HTTP {r.status_code}  {segundos:5.1f} s  "
                  f"{corpo.get('protocolo', '-'):22} {corpo.get('situacao', corpo.get('erro', ''))[:40]}")
            for d in divergencias:
                print(f"      {d}")
            resultados.append({"id_externo": demanda["id_externo"], "http": r.status_code,
                               "segundos": round(segundos, 2), "resposta": corpo, "divergencias": divergencias})

    total = time.perf_counter() - inicio_total
    print(f"\n{conferidas} envios em {total:.0f} s; {acertos} conferem com o gabarito.")
    (BASE / "dados" / "resultado_envio.json").write_text(
        json.dumps(resultados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
