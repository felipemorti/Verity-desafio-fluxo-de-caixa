# 09. Uso de IA

Este projeto foi desenvolvido com apoio de uma ferramenta de IA (Claude, da Anthropic). Este documento registra onde ela foi usada, para quê, e o que foi decisão e revisão do autor.

## Resumo

| Etapa | Como usei IA | O que decidi e revisei eu |
|---|---|---|
| Requisitos e premissas | Rascunho dos requisitos funcionais e não funcionais e das metas | Confirmei cada premissa. Acrescentei que o produto pode crescer com mais comerciantes e filiais, o que gerou a premissa P1 e a ADR-010 |
| Domínios e capacidades | Proposta de divisão em domínios e agregados | Validei a divisão por capacidade de negócio |
| Arquitetura e diagramas C4 | Rascunho dos diagramas e dos fluxos | Revisei os níveis de contexto e contêineres. Defini o escopo de cada diagrama |
| Decisões arquiteturais | Alternativas e consequências de cada decisão | Escolhi e aprovei as decisões. Pedi que o cache ficasse registrado como evolução futura, com gatilho (ADR-007) |
| Segurança, observabilidade e custos | Rascunho dos critérios, métricas e cenários | Revisei os critérios. Os valores de custo são ordens de grandeza a validar na calculadora do provedor |
| Código e testes | Geração do código (Python), dos testes automatizados e dos scripts de demonstração e de carga, com a arquitetura já definida por mim | Executei tudo localmente com Docker (demonstração, testes, queda do consolidado e teste de carga), conferi os resultados e revisei o fluxo ([evidências](10-evidencias.md)) |
| Publicação no repositório | Orientação passo a passo | Criei a conta e o repositório e publiquei os arquivos |

## Como trabalhei com a IA

1. Expliquei o desafio e o meu perfil: arquiteto de soluções sem experiência prática em desenvolvimento.
2. Discuti as decisões antes de documentá-las, e ajustei o rumo quando discordei ou quis acrescentar algo.
3. Revisei o material gerado, e as decisões e justificativas são minhas para explicar e defender.
4. Utilizei a IA como ferramenta para celeridade e clareza no desafio, não subititui em nenhum momento a minha expeciência e conhecimento.

## Limites

- A IA gera rascunhos que podem conter erros, e por isso tudo foi revisado por mim.
- As estimativas de custo não são cotação.
- Qualquer parte do código gerada por IA está indicada no README, com as instruções de como executá-la.
