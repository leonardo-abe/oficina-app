# RFC-003: Estratégia de autenticação e autorização

| | |
|---|---|
| Status | Aceita |
| Data | 2026-12-13 (revisada em 2026-12-14 para incluir o login do funcionário) |
| Escopo | `oficina-lambda-auth`, `oficina-app` |

## Contexto

O sistema tem dois públicos:

- **Cliente da oficina**: consulta as próprias ordens de serviço e aprova ou reprova
  orçamentos. A Fase 3 pede que ele se autentique **pelo CPF**, numa **Function
  serverless** que valida o CPF, confere se o cliente existe e está ativo e devolve um
  JWT.
- **Funcionário** (`ADMIN`, `ATENDENTE`, `MECANICO`): opera o sistema. Na Fase 2 ele fazia
  login com e-mail e senha numa rota da própria API.

As rotas sensíveis precisam ser protegidas no **API Gateway**, antes de chegar ao
cluster.

## Proposta

### Emissão do token: só nas Functions

| Rota no API Gateway | Function | Entrada | Validações | Token emitido |
|---|---|---|---|---|
| `POST /auth/cliente` | `auth-cpf` | `{"cpf": "..."}` | formato e dígitos verificadores do CPF; cliente existe no RDS; cliente `ativo` | `{sub: cliente_id, perfil: CLIENTE, exp}` |
| `POST /auth/funcionario` | `auth-funcionario` | `{"email": "...", "senha": "..."}` | funcionário existe e está ativo; senha confere com o hash bcrypt | `{sub: usuario_id, perfil: ADMIN/ATENDENTE/MECANICO, exp}` |

- Os tokens são **JWT HS256**, com validade de 60 minutos.
- O segredo de assinatura vem do secret `JWT_SECRET_KEY` do environment no GitHub. O
  Terraform o grava no **SSM Parameter Store** (`SecureString`), e a Function o lê em
  tempo de execução, sem variável de ambiente. O valor também fica no state do
  Terraform, que está num bucket S3 privado e criptografado.
- A API **não emite tokens**. Ela só os valida.

### Validação: duas camadas

1. **No API Gateway**, por um **Lambda authorizer** (payload 2.0, resposta simples, cache
   de 5 minutos por token). Token ausente, adulterado ou expirado volta 401 sem chegar ao
   cluster.
2. **Na API**, que valida o token de novo e aplica a autorização fina:
   - o perfil exigido pela rota (por exemplo, só `MECANICO` registra diagnóstico);
   - nas rotas do cliente, se a OS pertence ao `sub` do token.

A segunda validação existe porque a API não deve confiar no que chega pela rede, mesmo
atrás de um NLB interno (defesa em profundidade). Ela também mantém a API correta se for
exposta por outro caminho no futuro.

### Proteções contra abuso

- **Throttling** nas rotas de login: 5 requisições por segundo, rajada de 10. Nas demais
  rotas: 50 por segundo, rajada de 100.
- **Resposta genérica**: CPF não cadastrado e cliente inativo recebem o mesmo 401. E-mail
  inexistente, funcionário inativo e senha errada também.
- **Tempo constante no login do funcionário**: quando o e-mail não existe, a Function
  compara a senha com um hash descartável, para que o tempo de resposta não revele quais
  e-mails estão cadastrados.
- **Métrica de tentativas** (`oficina.auth.tentativas`, com o resultado como tag) no
  Datadog, para identificar ataques de força bruta.

### Ambiente local

Sem API Gateway nem Functions na máquina do desenvolvedor, o script
`scripts/gerar_token.py` gera um token no mesmo formato, assinado com o segredo do
`.env`. Na AWS o segredo só existe no SSM, então o script não tem uso lá.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Login do funcionário continuar na API** | Funciona, mas deixa dois emissores de token com regras diferentes. Ter um único ponto que emite tokens simplifica auditoria, throttling e métricas. Ver [ADR-002](../adr/ADR-002-login-100-serverless.md). |
| **Amazon Cognito** | É o caminho natural para um sistema real, mas o login só com CPF, sem senha, exige um fluxo de autenticação customizado (Custom Auth Challenge) com três Lambdas de gatilho, e o enunciado pede explicitamente uma Function que faça a validação. Fica como evolução, principalmente para os funcionários. |
| **Validar o JWT só na API** (sem authorizer) | Requisições inválidas chegariam ao cluster e consumiriam recursos. O enunciado pede a proteção no gateway. |
| **Authorizer JWT nativo do API Gateway** | Exige um emissor OIDC com JWKS público (chave assimétrica). Com HS256 e segredo compartilhado, só o Lambda authorizer serve. |
| **RS256 (chave assimétrica)** | Mais seguro, porque só as Functions teriam a chave privada e a API ficaria só com a pública. Fica como evolução. Hoje o segredo HS256 é o mesmo nas Functions e na API, guardado no SSM e nos secrets dos environments do GitHub. |

## Consequências

- A tabela `usuarios` passa a ser lida por dois serviços: a API (que cadastra e grava o
  hash bcrypt) e a `auth-funcionario` (que só lê). Uma mudança na regra de senha, como
  trocar o algoritmo de hash, precisa ser feita nos dois repositórios.
- O segredo do JWT precisa ser o mesmo nos environments do `oficina-app` e do
  `oficina-lambda-auth`. Isso está documentado nos dois READMEs.
- A partida a frio das Functions dentro da VPC aumenta a latência da primeira requisição.
  O timeout das Functions de login é de 15 segundos e a memória é de 512 MB, para que a
  inicialização (ddtrace e leitura do SSM) caiba no limite do authorizer.
