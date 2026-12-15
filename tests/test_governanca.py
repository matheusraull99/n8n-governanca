import copy
import json
from pathlib import Path

import pytest

from n8n_governanca.cli import main
from n8n_governanca.diferenca import comparar
from n8n_governanca.fluxo import interpretar
from n8n_governanca.inventario import montar
from n8n_governanca.regras import REGRAS, verificar

EXEMPLOS = Path(__file__).parent.parent / "exemplos"
ANTES, DEPOIS = EXEMPLOS / "antes" / "pedido.json", EXEMPLOS / "depois" / "pedido.json"
LC = "@n8n/n8n-nodes-langchain."


def fluxo(*nos, ligacoes=None, **extra):
    return interpretar({"name": "F", "nodes": list(nos), "connections": ligacoes or {}, **extra})


def no(tipo, nome="N", parametros=None, **extra):
    return {
        "name": nome,
        "type": tipo if "." in tipo else f"n8n-nodes-base.{tipo}",
        "parameters": parametros or {},
        **extra,
    }


def ids(f):
    return {p.regra for p in verificar(f)}


# Montados em pedaços para o próprio repositório não disparar detector de segredo.
@pytest.mark.parametrize(
    "texto",
    ["sk" + "-" + "a1B2" * 6, "gh" + "p_" + "a1B2" * 6, "AK" + "IA" + "ABCD" * 4, "AI" + "za" + "a1B2" * 9,
     "Bearer " + "a1B2" * 5, "postgres://u:" + "s3nha@banco/x"],
)  # fmt: skip
def test_acha_segredo_por_formato(texto):
    assert "N001" in ids(fluxo(no("code", parametros={"jsCode": f"const k = '{texto}'"})))


def test_acha_segredo_por_nome_do_campo():
    cabecalhos = {"parameters": [{"name": "X-Api-Key", "value": "abc12345"}]}
    assert "N001" in ids(fluxo(no("httpRequest", parametros={"headerParameters": cabecalhos})))


@pytest.mark.parametrize("valor", ["={{ $env.CHAVE }}", "curto", "texto com espaços explicando"])
def test_nao_acusa_expressao_nem_texto_comum(valor):
    assert "N001" not in ids(fluxo(no("set", parametros={"api_key": valor})))


def test_segredo_em_no_desligado_tambem_vale():
    assert "N001" in ids(fluxo(no("set", parametros={"password": "abc12345"}, disabled=True)))


def test_mensagem_nao_repete_o_segredo():
    (p, *_) = verificar(fluxo(no("set", parametros={"password": "abc12345"})))
    assert "abc12345" not in p.mensagem


def test_webhook():
    assert "N002" in ids(fluxo(no("webhook")))
    assert "N002" not in ids(fluxo(no("webhook", parametros={"authentication": "headerAuth"})))


def test_fluxo_de_erro_so_e_cobrado_de_fluxo_ativo():
    assert "N003" in ids(fluxo(no("set"), active=True))
    assert "N003" not in ids(fluxo(no("set"), active=False))
    assert "N003" not in ids(fluxo(no("set"), active=True, settings={"errorWorkflow": "x"}))
    assert "N003" not in ids(fluxo(no("errorTrigger"), active=True))


def test_retentativa_em_get_e_boa_e_em_post_e_perigosa():
    assert ids(fluxo(no("httpRequest"))) >= {"N004"}
    assert not ids(fluxo(no("httpRequest", retryOnFail=True))) & {"N004", "N005"}
    post = {"method": "POST"}
    assert "N005" in ids(fluxo(no("httpRequest", parametros=post, retryOnFail=True)))
    assert "N005" not in ids(fluxo(no("httpRequest", parametros=post)))
    chave = {"parameters": [{"name": "Idempotency-Key", "value": "={{ $json.id }}"}]}
    com_chave = post | {"headerParameters": chave}
    assert "N005" not in ids(fluxo(no("httpRequest", parametros=com_chave, retryOnFail=True)))


