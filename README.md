# Controle de Fluxo de Caixa

Desafio técnico para a vaga de Arquiteto de Soluções.
Autor: Felipe Manoel Pinheiro da Silva

## O problema

Um comerciante precisa controlar o seu fluxo de caixa diário com lançamentos (débitos e créditos) e consultar o saldo diário consolidado.

## A solução em uma frase

Dois serviços independentes, **Lançamentos** e **Consolidado**, que se comunicam por eventos. Assim, o controle de lançamentos continua disponível mesmo que o consolidado esteja fora do ar.

## Visão geral

```mermaid
flowchart LR
  C["Comerciante"] -->|HTTPS| GW["API Gateway"]
  GW --> L["Serviço de Lançamentos"]
  GW --> S["Serviço do Consolidado"]
  L --> DBL[("Banco de Lançamentos<br/>lançamentos + outbox")]
  DBL --> P["Publicador da outbox"]
  P --> Q{{"Fila de eventos<br/>RabbitMQ"}}
  Q --> S
  S --> DBC[("Banco do Consolidado")]
```

Detalhes completos em [docs/03-arquitetura-c4.md](docs/03-arquitetura-c4.md).

## Requisitos não funcionais principais

| Requisito | Meta | Origem |
|---|---|---|
| Independência | Lançamentos funciona com o consolidado fora do ar | Enunciado |
| Pico do consolidado | 50 requisições por segundo, com até 5% de perda | Enunciado |
| Disponibilidade de lançamentos | 99,9% | Proposta |
| Latência de leitura do saldo | p95 abaixo de 200 ms | Proposta |
| Atraso do saldo | até 5 segundos (consistência eventual) | Proposta |

## Como executar localmente

### O que você precisa

Apenas o **Docker Desktop** (inclui o Docker Compose). Não é necessário instalar Python, banco de dados ou fila.

Os comandos abaixo funcionam no PowerShell (Windows), no Terminal (Mac) e no Linux. Execute-os **dentro da pasta do projeto**.

### 1. Subir o ambiente

```bash
docker compose up --build -d
```

A primeira vez demora alguns minutos, porque as imagens são baixadas e construídas. Depois, confira se tudo está de pé:

```bash
docker compose ps
```

Os serviços `lancamentos`, `publicador`, `consolidado`, `idp-dev`, `gateway`, `rabbitmq` e os dois bancos devem aparecer com o estado `running` (os bancos e o RabbitMQ também com `healthy`). Aguarde cerca de um minuto após o `up`, até o RabbitMQ ficar `healthy`.

A única porta de entrada da solução é `http://localhost:8080`. O painel do RabbitMQ fica em `http://localhost:15672` (usuário `guest`, senha `guest`).

### 2. Ver a solução funcionando (demonstração automática)

```bash
docker compose run --rm demo
```

O script percorre o fluxo completo e verifica cada passo: segurança, registro de lançamentos, idempotência, saldo consolidado, estorno e isolamento entre comerciantes. No fim, mostra `RESULTADO: todas as verificações passaram.`

### 3. Rodar os testes automatizados

```bash
docker compose run --rm testes
```

São testes das regras de negócio, da API, da outbox, da idempotência e do fluxo ponta a ponta, usando SQLite e uma fila em memória. Não dependem do ambiente acima estar no ar.

### 4. Provar a independência entre os serviços (requisito principal)

Com o ambiente no ar, no PowerShell:

