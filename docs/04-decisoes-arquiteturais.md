# 04. Decisões arquiteturais

Cada decisão segue o formato: contexto, decisão, alternativas consideradas e consequências.

## Resumo

| ADR | Decisão |
|---|---|
| 001 | Dois serviços separados por capacidade de negócio |
| 002 | Comunicação assíncrona por eventos |
| 003 | Outbox transacional para publicar eventos |
| 004 | RabbitMQ como fila |
| 005 | Um banco PostgreSQL por serviço |
| 006 | Lançamentos imutáveis, com correção por estorno |
| 007 | Sem cache nesta versão, com gatilho de evolução |
| 008 | Autenticação OAuth2 com token JWT no gateway |
| 009 | Consumidor idempotente |
| 010 | Modelo preparado para vários comerciantes e filiais |

---

## ADR-001: Dois serviços separados por capacidade de negócio

**Contexto.** O requisito diz que lançamentos não pode ficar indisponível se o consolidado cair. Isso exige isolamento de falhas.

**Decisão.** Dois serviços, um por domínio de negócio: Lançamentos e Consolidado.

**Alternativas.**
- *Monólito único:* mais simples de operar, mas uma falha no cálculo do consolidado pode derrubar os lançamentos. Não garante o requisito.
- *Monólito modular com dois processos:* melhora o isolamento, mas mantém banco e deploy compartilhados.
- *Muitos microsserviços pequenos:* complexidade operacional sem ganho para este escopo.

**Consequências.** Ganho de isolamento e de escala independente. Custo: dois deploys, comunicação pela rede e consistência eventual entre eles.

---

## ADR-002: Comunicação assíncrona por eventos

**Contexto.** O consolidado precisa saber dos lançamentos sem que o lançamento dependa dele.

**Decisão.** O serviço de lançamentos publica o evento `LancamentoRegistrado`, e o consolidado o consome.

**Alternativas.**
- *Chamada síncrona (REST) do lançamento para o consolidado:* se o consolidado cair, o lançamento falha ou precisa de tratamento especial. Viola o requisito.
- *O consolidado consultar o banco de lançamentos:* acopla os dois pelos dados.

**Consequências.** O lançamento é independente. O saldo pode atrasar alguns segundos (aceito na premissa P4), e é preciso tratar duplicidade (ADR-009).

---

## ADR-003: Outbox transacional

**Contexto.** Gravar o lançamento no banco e publicar o evento na fila são duas operações em sistemas diferentes e não podem ser atômicas. Se uma falhar entre as duas, o sistema fica inconsistente (problema conhecido como *dual write*).

**Decisão.** Gravar o evento em uma tabela `outbox`, **na mesma transação** do lançamento. Um publicador separado lê a outbox e publica na fila.

**Alternativas.**
- *Publicar direto após gravar:* se o processo cair no meio, o evento se perde.
- *Transação distribuída (2PC):* complexa e pouco suportada por filas.
- *Captura de mudanças no log do banco (CDC):* viável, mas exige mais infraestrutura. Fica como evolução.

**Consequências.** Garante que todo lançamento gera um evento, e vice-versa. A entrega é *pelo menos uma vez*, então pode haver duplicatas, tratadas no ADR-009. A tabela outbox precisa de limpeza periódica.

---

## ADR-004: RabbitMQ como fila

**Contexto.** O volume máximo é de 50 requisições por segundo.

**Decisão.** RabbitMQ.

**Alternativas.**
- *Kafka:* excelente para grande volume e reprocessamento de histórico, mas é exagero aqui e mais difícil de operar.
- *Serviço gerenciado de fila (ex.: SQS):* ótimo em nuvem, mas dificulta rodar localmente.

**Consequências.** Simples, bem conhecido e suficiente. Se o volume crescer em ordens de grandeza, reavaliar (ver [evolução futura](08-evolucao-futura-e-transicao.md)).

---

## ADR-005: Um banco PostgreSQL por serviço

**Contexto.** Cada serviço precisa ser dono dos seus dados para ser independente.

**Decisão.** Dois bancos PostgreSQL separados. Nenhum serviço lê o banco do outro.

**Alternativas.**
- *Banco único compartilhado:* simples, mas cria acoplamento e um ponto único de falha.
- *Bancos de tipos diferentes:* sem necessidade para estes dados, que são transacionais.

**Consequências.** Independência de falhas e de evolução. Custo: dois bancos para operar.

---

## ADR-006: Lançamentos imutáveis, com estorno

**Contexto.** Registros financeiros precisam de histórico confiável.

**Decisão.** Um lançamento nunca é editado nem apagado. Erros são corrigidos por um **estorno**, um novo lançamento de tipo oposto que referencia o original.

**Alternativas.** Permitir edição e exclusão: mais simples para o usuário, mas destrói a trilha de auditoria e complica o saldo.

**Consequências.** Auditoria completa e saldo previsível. O estorno gera um evento igual aos demais.

---

## ADR-007: Sem cache nesta versão

**Contexto.** A leitura do saldo precisa suportar 50 requisições por segundo.

**Decisão.** Não usar cache agora. O saldo já é gravado pré-calculado e lido por chave (comerciante, filial, data), o que atende o volume com folga.

**Alternativas.** Cache em memória (ex.: Redis) à frente do banco: reduz a carga de leitura, mas adiciona um componente, a invalidação e mais pontos de falha, sem necessidade comprovada.

**Gatilho para evolução.** Introduzir cache na leitura do saldo se o p95 passar de 200 ms ou se o volume crescer com mais comerciantes e filiais, **invalidando o cache a cada evento processado**.

**Consequências.** Arquitetura mais simples agora, com um caminho claro de evolução.

---

## ADR-008: OAuth2 com JWT no gateway

**Contexto.** Os serviços precisam saber quem chama e o que essa pessoa pode ver.

**Decisão.** Um provedor de identidade externo emite tokens JWT (OAuth2). O gateway valida o token, e os serviços usam o identificador do comerciante contido nele.

**Alternativas.** Chave de API fixa (mais simples, porém sem expiração nem escopos) e autenticação própria (reinventar um componente sensível).

**Consequências.** Padrão de mercado, com escopos e expiração. Depende de um provedor de identidade. No ambiente local ele é simulado por um serviço de desenvolvimento (ver [segurança](05-seguranca.md)). Detalhes em [segurança](05-seguranca.md).

---

## ADR-009: Consumidor idempotente

**Contexto.** A entrega por fila é "pelo menos uma vez", e o mesmo evento pode chegar duas vezes.

**Decisão.** O consolidado registra os `event_id` já processados e ignora repetições. A verificação e a atualização do saldo acontecem **na mesma transação**.

**Alternativas.** Confiar que não haverá duplicatas (perigoso) ou tentar entrega "exatamente uma vez" (cara e raramente garantida na prática).

**Consequências.** Reprocessar é seguro. Como o saldo é uma soma, a ordem de chegada dos eventos também não altera o resultado.

---

## ADR-010: Modelo preparado para vários comerciantes e filiais

**Contexto.** O produto pode crescer com mais comerciantes e filiais.

**Decisão.** Todo lançamento, evento e saldo carrega `comerciante_id` e `filial_id`. O saldo tem como chave única (comerciante, filial, data). O token define o comerciante, e o serviço só entrega dados do dono do token.

**Alternativas.** Construir o cadastro e a gestão multi-comerciante agora: aumenta o escopo e o risco sem necessidade imediata.

**Consequências.** Crescer vira cadastro, não reescrita. O cadastro em si fica no roadmap.
