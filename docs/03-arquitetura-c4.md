# 03. Arquitetura-alvo (C4)

Os diagramas seguem o modelo C4, em quatro níveis de detalhe. Aqui estão os três primeiros, escritos em Mermaid, que o GitHub desenha automaticamente.

## Nível 1: Contexto

```mermaid
flowchart TB
  M["Comerciante<br/>[Pessoa]"] -->|"Registra lançamentos<br/>e consulta o saldo"| SYS["Sistema de Controle<br/>de Fluxo de Caixa<br/>[Sistema de software]"]
  SYS -->|"Valida o token (OAuth2)"| IDP["Provedor de identidade<br/>[Sistema externo]"]
  SYS -->|"Envia logs e métricas"| OBS["Observabilidade<br/>[Sistema externo]"]
  CAD["Cadastro de comerciantes e filiais<br/>[Futuro]"] -.-> SYS
```

## Nível 2: Contêineres

```mermaid
flowchart TB
  M["Comerciante"] -->|HTTPS| GW["API Gateway<br/>valida token, limita taxa, roteia"]
  GW -.->|"valida o token"| IDP["Provedor de identidade<br/>[Externo]"]
  GW --> L["Serviço de Lançamentos<br/>[API REST]"]
  GW --> S["Serviço do Consolidado<br/>[API REST + consumidor]"]
  L -->|"mesma transação"| DBL[("Banco de Lançamentos<br/>PostgreSQL<br/>lançamentos + outbox")]
  P["Publicador<br/>[Worker]"] -->|"lê a outbox"| DBL
  P -->|"publica eventos"| Q{{"Fila de eventos<br/>RabbitMQ"}}
  S -->|"assina e consome"| Q
  S --> DBC[("Banco do Consolidado<br/>PostgreSQL<br/>saldo por dia e filial")]
  L -.->|"logs, métricas, traces"| OBS["Observabilidade<br/>Prometheus, Grafana"]
  S -.-> OBS
  P -.-> OBS
```

### Contêineres

| Contêiner | Responsabilidade | Tecnologia |
|---|---|---|
| API Gateway | Autenticação, limite de taxa, roteamento | Gateway de API (ex.: Kong) |
| Serviço de Lançamentos | Registrar, estornar e consultar lançamentos | API REST |
| Banco de Lançamentos | Fonte da verdade, mais a tabela outbox | PostgreSQL |
| Publicador | Lê eventos pendentes da outbox e publica na fila | Processo de segundo plano |
| Fila de eventos | Guarda os eventos até o consumo | RabbitMQ |
| Serviço do Consolidado | Consome eventos, atualiza e entrega o saldo | API REST + consumidor |
| Banco do Consolidado | Saldos por comerciante, filial e dia, e eventos já processados | PostgreSQL |

## Nível 3: Componentes

### Serviço de Lançamentos

```mermaid
flowchart TB
  API["Controlador REST<br/>valida a entrada e o token"] --> UC["Casos de uso<br/>registrar e estornar"]
  UC --> DOM["Modelo de domínio<br/>Lançamento e suas regras"]
  UC --> REPO["Repositório<br/>grava lançamento e evento<br/>na mesma transação"]
  REPO --> DB[("Banco de Lançamentos")]
  API --> CONS["Consulta de extrato do dia"]
  CONS --> DB
```

### Serviço do Consolidado

```mermaid
flowchart TB
  IN["Consumidor de eventos"] --> UC["Caso de uso<br/>atualizar saldo"]
  UC --> IDEM["Verificação de idempotência<br/>event_id já processado?"]
  UC --> REPO["Repositório de saldo"]
  IDEM --> DB[("Banco do Consolidado")]
  REPO --> DB
  API["Controlador REST<br/>consulta do saldo"] --> REPO
```

Em ambos os serviços, a regra de negócio fica no centro e a tecnologia (REST, banco, fila) nas bordas, como na arquitetura hexagonal. Trocar uma tecnologia não obriga a reescrever a regra.

## Fluxo normal

```mermaid
sequenceDiagram
  actor M as Comerciante
  participant GW as API Gateway
  participant L as Serviço de Lançamentos
  participant DB as Banco de Lançamentos
  participant P as Publicador
  participant Q as Fila (RabbitMQ)
  participant S as Serviço do Consolidado
  M->>GW: POST /v1/lancamentos (token)
  GW->>L: encaminha
  L->>DB: grava lançamento e evento (uma transação)
  L-->>M: 201 Created
  P->>DB: lê eventos pendentes
  P->>Q: publica LancamentoRegistrado
  S->>Q: consome o evento
  S->>S: atualiza o saldo (idempotente)
```

## Fluxo com o consolidado fora do ar

```mermaid
sequenceDiagram
  actor M as Comerciante
  participant L as Serviço de Lançamentos
  participant Q as Fila (RabbitMQ)
  participant S as Serviço do Consolidado
  Note over S: Consolidado indisponível
  M->>L: POST /v1/lancamentos
  L-->>M: 201 Created (segue normal)
  L->>Q: evento fica guardado na fila
  Note over S: Consolidado volta
  S->>Q: consome os eventos acumulados
  S->>S: saldo atualizado sem perdas
```

## Como a arquitetura atende aos requisitos não funcionais

| Requisito | Como é atendido |
|---|---|
| Independência (RNF-01) | Dois serviços, dois bancos, ligação apenas pela fila. O lançamento nunca chama o consolidado |
| Pico de 50 req/s (RNF-02) | Serviços sem estado, ao menos duas réplicas, limite de taxa no gateway, leitura por chave do saldo já calculado |
| Latência (RNF-04) | O saldo é lido pronto, sem recálculo na consulta |
| Durabilidade (RNF-06) | Lançamento e evento são gravados na mesma transação (outbox). Nada se perde entre gravar e avisar |
| Atraso do saldo (RNF-05) | Publicação e consumo contínuos, com alerta para o atraso da fila |

## Cenários de falha

| Falha | Efeito | Comportamento |
|---|---|---|
| Consolidado fora do ar | O saldo fica desatualizado ou indisponível | Lançamentos segue normal. Eventos acumulam na fila e são processados na volta |
| Fila fora do ar | Saldo desatualizado | Lançamentos segue normal. A outbox acumula e o publicador reenvia quando a fila voltar |
| Publicador fora do ar | Saldo desatualizado | A outbox acumula. Alerta pela idade do evento pendente mais antigo |
| Banco de Lançamentos fora do ar | Não aceita lançamentos (responde 503) | É o ponto crítico. Mitigação: banco com alta disponibilidade e backups testados |
| Banco do Consolidado fora do ar | Consulta falha | Eventos permanecem na fila e são reprocessados |
| Gateway fora do ar | Todo o acesso fica indisponível | Ao menos duas réplicas atrás de um balanceador |
| Evento duplicado | Nenhum | Idempotência por `event_id` |
| Eventos fora de ordem | Nenhum | O saldo é uma soma, então a ordem não altera o resultado |
| Mensagem inválida | Seria reprocessada para sempre | Vai para uma fila de mensagens com falha (DLQ) e gera alerta |

## Nota: o que o ambiente local simplifica

O gateway local é um nginx (roteia e limita a taxa), e o provedor de identidade é um serviço de desenvolvimento. A validação do token acontece nos serviços. O desenho-alvo e a tabela de diferenças estão em [05 Segurança](05-seguranca.md). Localmente cada serviço roda com uma única instância. No ambiente-alvo seriam ao menos duas, atrás do gateway.
