"""Gera os dois fluxos de exemplo (fictícios): o mesmo processo, antes e depois de passar pelo linter."""

import json
from pathlib import Path

LC = "@n8n/n8n-nodes-langchain."
BASE = "n8n-nodes-base."


def no(nome, tipo, parametros=None, **extra):
    return {
        "id": nome,
        "name": nome,
        "type": tipo,
        "typeVersion": 1,
        "position": [0, 0],
        "parameters": parametros or {},
    } | extra


def ligar(*pares):
    saida = {}
    for origem, destino, tipo in pares:
        alvo = {"node": destino, "type": tipo, "index": 0}
        saida.setdefault(origem, {}).setdefault(tipo, [[]])[0].append(alvo)
    return saida


ANTES = {
    "name": "Pedido por mensagem",
    "active": True,
    "nodes": [
        no("Recebe pedido", BASE + "webhook", {"path": "pedido", "httpMethod": "POST"}),
        no("Interpreta pedido", LC + "agent", {"text": "={{ $json.texto }}"}),
        no("Modelo", LC + "lmChatOpenAi", {"model": "modelo-exemplo"}),
        no(
            "HTTP Request",
            BASE + "httpRequest",
            {
                "method": "POST",
                "url": "https://erp.exemplo.test/pedidos",
                "headerParameters": {"parameters": [{"name": "x-api-key", "value": "valor-ficticio-123"}]},
            },
            retryOnFail=True,
        ),
        no("Code", BASE + "code", {"jsCode": "return items;"}),
    ],
    "connections": ligar(
        ("Recebe pedido", "Interpreta pedido", "main"),
        ("Interpreta pedido", "HTTP Request", "main"),
        ("Modelo", "Interpreta pedido", "ai_languageModel"),
    ),
    "settings": {},
}

DEPOIS = {
    "name": "Pedido por mensagem",
    "active": True,
    "nodes": [
        no("Leia-me", BASE + "stickyNote", {"content": "Dono: time de automação. Se falhar, reprocessar pela fila."}),
        no("Recebe pedido", BASE + "webhook", {"path": "pedido", "httpMethod": "POST", "authentication": "headerAuth"}),
        no("Interpreta pedido", LC + "agent", {"text": "={{ $json.texto }}", "options": {"maxIterations": 5}}),
        no("Modelo", LC + "lmChatOpenAi", {"model": "modelo-exemplo", "options": {"maxTokens": 400}}),
        no(
            "Cria pedido no ERP",
            BASE + "httpRequest",
            {
                "method": "POST",
                "url": "https://erp.exemplo.test/pedidos",
                "authentication": "genericCredentialType",
                "headerParameters": {"parameters": [{"name": "Idempotency-Key", "value": "={{ $json.id }}"}]},
            },
            retryOnFail=True,
            credentials={"httpHeaderAuth": {"id": "1", "name": "ERP produção"}},
        ),
    ],
    "connections": ligar(
        ("Recebe pedido", "Interpreta pedido", "main"),
        ("Interpreta pedido", "Cria pedido no ERP", "main"),
        ("Modelo", "Interpreta pedido", "ai_languageModel"),
    ),
    "settings": {"errorWorkflow": "avisa-time"},
}

if __name__ == "__main__":
    for pasta, fluxo in (("antes", ANTES), ("depois", DEPOIS)):
        destino = Path(__file__).parent / pasta / "pedido.json"
        destino.parent.mkdir(exist_ok=True)
        destino.write_text(json.dumps(fluxo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
