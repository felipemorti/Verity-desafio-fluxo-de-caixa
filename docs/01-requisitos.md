# 01. Requisitos

## Escopo

Controle de lançamentos (débitos e créditos) de um comerciante e consulta do saldo diário consolidado.

## Premissas

O enunciado não detalha estes pontos, então foram assumidos e documentados.

| ID | Premissa |
|---|---|
| P1 | O escopo inicial atende **um comerciante**, mas o modelo nasce preparado para crescer: todo lançamento, evento e saldo carrega `comerciante_id` e `filial_id`. Adicionar comerciantes ou filiais é cadastro, não reescrita. O cadastro em si está fora do escopo (ver [evolução futura](08-evolucao-futura-e-transicao.md)). |
| P2 | O dia é fechado no fuso `America/Sao_Paulo`. |
| P3 | Lançamentos são **imutáveis**. Correções são feitas por estorno. |
| P4 | Um atraso de poucos segundos no saldo (consistência eventual) é aceitável para fluxo de caixa diário. |
| P5 | Valores em reais, armazenados em centavos inteiros (nunca em ponto flutuante). Sem multimoeda. |
| P6 | A data do lançamento é informada (padrão: hoje). Lançamentos retroativos são permitidos. |
| P7 | "Saldo diário consolidado" é o total de créditos menos o total de débitos **do dia**. O saldo acumulado entre dias é uma evolução futura. |

## Requisitos funcionais

| ID | Requisito |
|---|---|
| RF-01 | Registrar um lançamento com tipo (`DEBITO` ou `CREDITO`), valor maior que zero, data, descrição e filial. |
| RF-02 | Estornar um lançamento: cria um novo lançamento de tipo oposto, com a mesma data e o mesmo valor, que referencia o original. O original nunca é alterado, e só pode ser estornado uma vez. |
| RF-03 | Consultar os lançamentos de um dia, por filial. |
| RF-04 | Consultar o saldo diário consolidado: total de créditos, total de débitos, saldo e momento da última atualização. |
| RF-05 | O registro de lançamento é idempotente: repetir a mesma chamada com a mesma `Idempotency-Key` não cria um segundo lançamento. |
| RF-06 | Cada comerciante só acessa os seus próprios dados. |

## Requisitos não funcionais

| ID | Requisito | Meta | Origem |
|---|---|---|---|
| RNF-01 | Independência | O serviço de lançamentos continua operando com o consolidado fora do ar | Enunciado |
| RNF-02 | Pico do consolidado | 50 requisições por segundo, com no máximo 5% de perda. Meta de projeto: 0% de perda em operação normal | Enunciado |
| RNF-03 | Disponibilidade de lançamentos | 99,9% (cerca de 43 minutos de indisponibilidade por mês) | Proposta |
| RNF-04 | Latência de leitura do saldo | p95 abaixo de 200 ms | Proposta |
| RNF-05 | Atraso do saldo | p95 de até 5 segundos após o lançamento | Proposta |
| RNF-06 | Durabilidade | Nenhum lançamento aceito é perdido. Todo evento pendente é recuperável a partir da outbox | Proposta |
| RNF-07 | Escalabilidade | Serviços sem estado, com escala horizontal | Proposta |
| RNF-08 | Segurança | Autenticação por token, escopos, TLS, isolamento por comerciante ([detalhes](05-seguranca.md)) | Proposta |
| RNF-09 | Observabilidade | Logs estruturados, métricas, alertas e metas ([detalhes](06-observabilidade.md)) | Proposta |
| RNF-10 | Documentação | Decisões, diagramas e fluxos versionados no repositório | Enunciado |

## Contratos (rascunho)

### API

| Método e caminho | Serviço | Descrição |
|---|---|---|
| `POST /v1/lancamentos` | Lançamentos | Registra um lançamento. Cabeçalho `Idempotency-Key` |
| `POST /v1/lancamentos/{id}/estorno` | Lançamentos | Estorna um lançamento |
| `GET /v1/lancamentos?data=AAAA-MM-DD&filial_id=...` | Lançamentos | Lista os lançamentos do dia |
| `GET /v1/saldos/{data}?filial_id=...` | Consolidado | Retorna o saldo diário |

O comerciante é identificado pelo token, nunca por um parâmetro da chamada.

Corpo do `POST /v1/lancamentos`:

| Campo | Obrigatório | Descrição |
|---|---|---|
| `tipo` | Sim | `DEBITO` ou `CREDITO` |
| `valor_centavos` | Sim | Inteiro maior que zero (R$ 150,00 = `15000`) |
| `data` | Não | `AAAA-MM-DD`. Padrão: hoje, no fuso de São Paulo |
| `filial_id` | Não | Padrão: `matriz` |
| `descricao` | Não | Até 200 caracteres |

Respostas: `201` criado, `200` repetição de uma `Idempotency-Key` já usada (devolve o mesmo lançamento), `401` sem token válido, `403` sem o escopo necessário, `404` não encontrado, `409` estorno já realizado, `422` dados inválidos. O saldo (`GET /v1/saldos/{data}`) devolve zeros para um dia sem movimento.

### Evento publicado

`LancamentoRegistrado`

| Campo | Descrição |
|---|---|
| `event_id` | Identificador único do evento (base da idempotência) |
| `lancamento_id` | Identificador do lançamento |
| `comerciante_id`, `filial_id` | Identificação de quem é o dono do dado |
| `tipo` | `DEBITO` ou `CREDITO` |
| `valor_centavos` | Valor em centavos inteiros |
| `data` | Data do lançamento (fuso de São Paulo) |
| `ocorrido_em` | Momento do registro |
| `versao` | Versão do contrato do evento |

O estorno também gera um `LancamentoRegistrado`, com o tipo oposto, e por isso o consolidado trata os dois casos do mesmo jeito.

## Fora do escopo desta versão

Cadastro de comerciantes e filiais, saldo acumulado entre dias, multimoeda, conciliação bancária e interface web. Veja [evolução futura](08-evolucao-futura-e-transicao.md).