```powershell
# 1. Obter um token
$token = (Invoke-RestMethod -Method Post -Uri http://localhost:8080/auth/token -ContentType "application/json" -Body '{"client_id":"comerciante-001","client_secret":"segredo-001"}').access_token
$h = @{ Authorization = "Bearer $token" }

# 2. Derrubar o consolidado
docker compose stop consolidado

# 3. Registrar um lançamento: continua funcionando
Invoke-RestMethod -Method Post -Uri http://localhost:8080/v1/lancamentos -Headers $h -ContentType "application/json" -Body '{"tipo":"CREDITO","valor_centavos":2500,"filial_id":"teste-queda"}'

# 4. Religar o consolidado e aguardar alguns segundos
docker compose start consolidado
Start-Sleep -Seconds 10

# 5. O lançamento feito durante a queda aparece no saldo
$dia = (Get-Date).ToString("yyyy-MM-dd")
Invoke-RestMethod -Uri "http://localhost:8080/v1/saldos/${dia}?filial_id=teste-queda" -Headers $h
```

No passo 3, o lançamento é aceito mesmo com o consolidado parado. No passo 5, o saldo mostra `saldo_centavos: 2500`: o evento ficou guardado na fila e foi processado na volta.

### 5. Teste de carga do consolidado (50 requisições por segundo)

```bash
docker compose run --rm demo python teste_carga.py --rps 50 --segundos 20
```

Mostra o total de requisições, a perda (meta: no máximo 5%) e a latência (p50, p95 e p99).

### 6. Métricas (opcional)

Os serviços expõem métricas no formato Prometheus (rotas internas `/metrics`). Para subir o Prometheus em `http://localhost:9090`:

```bash
docker compose --profile observabilidade up -d
```

### Encerrar e limpar

```bash
docker compose down        # para tudo, mantém os dados
docker compose down -v     # para tudo e apaga os dados
```

### Se algo não funcionar

| Sintoma | O que fazer |
|---|---|
| `docker compose ps` mostra algo reiniciando | Aguarde um minuto e rode de novo. Os serviços esperam o banco e a fila ficarem prontos |
| A demonstração diz que o sistema não ficou pronto | Veja os registros: `docker compose logs consolidado` (ou `lancamentos`, `publicador`, `gateway`) |
| Porta 8080 ou 15672 em uso | Feche o programa que usa a porta, ou mude a porta no `docker-compose.yml` |
| Quero recomeçar do zero | `docker compose down -v` e depois `docker compose up --build -d` |

## API

Todas as chamadas passam pelo gateway em `http://localhost:8080` e exigem um token (`Authorization: Bearer ...`), exceto a emissão do token.

| Método e caminho | Descrição | Escopo |
|---|---|---|
| `POST /auth/token` | Emite um token de desenvolvimento (`client_id` e `client_secret`) | — |
| `POST /v1/lancamentos` | Registra um lançamento. Cabeçalho opcional `Idempotency-Key` | `lancamentos:escrita` |
| `POST /v1/lancamentos/{id}/estorno` | Estorna um lançamento | `lancamentos:escrita` |
| `GET /v1/lancamentos/{id}` | Consulta um lançamento | `lancamentos:leitura` |
| `GET /v1/lancamentos?data=AAAA-MM-DD&filial_id=...` | Lista os lançamentos do dia | `lancamentos:leitura` |
| `GET /v1/saldos/{data}?filial_id=...` | Saldo diário consolidado | `saldo:leitura` |

Exemplo de corpo para registrar um lançamento (R$ 150,00 de crédito):

```json
{ "tipo": "CREDITO", "valor_centavos": 15000, "descricao": "Venda", "filial_id": "matriz" }
```

Os comerciantes de demonstração são `comerciante-001` (segredo `segredo-001`) e `comerciante-002` (segredo `segredo-002`). O comerciante é sempre identificado pelo token, nunca por um parâmetro, e cada um só enxerga os seus próprios dados. O contrato completo está em [docs/01-requisitos.md](docs/01-requisitos.md).

## O que é simplificado no ambiente local

O ambiente local sobe com um único comando, então alguns componentes do desenho-alvo são simplificados:

| Desenho-alvo | Ambiente local |
|---|---|
| Provedor de identidade externo | Serviço `idp-dev`, só para desenvolvimento |
| Gateway que valida o token | nginx que roteia e limita a taxa. Os serviços validam o token |
| Ao menos duas réplicas por serviço | Uma instância de cada |
| Serviços gerenciados em nuvem | Contêineres de PostgreSQL e RabbitMQ |

