# 08. Evolução futura e arquitetura de transição

## O que eu gostaria de ter implementado

Itens deixados de fora de propósito, para manter o foco no que o enunciado exige.

| Item | Por que ficou de fora | Gatilho para fazer |
|---|---|---|
| Cadastro de comerciantes e filiais, com perfis de acesso | Fora do escopo inicial (um comerciante). O modelo já está preparado (ADR-010) | Segundo comerciante |
| Cache na leitura do saldo | Não é necessário para 50 req/s (ADR-007) | p95 acima de 200 ms ou crescimento de volume |
| Saldo acumulado entre dias | O enunciado pede o saldo diário (premissa P7) | Pedido do negócio |
| Consolidado por filial e por rede | Depende do cadastro | Várias filiais por comerciante |
| Particionamento por comerciante (fila e banco) | Sem volume que justifique | Crescimento de ordens de grandeza |
| Captura de mudanças no log do banco (CDC) no lugar do publicador | Mais infraestrutura sem ganho agora | Exigência de menor atraso ou menos carga no banco |
| Autenticação mútua (mTLS) entre serviços | Camada extra de segurança | Ambiente com requisitos regulatórios maiores |
| Teste de carga automatizado no pipeline | Tempo limitado | Antes de qualquer lançamento em produção |
| Conciliação bancária e importação de extratos | Escopo adicional | Pedido do negócio |

## Roadmap sugerido

1. **Curto prazo:** cadastro de comerciantes e filiais, teste de carga no pipeline, painéis e alertas completos.
2. **Médio prazo:** cache de leitura (com o gatilho do ADR-007), saldo acumulado e consolidado por rede de filiais.
3. **Longo prazo:** particionamento por comerciante, CDC e novas integrações (conciliação bancária).

## Arquitetura de transição

Esta solução é nova (*greenfield*), então **não há legado a migrar** e a arquitetura de transição não é obrigatória. Se o comerciante já controla o caixa em uma planilha ou em um sistema antigo, a transição seguiria a mesma lógica de migração gradual:

```mermaid
flowchart LR
  A["Fase 1: importação inicial<br/>do histórico (carga única)"] --> B["Fase 2: execução em paralelo<br/>mesmos lançamentos nos dois,<br/>comparando os saldos"]
  B --> C["Fase 3: virada<br/>o novo sistema vira a fonte da verdade"]
  C --> D["Fase 4: desligamento<br/>do controle antigo"]
```

| Fase | O que acontece | Como se valida |
|---|---|---|
| 1. Importação inicial | O histórico é carregado como lançamentos, com o evento correspondente | Saldos por dia batem com o sistema antigo |
| 2. Paralelo | O comerciante usa os dois por um período | Diferenças de saldo são investigadas e zeradas |
| 3. Virada | O novo sistema passa a ser a fonte da verdade | Nenhuma divergência por um período combinado |
| 4. Desligamento | O controle antigo é desligado, com critério definido desde o início | Backup do antigo guardado e acesso somente leitura |

O risco clássico é **nunca desligar o antigo**, e por isso o critério de desligamento é definido antes do início da transição.
