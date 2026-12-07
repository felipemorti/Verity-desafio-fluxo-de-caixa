# 07. Estimativa de custos

> **Aviso:** os valores abaixo são **ordens de grandeza** para dimensionar a solução, não uma cotação. Devem ser validados na calculadora do provedor escolhido antes de qualquer compromisso. A nuvem de referência é a AWS, mas a arquitetura não depende dela.

## Licenças

Todos os componentes principais são de código aberto, sem custo de licença: PostgreSQL, RabbitMQ, Prometheus, Grafana e um gateway de API como o Kong (edição aberta). O custo está na infraestrutura e na operação, não em licenças.

## Componentes que geram custo

| Componente | Opção de referência (AWS) |
|---|---|
| Serviços (Lançamentos, Consolidado, Publicador, Gateway) | Contêineres gerenciados (ECS com Fargate), ao menos duas réplicas |
| Bancos de dados (dois) | PostgreSQL gerenciado (RDS), em alta disponibilidade |
| Fila | RabbitMQ gerenciado (Amazon MQ) |
| Provedor de identidade | Serviço gerenciado (ex.: Cognito) |
| Observabilidade | Prometheus e Grafana gerenciados, ou CloudWatch |
| Rede e saída de dados | Balanceador, tráfego de saída |

## Cenários

| Cenário | Premissa de uso | Ordem de grandeza mensal |
|---|---|---|
| **A. Inicial** | 1 comerciante, centenas de lançamentos por dia | US$ 150 a 300 |
| **B. Crescimento** | 100 comerciantes, dezenas de milhares de lançamentos por dia | US$ 400 a 800 |
| **C. Escala** | 1.000 comerciantes, picos de 50 req/s no consolidado | US$ 1.200 a 2.500 |

### O que mais pesa

1. **Bancos de dados em alta disponibilidade** e a **fila gerenciada** costumam ser a maior parte da fatura nos cenários menores.
2. **Réplicas dos serviços** crescem com o volume, mas são baratas por unidade.
3. **Observabilidade** cresce com o volume de logs, e a retenção precisa ser definida desde o início.

## Alavancas para reduzir custo

- Ajustar o tamanho dos recursos ao uso real (rightsizing).
- Desligar ambientes de teste fora do horário comercial.
- Reservar capacidade apenas para a carga estável (bancos e fila), mantendo o resto sob demanda.
- Definir retenção de logs e métricas, e mover dados antigos para armazenamento mais barato.
- Limpar a tabela outbox e as mensagens antigas com rotina periódica.

## Como acompanhar

Marcar todos os recursos por serviço e ambiente, medir o **custo por lançamento processado** e revisar mensalmente. Se a fatura cresce, mas o custo por lançamento cai, a operação está mais eficiente.

## Custo da alternativa

Um monólito com um único banco seria mais barato, mas **não atende ao requisito de independência** entre lançamentos e consolidado. O custo adicional de dois serviços e dois bancos é o preço do isolamento de falhas exigido.
