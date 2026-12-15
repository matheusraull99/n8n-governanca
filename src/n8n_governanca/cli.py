from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .diferenca import comparar
from .fluxo import FluxoInvalido, ler, ler_pasta
from .inventario import montar
from .regras import ERRO, REGRAS, verificar


def main(argv: list[str] | None = None) -> int:
    """Saída: 0 = ok, 1 = há erro de governança, 2 = arquivo ou uso inválido."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="n8n-governanca")
    sub = p.add_subparsers(dest="comando", required=True)
    v = sub.add_parser("verificar", help="roda as regras; falha se houver erro")
    v.add_argument("alvo", type=Path)
    v.add_argument("--ignorar", default="", help="regras separadas por vírgula, ex.: N009,N010")
    v.add_argument("--estrito", action="store_true", help="aviso também falha")
    i = sub.add_parser("inventario", help="tabela em Markdown de todos os fluxos")
    i.add_argument("alvo", type=Path)
    d = sub.add_parser("diff", help="o que mudou entre duas versões de um fluxo")
    d.add_argument("antes", type=Path)
    d.add_argument("depois", type=Path)
    sub.add_parser("regras", help="lista as regras")
    args = p.parse_args(argv)
    try:
        return _executar(args)
    except (FluxoInvalido, OSError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2


def _executar(args: argparse.Namespace) -> int:
    if args.comando == "regras":
        for r in REGRAS:
            print(f"{r.id}  {r.gravidade:<5}  {r.titulo}")
        return 0
    if args.comando == "diff":
        print("\n".join(comparar(ler(args.antes), ler(args.depois))) or "Nenhuma mudança de comportamento.")
        return 0
    fluxos = ler_pasta(args.alvo)
    if not fluxos:
        raise FluxoInvalido(f"nenhum .json em {args.alvo}")
    if args.comando == "inventario":
        print(montar(fluxos), end="")
        return 0
    ignorar = frozenset(x.strip().upper() for x in args.ignorar.split(",") if x.strip())
    desconhecidas = ignorar - {r.id for r in REGRAS}
    if desconhecidas:
        raise FluxoInvalido(f"regra desconhecida em --ignorar: {', '.join(sorted(desconhecidas))}")
    problemas = [x for f in fluxos for x in verificar(f, ignorar)]
    for x in problemas:
        print(f"{x.gravidade.upper():<5} {x.regra} [{x.fluxo}] {x.no + ': ' if x.no else ''}{x.mensagem}")
    erros = sum(x.gravidade == ERRO for x in problemas)
    print(f"\n{len(fluxos)} fluxo(s): {erros} erro(s), {len(problemas) - erros} aviso(s).")
    return int(bool(erros or (args.estrito and problemas)))


if __name__ == "__main__":
    raise SystemExit(main())
