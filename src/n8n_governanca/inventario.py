"""Inventário em Markdown: o que cada fluxo dispara, com quem fala e quais credenciais usa."""

from __future__ import annotations

from urllib.parse import urlsplit

from .fluxo import Fluxo


def _sistemas(f: Fluxo) -> set[str]:
    achados = set()
    for n in f.executaveis:
        if n.curto == "httpRequest":
            url = str(n.parametros.get("url", "")).removeprefix("=")
            # hostname descarta usuário e senha que alguém tenha deixado na URL
            achados.add("URL dinâmica" if url.startswith("{{") else urlsplit(url).hostname or "URL dinâmica")
    return achados


def montar(fluxos: list[Fluxo]) -> str:
    linhas = [
        "# Inventário de fluxos",
        "",
        "| Fluxo | Ativo | Nós | Gatilhos | Sistemas (HTTP) | Modelos | Credenciais |",
        "|---|:---:|---:|---|---|---|---|",
    ]
    for f in sorted(fluxos, key=lambda x: x.nome.lower()):
        colunas = (
            {n.curto for n in f.executaveis if n.e_gatilho},
            _sistemas(f),
            {_modelo(n.parametros) for n in f.executaveis if n.e_modelo},
            {c.get("name", tipo) for n in f.nos for tipo, c in n.credenciais.items()},
        )
        celulas = " | ".join(", ".join(sorted(c)).replace("|", "\\|") or "—" for c in colunas)
        nome = f.nome.replace("|", "\\|")
        linhas.append(f"| {nome} | {'sim' if f.ativo else 'não'} | {len(f.executaveis)} | {celulas} |")
    return "\n".join(linhas) + "\n"


def _modelo(parametros: dict) -> str:
    m = parametros.get("model") or parametros.get("modelName") or "padrão do nó"
    return str(m.get("value", "padrão do nó") if isinstance(m, dict) else m)  # versões novas: {"__rl", "value"}
