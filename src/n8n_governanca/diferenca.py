"""Diff semântico: mostra o que muda no comportamento e ignora posição na tela e ids internos."""

from __future__ import annotations

from .fluxo import Fluxo, No

_IGNORADOS = {"position", "id", "name", "webhookId", "notesInFlow"}


def _achatar(valor: object, prefixo: str = "") -> dict[str, object]:
    if isinstance(valor, dict) and valor:
        return {k: v for c, x in valor.items() for k, v in _achatar(x, f"{prefixo}.{c}" if prefixo else c).items()}
    if isinstance(valor, list) and valor:
        return {k: v for i, x in enumerate(valor) for k, v in _achatar(x, f"{prefixo}[{i}]").items()}
    return {prefixo: valor}


def _campos(no: No) -> dict[str, object]:
    return _achatar({k: v for k, v in no.bruto.items() if k not in _IGNORADOS})


def comparar(antes: Fluxo, depois: Fluxo) -> list[str]:
    """Só nomes de campo, nunca valores: o diff vai para comentário de PR e não pode vazar segredo."""
    a, d = {n.nome: n for n in antes.nos}, {n.nome: n for n in depois.nos}
    linhas = [f"+ nó '{n}' ({d[n].curto})" for n in sorted(d.keys() - a.keys())]
    linhas += [f"- nó '{n}' ({a[n].curto})" for n in sorted(a.keys() - d.keys())]
    for nome in sorted(a.keys() & d.keys()):
        x, y = _campos(a[nome]), _campos(d[nome])
        mudou = sorted(k for k in x.keys() | y.keys() if x.get(k, ...) != y.get(k, ...))
        if mudou:
            linhas.append(f"~ nó '{nome}': {', '.join(mudou)}")
    linhas += [f"+ ligação {o} → {x}" + _tipo(t) for o, t, x in sorted(depois.ligacoes - antes.ligacoes)]
    linhas += [f"- ligação {o} → {x}" + _tipo(t) for o, t, x in sorted(antes.ligacoes - depois.ligacoes)]
    if antes.ativo != depois.ativo:
        linhas.append(f"~ fluxo {'ativado' if depois.ativo else 'desativado'}")
    x, y = _achatar(antes.configuracao), _achatar(depois.configuracao)
    mudou = sorted(k for k in x.keys() | y.keys() if k and x.get(k, ...) != y.get(k, ...))
    if mudou:
        linhas.append(f"~ configurações: {', '.join(mudou)}")
    return linhas


def _tipo(t: str) -> str:
    return "" if t == "main" else f" ({t})"
