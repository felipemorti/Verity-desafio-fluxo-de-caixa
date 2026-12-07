# 02. Domínios e capacidades de negócio

## Contexto

**Gestão de fluxo de caixa do comerciante.** O valor para o negócio é saber, a qualquer momento, quanto entrou, quanto saiu e qual é o saldo do dia.

## Mapa de capacidades

| Capacidade | O que faz | Domínio |
|---|---|---|
| Registrar lançamento | Aceita um débito ou crédito e o torna oficial | Lançamentos |
| Estornar lançamento | Corrige um erro sem apagar o histórico | Lançamentos |
| Consultar extrato do dia | Lista os lançamentos de uma data | Lançamentos |
| Calcular o saldo diário | Soma créditos e débitos de cada dia | Consolidação |
| Disponibilizar o saldo | Entrega o saldo consolidado para consulta | Consolidação |
| Autenticar e autorizar | Garante quem acessa e o que pode ver | Acesso e identidade |
| Monitorar a operação | Logs, métricas e alertas | Observabilidade |
| Cadastrar comerciantes e filiais | Mantém quem usa o sistema | Cadastro (futuro) |

## Domínios

| Domínio | Tipo | Responsabilidade | Dono dos dados | Serviço |
|---|---|---|---|---|
| **Lançamentos** | Núcleo | Fonte da verdade dos débitos e créditos | Lançamentos e eventos pendentes | Serviço de Lançamentos |
| **Consolidação** | Núcleo | Visão derivada: saldo por dia | Saldos diários | Serviço do Consolidado |
| Acesso e identidade | Genérico | Identidade e permissões | Usuários e tokens | Provedor de identidade externo |
| Observabilidade | Genérico | Visibilidade operacional | Logs e métricas | Plataforma de monitoramento |
| Cadastro | Apoio (futuro) | Comerciantes e filiais | Cadastro | A definir |

A divisão em **dois serviços** nasce da divisão em **dois domínios de negócio**, e não de uma preferência tecnológica. Os dois têm razões diferentes para mudar e exigências diferentes de disponibilidade: lançamentos precisa estar sempre no ar, e o consolidado pode atrasar alguns segundos.

## Relação entre os domínios (mapa de contexto)

```mermaid
flowchart LR
  L["Lançamentos<br/>(núcleo, upstream)"] -->|"evento LancamentoRegistrado<br/>(publicar e assinar)"| S["Consolidação<br/>(núcleo, downstream)"]
  A["Acesso e identidade<br/>(genérico)"] -.-> L
  A -.-> S
  O["Observabilidade<br/>(genérico)"] -.-> L
  O -.-> S
  K["Cadastro<br/>(futuro)"] -.-> L
```

- **Lançamentos é upstream.** Ele define o contrato do evento, e o Consolidado se adapta a ele.
- **O contrato do evento é a única ligação** entre os dois domínios. Nenhum acessa o banco do outro.

## Linguagem comum

| Termo | Significado |
|---|---|
| Lançamento | Registro de um débito ou crédito, imutável |
| Estorno | Novo lançamento de tipo oposto que anula outro, sem apagá-lo |
| Saldo diário | Créditos menos débitos de um dia, por comerciante e filial |
| Consolidado | Visão derivada dos lançamentos, atualizada por eventos |
| Comerciante, Filial | Dono do dado e unidade dentro do comerciante |

## Agregados

| Agregado | Raiz | Regras que protege |
|---|---|---|
| Lançamento | Lançamento | Valor maior que zero, tipo válido, imutável, estornado no máximo uma vez |
| Saldo diário | Saldo (comerciante, filial, data) | Soma consistente com os eventos processados, sem processar o mesmo evento duas vezes |

## O que não foi dividido, e por quê

Não criei um serviço para o estorno, outro para o extrato e outro para o saldo. Dividir demais cria complexidade operacional (mais deploys, mais falhas de rede) sem ganho para este escopo. A fronteira foi traçada onde os requisitos de disponibilidade realmente diferem.
