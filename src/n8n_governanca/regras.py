"""Regras do linter. Cada regra é uma função que recebe o fluxo e devolve pares (nó ou None, mensagem)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from .fluxo import Fluxo, No

ERRO, AVISO = "erro", "aviso"
Saida = Iterable[tuple[str | None, str]]


@dataclass(frozen=True)
class Problema:
    regra: str
    gravidade: str
    fluxo: str
    no: str | None
    mensagem: str


@dataclass(frozen=True)
class Regra:
    id: str
    gravidade: str
    titulo: str
    checar: Callable[[Fluxo], Saida]


REGRAS: list[Regra] = []


def regra(id: str, gravidade: str, titulo: str):
    def registrar(f: Callable[[Fluxo], Saida]):
        REGRAS.append(Regra(id, gravidade, titulo, f))
        return f

    return registrar


_SEGREDOS = (
    ("chave no formato sk-", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("token do GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("chave da AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("chave do Google", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("token Bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}")),
    ("senha na URL", re.compile(r"://[^/\s:@]+:[^/\s:@{}]+@")),
)
_CAMPO_SENSIVEL = re.compile(r"(api[-_ ]?key|secret|password|senha|token|authorization)$", re.I)


def _textos(valor: object, campo: str = "") -> Iterator[tuple[str, str]]:
    """Percorre os parâmetros devolvendo (campo, texto). Pares name/value viram campo=name."""
    if isinstance(valor, str):
        yield campo, valor
    elif isinstance(valor, list):
        for v in valor:
            yield from _textos(v, campo)
    elif isinstance(valor, dict):
        if isinstance(valor.get("name"), str) and isinstance(valor.get("value"), str):
            yield valor["name"], valor["value"]
        for k, v in valor.items():
            yield from _textos(v, k)


@regra("N001", ERRO, "Segredo escrito no JSON do fluxo")
def segredo(f: Fluxo) -> Saida:
    for no in f.nos:  # inclui nó desligado e nota: o segredo vaza do mesmo jeito
        motivo = _achar_segredo(no)
        if motivo:
            yield no.nome, f"{motivo}; use uma credencial do n8n e troque a chave exposta"


def _achar_segredo(no: No) -> str | None:
    for campo, texto in _textos(no.parametros):
        for nome, padrao in _SEGREDOS:
            if padrao.search(texto):
                return f"{nome} no campo '{campo}'"
        # Expressão ("={{ ... }}") lê o valor de outro lugar, não é segredo fixo.
        if _CAMPO_SENSIVEL.search(campo) and len(texto) >= 8 and " " not in texto and "{{" not in texto:
            return f"valor fixo no campo '{campo}'"
    return None


@regra("N002", ERRO, "Webhook sem autenticação")
def webhook_aberto(f: Fluxo) -> Saida:
    for no in f.executaveis:
        if no.curto == "webhook" and no.parametros.get("authentication", "none") == "none":
            yield no.nome, "qualquer pessoa com a URL dispara o fluxo"


@regra("N003", ERRO, "Fluxo ativo sem fluxo de erro")
def sem_fluxo_de_erro(f: Fluxo) -> Saida:
    if f.ativo and not f.configuracao.get("errorWorkflow") and not any(n.curto == "errorTrigger" for n in f.nos):
        yield None, "se falhar, ninguém é avisado; defina Error Workflow nas configurações"


@regra("N004", AVISO, "Chamada HTTP sem nova tentativa")
def http_sem_retentativa(f: Fluxo) -> Saida:
    for no in f.executaveis:
        if no.curto == "httpRequest" and not no.bruto.get("retryOnFail"):
            yield no.nome, "uma oscilação de rede derruba a execução; ligue Retry On Fail"


@regra("N005", ERRO, "Nova tentativa em chamada que pode duplicar")
def retentativa_perigosa(f: Fluxo) -> Saida:
    for no in f.executaveis:
        metodo = str(no.parametros.get("method", "GET")).upper()
        if no.curto != "httpRequest" or metodo != "POST" or not no.bruto.get("retryOnFail"):
            continue
        if not any("idempotency" in campo.lower() for campo, _ in _textos(no.parametros)):
            yield no.nome, "POST repetido pode criar o registro duas vezes; envie um cabeçalho Idempotency-Key"


@regra("N006", AVISO, "Modelo de linguagem sem teto de tokens")
def llm_sem_teto(f: Fluxo) -> Saida:
    for no in f.executaveis:
        opcoes = no.parametros.get("options") or {}
        if no.e_modelo and not any(opcoes.get(k) for k in ("maxTokens", "maxTokensToSample", "maxOutputTokens")):
            yield no.nome, "o custo de cada execução fica sem limite"


@regra("N007", AVISO, "Agente de IA com limite de passos não declarado")
def agente_sem_limite(f: Fluxo) -> Saida:
    for no in f.executaveis:
        if no.curto == "agent" and not (no.parametros.get("options") or {}).get("maxIterations"):
            yield no.nome, "usa o limite padrão do nó; declare Max Iterations conforme a tarefa"


@regra("N008", AVISO, "Nó que nunca executa")
def no_solto(f: Fluxo) -> Saida:
    ligados = {x for origem, _, destino in f.ligacoes for x in (origem, destino)}
    for no in f.executaveis:
        if no.nome not in ligados and not no.e_gatilho:
            yield no.nome, "não está ligado a nada; remova ou conecte"


@regra("N009", AVISO, "Nome padrão")
def nome_padrao(f: Fluxo) -> Saida:
    for no in f.executaveis:
        if re.fullmatch(r"(HTTP Request|Code|Edit Fields|If|Switch|Set|Merge)\d*", no.nome):
            yield no.nome, "diga o que o nó faz, por exemplo 'Busca pedido no ERP'"


@regra("N010", AVISO, "Fluxo sem documentação")
def sem_nota(f: Fluxo) -> Saida:
    if len(f.executaveis) >= 4 and not any(n.curto == "stickyNote" for n in f.nos):
        yield None, "adicione uma nota com objetivo, dono e o que fazer quando falha"


def verificar(f: Fluxo, ignorar: frozenset[str] = frozenset()) -> list[Problema]:
    return [
        Problema(r.id, r.gravidade, f.nome, no, mensagem)
        for r in REGRAS
        if r.id not in ignorar
        for no, mensagem in r.checar(f)
    ]
