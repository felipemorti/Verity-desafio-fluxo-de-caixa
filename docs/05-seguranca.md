# 05. Segurança

Critérios de segurança para o consumo (integração) dos serviços e para a proteção dos dados.

## Princípios

- **Nenhuma confiança implícita:** toda chamada é autenticada e autorizada.
- **Menor privilégio:** cada cliente recebe só os escopos de que precisa.
- **Defesa em camadas:** gateway, serviços e dados protegem de forma independente.

## Autenticação e autorização

| Critério | Decisão |
|---|---|
| Padrão | OAuth2 com tokens JWT emitidos por um provedor de identidade externo |
| Validação | O gateway valida assinatura, validade e emissor do token. Os serviços revalidam o necessário |
| Escopos | `lancamentos:escrita`, `lancamentos:leitura`, `saldo:leitura` |
| Comerciante | Vem do token, nunca de um parâmetro. Evita que um comerciante peça dados de outro |
| Integração entre sistemas | Fluxo *client credentials*, com credencial própria por sistema cliente |
| Validade do token | Curta (minutos), com renovação |

## Isolamento por comerciante

Toda consulta filtra por `comerciante_id` obtido do token. Um comerciante nunca vê os lançamentos ou o saldo de outro, mesmo conhecendo o identificador de um registro.

## Proteção do tráfego

| Critério | Decisão |
|---|---|
| Em trânsito | TLS 1.2 ou superior em todas as conexões externas. Recomendado também entre serviços |
| Limite de taxa | Aplicado no gateway, por cliente, protegendo contra abuso e picos acima do esperado |
| Tamanho das requisições | Limite máximo de corpo de requisição |
| Validação de entrada | Tipos, faixas de valor e formatos validados antes de qualquer processamento |
| Idempotência | `Idempotency-Key` no registro de lançamentos, para repetições seguras |

## Proteção dos dados

| Critério | Decisão |
|---|---|
| Em repouso | Criptografia dos bancos e dos backups |
| Segredos | Fora do código e do repositório, em variáveis de ambiente ou cofre de segredos |
| Minimização | Só se guarda o necessário. Descrições de lançamento não devem conter dados pessoais sensíveis |
| LGPD | Dados do comerciante tratados com base legal e acesso restrito, com registro de quem acessou |

## Auditoria

- Lançamentos imutáveis, com estorno, preservam a trilha completa.
- Logs de acesso registram quem chamou, qual operação e o resultado, sem expor valores sensíveis.
- Cada requisição carrega um identificador de correlação.

## Proteção contra ameaças comuns

| Ameaça | Mitigação |
|---|---|
| Acesso a dados de outro comerciante | Filtro por comerciante vindo do token |
| Injeção (SQL e similares) | Consultas parametrizadas e validação de entrada |
| Abuso e negação de serviço | Limite de taxa e limite de tamanho no gateway |
| Roubo de credenciais | Tokens de vida curta, segredos fora do código |
| Reenvio malicioso de requisições | Chave de idempotência e expiração do token |
| Dependências vulneráveis | Varredura automática de dependências e imagens |

## O que ficou como evolução

Autenticação mútua (mTLS) entre os serviços, rotação automática de segredos, assinatura dos eventos na fila e testes de intrusão periódicos.

## Ambiente local versus ambiente-alvo

Para o ambiente local funcionar com um único comando, alguns componentes são simplificados. Os critérios acima descrevem o ambiente-alvo.

| Aspecto | Ambiente-alvo | Ambiente local deste repositório |
|---|---|---|
| Provedor de identidade | Serviço externo (ex.: Keycloak, Cognito) | Serviço `idp-dev`, só para desenvolvimento, que emite tokens JWT |
| Validação do token | No gateway e revalidada nos serviços | Nos serviços (o nginx local só roteia e limita a taxa) |
| Assinatura do token | Chave assimétrica do provedor | Segredo compartilhado (HS256), definido no `docker-compose.yml` |
| Segredos | Cofre de segredos | Variáveis de ambiente no `docker-compose.yml` (valores de desenvolvimento) |
| TLS | Obrigatório | Não usado localmente |

Os segredos do `docker-compose.yml` são valores de demonstração e **não devem ser reutilizados** em nenhum outro ambiente.