A tabela completa está em [docs/05-seguranca.md](docs/05-seguranca.md).

## Estrutura do repositório

```
README.md
docker-compose.yml
docs/                    documentação do projeto (requisitos, domínios, C4, decisões, ...)
lancamentos/             Serviço de Lançamentos e o Publicador da outbox
consolidado/             Serviço do Consolidado (API + consumidor de eventos)
idp-dev/                 Provedor de identidade apenas para desenvolvimento
gateway/                 Configuração do nginx
demo/                    Demonstração automática e teste de carga
testes/                  Testes automatizados
prometheus/              Configuração opcional de métricas
```

## Documentação

| Documento | Conteúdo |
|---|---|
| [01 Requisitos](docs/01-requisitos.md) | Premissas, requisitos funcionais e não funcionais, contratos |
| [02 Domínios e capacidades](docs/02-dominios-e-capacidades.md) | Mapa de capacidades de negócio e domínios |
| [03 Arquitetura C4](docs/03-arquitetura-c4.md) | Diagramas de contexto, contêineres e componentes, fluxos e falhas |
| [04 Decisões arquiteturais](docs/04-decisoes-arquiteturais.md) | Alternativas, critérios e justificativas |
| [05 Segurança](docs/05-seguranca.md) | Critérios de segurança para consumo dos serviços |
| [06 Observabilidade](docs/06-observabilidade.md) | Métricas, logs, alertas e metas |
| [07 Custos](docs/07-custos.md) | Estimativa de infraestrutura e licenças |
| [08 Evolução e transição](docs/08-evolucao-futura-e-transicao.md) | Roadmap e arquitetura de transição |
| [09 Uso de IA](docs/09-uso-de-ia.md) | Onde e como a IA foi usada, e o que foi decisão do autor |
| [10 Evidências](docs/10-evidencias.md) | Resultados reais da execução: demonstração, testes, queda do consolidado e carga |

## Decisões principais

1. **Dois serviços separados por capacidade de negócio**, cada um com o seu banco.
2. **Comunicação por eventos**, com **outbox transacional**, para que gravar e avisar nunca fiquem inconsistentes.
3. **Consumidor idempotente**, para que mensagens duplicadas não alterem o saldo. Como o saldo é uma soma, a ordem de chegada também não importa.
4. **Lançamentos imutáveis**: correções são feitas por estorno.
5. **Sem cache nesta versão**, com um gatilho definido para introduzi-lo (ver ADR-007).

## Evoluções futuras

Cadastro de comerciantes e filiais, cache na leitura do saldo, saldo acumulado entre dias, reconciliação periódica, CDC no lugar do publicador, mTLS entre serviços e multirregião. A lista completa, com o gatilho de cada item, está em [docs/08-evolucao-futura-e-transicao.md](docs/08-evolucao-futura-e-transicao.md).

## Limitações conhecidas desta versão

- O esquema do banco é criado na inicialização dos serviços. Em um ambiente real seria usada uma ferramenta de migração.
- As dependências são fixadas por faixas de versão, sem arquivo de bloqueio.
- Os módulos de banco, autenticação e observabilidade são pequenos e estão duplicados nos dois serviços, de propósito, para mantê-los independentes. Uma biblioteca interna compartilhada seria a evolução natural.
- Entrega pelo menos uma vez: um evento pode ser publicado duas vezes se o publicador cair entre publicar e registrar. O consumidor é idempotente, então isso não altera o saldo.

## Uso de IA

Ferramentas de IA foram usadas neste projeto, inclusive na geração do código e dos testes. O que foi gerado, o que foi decidido e o que foi revisado pelo autor está descrito em [docs/09-uso-de-ia.md](docs/09-uso-de-ia.md).
