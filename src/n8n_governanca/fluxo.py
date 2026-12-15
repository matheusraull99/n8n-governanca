"""Leitura do JSON exportado pelo n8n. Tolera campo ausente; recusa o que não é um fluxo."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


class FluxoInvalido(Exception):
    pass


@dataclass(frozen=True)
class No:
    nome: str
    tipo: str
    parametros: dict
    credenciais: dict
    bruto: dict = field(repr=False)

    @property
    def curto(self) -> str:
        """'n8n-nodes-base.httpRequest' -> 'httpRequest'."""
        return self.tipo.rsplit(".", 1)[-1]

    @property
    def desligado(self) -> bool:
        return bool(self.bruto.get("disabled"))

    @property
    def e_gatilho(self) -> bool:
        return self.curto.lower().endswith("trigger") or self.curto == "webhook"

    @property
    def e_modelo(self) -> bool:
        return self.curto.startswith("lmChat") or self.tipo.endswith("langchain.openAi")


@dataclass(frozen=True)
class Fluxo:
    nome: str
    ativo: bool
    nos: tuple[No, ...]
    # (origem, tipo de ligação, destino)
    ligacoes: frozenset[tuple[str, str, str]]
    configuracao: dict
    caminho: Path | None = None

    @property
    def executaveis(self) -> list[No]:
        return [n for n in self.nos if n.curto != "stickyNote" and not n.desligado]


def interpretar(dados: object, caminho: Path | None = None) -> Fluxo:
    if not isinstance(dados, dict) or not isinstance(dados.get("nodes"), list):
        raise FluxoInvalido("o JSON não tem a lista 'nodes' de um fluxo do n8n")
    nos = []
    for n in dados["nodes"]:
        if not isinstance(n, dict) or not n.get("name") or not n.get("type"):
            raise FluxoInvalido("há um nó sem 'name' ou 'type'")
        nos.append(No(n["name"], n["type"], n.get("parameters") or {}, n.get("credentials") or {}, n))
    ligacoes = {
        (origem, tipo, alvo["node"])
        for origem, saidas in (dados.get("connections") or {}).items()
        for tipo, ramos in saidas.items()
        for ramo in ramos
        for alvo in ramo or []
    }
    return Fluxo(
        dados.get("name") or (caminho.stem if caminho else "sem nome"),
        bool(dados.get("active")),
        tuple(nos),
        frozenset(ligacoes),
        dados.get("settings") or {},
        caminho,
    )


def ler(caminho: Path) -> Fluxo:
    try:
        return interpretar(json.loads(caminho.read_text(encoding="utf-8-sig")), caminho)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise FluxoInvalido(f"não é um JSON válido: {e}") from e


def ler_pasta(alvo: Path) -> list[Fluxo]:
    arquivos = sorted(alvo.rglob("*.json")) if alvo.is_dir() else [alvo]
    fluxos = []
    for a in arquivos:
        try:
            fluxos.append(ler(a))
        except FluxoInvalido as e:
            raise FluxoInvalido(f"{a}: {e}") from e
    return fluxos