@pytest.mark.parametrize(("tipo", "campo"), [("lmChatOpenAi", "maxTokens"), ("lmChatGoogleGemini", "maxOutputTokens")])
def test_teto_de_tokens(tipo, campo):
    assert "N006" in ids(fluxo(no(LC + tipo)))
    assert "N006" not in ids(fluxo(no(LC + tipo, parametros={"options": {campo: 100}})))


def test_agente_sem_limite():
    assert "N007" in ids(fluxo(no(LC + "agent")))
    assert "N007" not in ids(fluxo(no(LC + "agent", parametros={"options": {"maxIterations": 3}})))


def test_no_solto_ignora_gatilho_nota_e_desligado():
    assert "N008" in ids(fluxo(no("set")))
    for parado in (no("scheduleTrigger"), no("stickyNote"), no("set", disabled=True)):
        assert "N008" not in ids(fluxo(parado))


def test_submodelo_ligado_por_ai_languagemodel_nao_e_solto():
    ligacoes = {"M": {"ai_languageModel": [[{"node": "A", "type": "ai_languageModel", "index": 0}]]}}
    assert "N008" not in ids(fluxo(no(LC + "lmChatOpenAi", "M"), no(LC + "agent", "A"), ligacoes=ligacoes))


def test_ramo_vazio_do_n8n_nao_quebra():
    ligacoes = {"A": {"main": [None, [], [{"node": "B", "type": "main", "index": 0}]]}}
    assert fluxo(no("if", "A"), no("set", "B"), ligacoes=ligacoes).ligacoes == {("A", "main", "B")}


def test_exemplos_antes_e_depois(capsys):
    assert main(["verificar", str(ANTES)]) == 1
    saida = capsys.readouterr().out
    for r in ("N001", "N002", "N003", "N005", "N006", "N007", "N008", "N009", "N010"):
        assert r in saida
    assert main(["verificar", str(DEPOIS), "--estrito"]) == 0


def test_ignorar_e_regra_desconhecida():
    assert main(["verificar", str(ANTES), "--ignorar", "n001,N002,N003,N005"]) == 0
    assert main(["verificar", str(ANTES), "--ignorar", "N999"]) == 2


@pytest.mark.parametrize("conteudo", ["{", "[]", "{}", '{"nodes": [{"name": "x"}]}'])
def test_arquivo_invalido_da_codigo_2(tmp_path, conteudo):
    (tmp_path / "x.json").write_text(conteudo, encoding="utf-8")
    assert main(["verificar", str(tmp_path)]) == 2


def test_pasta_vazia_nao_passa_em_silencio(tmp_path):
    assert main(["verificar", str(tmp_path)]) == 2


def test_diff_ignora_posicao_e_mostra_mudanca():
    dados = json.loads(DEPOIS.read_text(encoding="utf-8"))
    movido = copy.deepcopy(dados)
    movido["nodes"][1]["position"] = [999, 999]
    assert comparar(interpretar(dados), interpretar(movido)) == []
    movido["nodes"][3]["parameters"]["options"]["maxTokens"] = 9000
    assert comparar(interpretar(dados), interpretar(movido)) == ["~ nó 'Modelo': parameters.options.maxTokens"]


def test_diff_nunca_mostra_valor(capsys):
    assert main(["diff", str(ANTES), str(DEPOIS)]) == 0
    saida = capsys.readouterr().out
    assert "+ nó 'Cria pedido no ERP'" in saida and "- nó 'HTTP Request'" in saida
    assert "valor-ficticio" not in saida


def test_inventario():
    f = fluxo(
        no("webhook", "W"),
        no("httpRequest", "H", {"url": "https://user:segredo@api.x.test/v1"}, credentials={"k": {"name": "ERP"}}),
        no("httpRequest", "D", {"url": "={{ $json.url }}"}),
        no(LC + "lmChatOpenAi", "M", {"model": {"__rl": True, "value": "m1"}}),
    )
    tabela = montar([f])
    assert "| F | não | 4 | webhook | URL dinâmica, api.x.test | m1 | ERP |" in tabela
    assert "segredo" not in tabela


def test_ids_de_regra_sao_unicos(capsys):
    assert len({r.id for r in REGRAS}) == len(REGRAS) == 10
    assert main(["regras"]) == 0
    assert "N010" in capsys.readouterr().out
