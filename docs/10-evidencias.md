# 10. Evidências de execução

Resultados reais da execução local da solução com Docker Compose (PostgreSQL, RabbitMQ, nginx e os serviços, todos em contêineres), em 07/12/2026. Ambiente: Windows, Docker 29.10.1, Docker Compose v5.8.1.

## Resumo

| # | Verificação | Comando | Resultado |
|---|---|---|---|
| 1 | Fluxo completo (segurança, lançamentos, idempotência, saldo, estorno, isolamento) | `docker compose run --rm demo` | Todas as verificações passaram |
| 2 | Testes automatizados | `docker compose run --rm testes` | 53 testes, `OK` |
| 3 | Independência entre os serviços (RNF-01) | Passo 4 do README | Lançamento aceito com o consolidado parado, e saldo correto na volta |
| 4 | Carga de 50 requisições por segundo (RNF-02) | `docker compose run --rm demo python teste_carga.py --rps 50 --segundos 20` | 0% de perda, p95 de 5 ms |

## 1. Demonstração do fluxo completo

Todas as verificações passaram, incluindo:

- Chamada sem token recusada (401).
- Repetir a mesma `Idempotency-Key` devolveu o mesmo lançamento (200), e o extrato manteve exatamente 3 lançamentos.
- O saldo de 12.000 centavos (15.000 de créditos menos 3.000 de débitos) apareceu em **0,6 segundo** (meta: até 5 segundos).
- Após o estorno do débito, o saldo foi corrigido para 15.000 em **0,3 segundo**, e um segundo estorno do mesmo lançamento foi recusado (409).
- Outro comerciante viu saldo zero e recebeu 404 ao pedir um lançamento que não era dele.

## 2. Testes automatizados

53 testes executados dentro de um contêiner, sem depender do restante do ambiente. Resultado: `Ran 53 tests ... OK`.

Cobertura por assunto:

| Assunto | Exemplos |
|---|---|
| Regras do domínio | Valor inválido, tipo inválido, data inválida, estorno de tipo oposto, estorno não pode ser estornado |
| Segurança | Sem token (401), token adulterado (401), token expirado (401), sem escopo (403), isolamento entre comerciantes |
| Idempotência | Mesma chave não duplica o lançamento nem o evento; chaves iguais de comerciantes diferentes não colidem |
| Outbox | Todo lançamento gera um evento com o contrato correto; lançamento inválido não gera evento |
| Resiliência | Fila fora do ar não impede lançamentos; ao voltar, o acumulado é publicado; falha no meio não marca como publicado o que não saiu |
| Consolidado | Saldo correto, evento duplicado ignorado, ordem de chegada irrelevante, falha ao atualizar desfaz a marcação do evento |
| Ponta a ponta | Fluxo normal, consolidado parado, duplicatas, fora de ordem, estorno, filiais, isolamento |

## 3. Independência entre os serviços (requisito central)

Sequência executada no ambiente real:

1. Token obtido do provedor de identidade de desenvolvimento.
2. `docker compose stop consolidado`: consolidado parado.
3. `POST /v1/lancamentos` (crédito de 2.500 centavos): **aceito**, com o consolidado fora do ar. Registrado às 12:41:20.
4. `docker compose start consolidado` e espera de 10 segundos.
5. `GET /v1/saldos/2026-12-07?filial_id=teste-queda`: `saldo_centavos: 2500`, com `atualizado_em` às 12:41:46.

O intervalo entre o registro (12:41:20) e a atualização do saldo (12:41:46) é o tempo em que o consolidado esteve parado: o evento ficou guardado na fila e foi processado na volta, **sem perda**.

## 4. Carga no consolidado

Teste de 20 segundos a 50 requisições por segundo, passando pelo gateway:

| Medida | Resultado | Meta |
|---|---|---|
| Requisições enviadas | 1.000 em 20,0 s (50,0 por segundo) | 50 por segundo |
| Falhas | 0 | |
| Perda | **0,00%** | Até 5% (enunciado) |
| Latência p50, p95, p99 | 4 ms, 5 ms, 5 ms | p95 abaixo de 200 ms (meta de projeto) |

## Limites destas evidências

- A carga foi aplicada a **uma única instância** de cada serviço, em um computador pessoal. Os números mostram que o desenho atende ao requisito com folga, mas não substituem um teste de carga em um ambiente equivalente ao de produção.
- O teste de carga cobre a **leitura do saldo** (o requisito do enunciado). Um teste de carga misto, com lançamentos em paralelo, está listado como evolução em [docs/08](08-evolucao-futura-e-transicao.md).
- A falha do consolidado foi simulada parando o contêiner. Falhas do banco e da fila estão cobertas por testes automatizados, mas não foram reproduzidas manualmente neste ambiente.
