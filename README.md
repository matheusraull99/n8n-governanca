# n8n-governanca

**Linter, inventário e diff para fluxos do n8n, feito para rodar no CI antes de o fluxo ir para produção.**

Quando vários times criam fluxos no n8n, os problemas se repetem: chave de API colada no nó, webhook aberto na internet, fluxo que falha sem avisar ninguém, modelo de linguagem sem teto de gasto. Tudo isso aparece no JSON exportado, então dá para barrar no pull request.

Python puro, sem dependências. Só lê arquivos: não se conecta ao n8n.

## Usar

```bash
pip install -e .
n8n-governanca verificar exemplos/antes      # sai com código 1 se houver erro
n8n-governanca verificar exemplos/depois
n8n-governanca diff exemplos/antes/pedido.json exemplos/depois/pedido.json
n8n-governanca inventario exemplos/depois
```

Saída do primeiro comando:

```text
ERRO  N001 [Pedido por mensagem] HTTP Request: valor fixo no campo 'x-api-key'; use uma credencial do n8n e troque a chave exposta
ERRO  N002 [Pedido por mensagem] Recebe pedido: qualquer pessoa com a URL dispara o fluxo
ERRO  N003 [Pedido por mensagem] se falhar, ninguém é avisado; defina Error Workflow nas configurações
ERRO  N005 [Pedido por mensagem] HTTP Request: POST repetido pode criar o registro duas vezes; envie um cabeçalho Idempotency-Key
...
1 fluxo(s): 4 erro(s), 6 aviso(s).
```

## Regras

| Regra | Gravidade | O que procura |
|---|---|---|
| N001 | erro | Segredo escrito no JSON (por formato conhecido ou por nome do campo) |
| N002 | erro | Webhook sem autenticação |
| N003 | erro | Fluxo ativo sem fluxo de erro |
| N004 | aviso | Chamada HTTP sem nova tentativa |
| N005 | erro | Nova tentativa em POST sem `Idempotency-Key` |
| N006 | aviso | Modelo de linguagem sem teto de tokens |
| N007 | aviso | Agente de IA com limite de passos não declarado |
| N008 | aviso | Nó que não está ligado a nada |
| N009 | aviso | Nó com nome padrão (`HTTP Request1`) |
| N010 | aviso | Fluxo com quatro nós ou mais sem nota explicativa |

`--ignorar N009,N010` desliga regras. `--estrito` faz aviso também reprovar.

## No GitHub Actions

```yaml
- run: pip install git+https://github.com/matheusraull99/n8n-governanca
- run: n8n-governanca verificar fluxos/
```

## Decisões

- **O segredo nunca é impresso.** Nem no linter, nem no diff, que mostra só o nome do campo alterado. A saída costuma ir para log e comentário de PR.
- **O diff ignora posição na tela e ids internos.** Arrastar um nó muda o JSON e não muda o comportamento.
- **N004 e N005 se completam.** Ligar nova tentativa em tudo parece seguro, mas repetir um POST pode criar o pedido duas vezes.
- **Pasta vazia é erro (código 2).** Um caminho digitado errado no CI não pode aparecer como "tudo certo".

## Limites

- A detecção de segredo é por padrão de texto: reduz o risco, mas não substitui um scanner dedicado.
- N008 só vê nó totalmente isolado, não um grupo de nós ligados entre si e sem gatilho.
- N005 só reconhece idempotência por cabeçalho ou campo com "idempotency" no nome. Se a API garante isso de outro jeito, ignore a regra.
- Foi testado com fluxos de exemplo escritos para este repositório, não com uma base real de produção.

## Testes

```bash
pip install -e ".[dev]"
pytest
```

Licença MIT.
