# 06. Monitoramento e observabilidade

O objetivo é responder rápido a três perguntas: está funcionando, está lento e o saldo está atualizado?

## Os três pilares

| Pilar | O que é feito |
|---|---|
| **Logs** | Estruturados (JSON), com identificador de correlação em cada requisição e evento. Sem valores sensíveis |
| **Métricas** | Coletadas por serviço, expostas para o Prometheus e exibidas no Grafana |
| **Rastreamento** | O identificador de correlação acompanha a requisição do gateway até o saldo, passando pela fila |

## Metas (SLOs)

| Meta | Valor | Medida |
|---|---|---|
| Disponibilidade de lançamentos | 99,9% | Proporção de requisições com sucesso |
| Latência de leitura do saldo | p95 abaixo de 200 ms | Duração das requisições de consulta |
| Atraso do saldo | p95 de até 5 segundos | Tempo entre o registro do lançamento e a atualização do saldo |
| Perda de requisições no pico | No máximo 5% | Erros por requisição a 50 req/s |

## Métricas principais

**Por serviço (taxa, erros e duração)**
- Requisições por segundo
- Taxa de erros
- Duração (p50, p95, p99)

**Específicas da arquitetura de eventos**
- **Eventos pendentes na outbox** e **idade do evento pendente mais antigo**: mostram se o publicador está atrasado
- **Mensagens na fila** e **atraso do consumidor**: mostram se o consolidado está acompanhando
- **Mensagens na fila de falhas (DLQ)**: devem ser zero
- **Eventos duplicados ignorados**: contador, para entender a frequência de reenvios

**Infraestrutura**
- CPU, memória e conexões de banco por serviço
- Espaço e atraso de replicação do banco

## Alertas

| Alerta | Condição | Gravidade |
|---|---|---|
| Lançamentos indisponível | Taxa de erro acima do limite por alguns minutos | Crítico |
| Publicador atrasado | Evento pendente na outbox há mais de 30 segundos | Alto |
| Consolidado atrasado | Atraso do consumidor acima de 5 segundos de forma sustentada | Alto |
| Fila de falhas com mensagens | Qualquer mensagem na DLQ | Alto |
| Latência alta | p95 de leitura acima de 200 ms | Médio |
| Banco com pouco espaço | Uso acima de 80% | Médio |

Cada alerta aponta para um procedimento curto de resposta ("o que verificar primeiro").

## Verificação de saúde

Cada serviço expõe dois endereços:
- **Vivo (`/health/live`):** o processo está rodando.
- **Pronto (`/health/ready`):** consegue falar com o banco e, quando aplicável, com a fila.

O balanceador usa o segundo para retirar instâncias com problema.

## Painéis sugeridos

1. **Visão geral:** requisições, erros e latência dos dois serviços.
2. **Saúde dos eventos:** outbox, fila, atraso do consumidor e DLQ.
3. **Negócio:** lançamentos por hora e saldo atualizado por comerciante.

## O que ficou como evolução

Rastreamento distribuído completo (OpenTelemetry) com amostragem, alertas baseados no consumo do orçamento de erros e testes sintéticos periódicos.
