# Oficina Mecânica — Sistema Integrado de Atendimento e Execução de Serviços

Tech Challenge da Pós-Tech Software Architecture (FIAP), **Fase 3**.

Backend de uma oficina mecânica: cadastro de clientes e veículos, catálogo de serviços e
peças com estoque, e o ciclo completo da Ordem de Serviço (OS), do recebimento à
entrega, com área do cliente autenticada por CPF.

Este README descreve o **projeto inteiro**. O sistema está dividido em 4 repositórios,
cada um com sua própria pipeline de CI/CD, e este (`oficina-app`) é o ponto de entrada:

| Repositório | Responsabilidade |
|---|---|
| **[oficina-app](https://github.com/leonardo-abe/oficina-app)** (este) | API FastAPI, imagem Docker, manifestos Kubernetes e deploy da aplicação no EKS |
| [oficina-lambda-auth](https://github.com/leonardo-abe/oficina-lambda-auth) | API Gateway e Functions serverless: login do cliente por CPF, login do funcionário, Lambda authorizer e notificação do cliente (SNS) |
| [oficina-infra-k8s](https://github.com/leonardo-abe/oficina-infra-k8s) | Cluster EKS, metrics-server, Datadog Agent, dashboards e monitores (Terraform) |
| [oficina-infra-db](https://github.com/leonardo-abe/oficina-infra-db) | Bancos PostgreSQL gerenciados (RDS) de homologação e produção (Terraform) |

## Sumário

- [Propósito](#propósito)
- [Arquitetura](#arquitetura)
- [Fluxos principais](#fluxos-principais)
- [Tecnologias](#tecnologias)
- [Funcionalidades](#funcionalidades)
- [Autenticação e autorização](#autenticação-e-autorização)
- [Banco de dados](#banco-de-dados)
- [Observabilidade](#observabilidade)
- [Ambientes, CI/CD e deploy](#ambientes-cicd-e-deploy)
- [Subir o projeto na AWS do zero](#subir-o-projeto-na-aws-do-zero)
- [Executar a API localmente](#executar-a-api-localmente)
- [Documentação da API](#documentação-da-api)
- [Testes e qualidade](#testes-e-qualidade)
- [Documentação de arquitetura](#documentação-de-arquitetura)
- [Colaboradores](#colaboradores)

## Propósito

A oficina não tinha como priorizar atendimentos, controlar o estoque de peças nem dar ao
cliente visibilidade do andamento do serviço. O sistema resolve isso com:

- Cadastro de clientes (CPF/CNPJ validado, com status ativo/inativo), veículos (placa
  validada) e catálogo de serviços e peças com controle de estoque.
- Ordem de Serviço com orçamento calculado automaticamente e máquina de estados no
  domínio (`RECEBIDA` → `EM_DIAGNOSTICO` → `AGUARDANDO_APROVACAO` → `EM_EXECUCAO` →
  `FINALIZADA` → `ENTREGUE`, além de `REPROVADA` e `CANCELADA`), com histórico de cada
  transição e relatório de tempo médio por etapa.
- **Área do cliente**: o cliente se autentica pelo CPF numa Function serverless e, com o
  token recebido, consulta as próprias OS e aprova ou reprova orçamentos.
- **Área administrativa**: o funcionário se autentica por e-mail e senha, também numa
  Function serverless, com controle de acesso por perfil (`ADMIN`, `ATENDENTE`, `MECANICO`).
- Notificação do cliente a cada mudança de status, via SNS e Function serverless.
- Monitoramento no **Datadog**: latência, consumo do cluster, healthcheck, logs
  estruturados, métricas de negócio, dashboards e alertas.

## Arquitetura

```mermaid
flowchart LR
    Cliente(["Cliente"]) -->|HTTPS| APIGW
    Func(["Funcionário"]) -->|HTTPS| APIGW

    subgraph LAMBDA["oficina-lambda-auth"]
        APIGW["API Gateway\n(HTTP API)"]
        Authorizer["λ authorizer\n(valida JWT)"]
        LambdaAuth["λ auth-cpf"]
        LambdaAuthF["λ auth-funcionario"]
        SNS["SNS\noficina-notificacoes"]
        LambdaNotif["λ notificacao"]
    end

    APIGW -->|"POST /auth/cliente (CPF)"| LambdaAuth
    APIGW -->|"POST /auth/funcionario\n(e-mail e senha)"| LambdaAuthF
    APIGW -.->|"valida o token\nde cada rota /api"| Authorizer
    APIGW -->|"VPC Link"| NLB

    subgraph K8S["oficina-infra-k8s — cluster EKS"]
        NLB["NLB interno"]
        subgraph APP["oficina-app — namespaces oficina-homolog / oficina-prod"]
            Pods["Deployment oficina-api\nFastAPI + ddtrace\n(HPA)"]
            Job["Job oficina-migrate\n(Alembic + seed)"]
        end
        DDAgent["Datadog Agent\n(DaemonSet)"]
        NLB --> Pods
    end

    subgraph DB["oficina-infra-db"]
        RDS[("RDS PostgreSQL\nhomolog / prod")]
    end

    Pods -->|"SQLAlchemy async"| RDS
    Job --> RDS
    LambdaAuth -->|"cliente existe\ne está ativo?"| RDS
    LambdaAuthF -->|"confere a senha\n(bcrypt)"| RDS
    Pods -->|"evento de status"| SNS --> LambdaNotif -->|e-mail| Cliente
    Pods -->|"traces, métricas, logs"| DDAgent --> Datadog[("Datadog")]
    LAMBDA -.->|"logs e métricas"| Datadog
```

Pontos principais:

- **Um único ponto de entrada**: o API Gateway. A API roda atrás de um NLB **interno**,
  sem endereço público; o gateway chega nele por VPC Link.
- **Autenticação 100% serverless**: todo token é emitido por uma Function, `auth-cpf`
  para o cliente e `auth-funcionario` para o funcionário. A API não emite tokens; ela os
  valida, depois do Lambda authorizer no gateway.
- **Homologação e produção** no mesmo cluster, isoladas por namespace, cada uma com seu
  próprio banco RDS.
- **Notificação assíncrona**: a API publica o evento no SNS e não espera o envio. Uma falha
  na notificação não desfaz a mudança de status; vira log e métrica.

O diagrama de componentes detalhado (rede, SSM, CI/CD e Datadog) está em
[docs/arquitetura.md](docs/arquitetura.md#diagrama-de-componentes), e as decisões por trás
de cada ponto acima estão nos [ADRs](docs/adr/README.md).

### Camadas da API (Clean Architecture)

```
app/
├── domain/          # entidades, value objects e máquina de estados da OS (sem dependências)
├── application/     # casos de uso e portas (repositórios, notificador, métricas)
├── infrastructure/  # SQLAlchemy, JWT, SNS/SMTP/log, Datadog (DogStatsD), logging JSON
└── presentation/    # FastAPI: routers, controllers, schemas, middleware de correlação
```

O domínio não conhece banco, framework nem nuvem: troca de banco, de mecanismo de
notificação ou de ferramenta de monitoramento acontece só em `infrastructure/`.

## Fluxos principais

### Autenticação do cliente por CPF

```mermaid
sequenceDiagram
    autonumber
    actor C as Cliente
    participant GW as API Gateway
    participant LA as λ auth-cpf
    participant DB as RDS PostgreSQL
    participant AZ as λ authorizer
    participant API as oficina-api (EKS)

    C->>GW: POST /auth/cliente {"cpf": "..."}
    GW->>LA: invoca
    LA->>LA: valida formato e dígitos do CPF
    alt CPF inválido
        LA-->>C: 400
    end
    LA->>DB: SELECT cliente WHERE documento = cpf
    alt não encontrado ou inativo
        LA-->>C: 401
    end
    LA->>LA: gera JWT HS256 {sub: cliente_id, perfil: CLIENTE, exp}
    LA-->>C: 200 {"access_token": "..."}

    C->>GW: GET /api/v1/ordens-servico/minhas (Bearer token)
    GW->>AZ: valida assinatura e expiração
    AZ-->>GW: autorizado
    GW->>API: encaminha pelo VPC Link (com X-Request-ID)
    API->>API: valida o token de novo e exige perfil CLIENTE
    API->>DB: OS do cliente do token
    API-->>C: 200 [ordens de serviço]
```

### Autenticação do funcionário

```mermaid
sequenceDiagram
    autonumber
    actor F as Funcionário
    participant GW as API Gateway
    participant LF as λ auth-funcionario
    participant DB as RDS PostgreSQL
    participant AZ as λ authorizer
    participant API as oficina-api (EKS)

    F->>GW: POST /auth/funcionario {"email", "senha"}
    GW->>LF: invoca
    LF->>DB: SELECT usuario WHERE email = :email
    LF->>LF: confere a senha com bcrypt
    alt não encontrado, inativo ou senha errada
        LF-->>F: 401 "E-mail ou senha inválidos"
    end
    LF->>LF: gera JWT HS256 {sub: usuario_id, perfil: ADMIN/ATENDENTE/MECANICO, exp}
    LF-->>F: 200 {"access_token": "..."}

    F->>GW: POST /api/v1/clientes (Bearer token)
    GW->>AZ: valida assinatura e expiração
    GW->>API: encaminha pelo VPC Link
    API->>API: valida o token e exige perfil ADMIN ou ATENDENTE
    API-->>F: 201
```

### Abertura e andamento de uma OS

```mermaid
sequenceDiagram
    autonumber
    actor F as Atendente / Mecânico
    actor C as Cliente
    participant GW as API Gateway + authorizer
    participant API as oficina-api
    participant DB as RDS PostgreSQL
    participant SNS as SNS
    participant LN as λ notificacao
    participant DD as Datadog

    F->>GW: POST /api/v1/ordens-servico (token ADMIN/ATENDENTE)
    GW->>API: encaminha
    API->>DB: valida cliente e veículo, busca serviços e peças
    API->>DB: baixa de estoque (UPDATE atômico condicional)
    API->>DB: grava OS + histórico (RECEBIDA) na mesma transação
    API-->>DD: métrica oficina.os.abertas
    API-->>F: 201 OS com orçamento calculado

    F->>GW: POST /{id}/diagnostico e /{id}/orcamento/gerar (MECANICO)
    GW->>API: encaminha
    API->>DB: muda status + grava transição
    API-->>DD: oficina.os.transicoes, oficina.os.tempo_no_status
    API->>SNS: publica ORCAMENTO_GERADO
    SNS->>LN: entrega o evento
    LN-->>C: e-mail com o orçamento

    C->>GW: POST /{id}/orcamento/aprovar (token CLIENTE)
    GW->>API: encaminha
    API->>DB: confere se a OS é do cliente, muda para EM_EXECUCAO
    API->>SNS: publica STATUS_ALTERADO
    API-->>C: 200
```

Se o processamento da OS falha (erro interno ou regra de negócio violada), a API registra
`oficina.os.falhas`, que dispara um alerta no Datadog.

## Tecnologias

| Área | Tecnologia |
|---|---|
| API | Python 3.12, FastAPI, Uvicorn, Pydantic |
| Persistência | PostgreSQL 16 no AWS RDS, SQLAlchemy 2.0 assíncrono (`asyncpg`), Alembic |
| Autenticação | JWT HS256 (`PyJWT`), senha de funcionário com `bcrypt` |
| Serverless | AWS Lambda (Python), API Gateway HTTP API com Lambda authorizer e VPC Link |
| Mensageria | AWS SNS |
| Containers | Docker, Kubernetes (AWS EKS), Kustomize, HPA, metrics-server |
| Infraestrutura como código | Terraform, com state remoto no S3 |
| Observabilidade | Datadog: APM (`ddtrace`), DogStatsD, logs JSON, dashboards e monitores em Terraform |
| CI/CD | GitHub Actions, imagens no GitHub Container Registry (GHCR) |
| Qualidade e segurança | pytest, ruff, bandit, pip-audit, SonarCloud |
| Nuvem | AWS Academy Learner Lab (role `LabRole`) |

## Funcionalidades

| Módulo | O que faz |
|---|---|
| Clientes | CRUD, CPF/CNPJ validado, status `ativo` (cliente inativo não consegue autenticar), busca por documento, listagem paginada |
| Veículos | CRUD, placa validada, busca por placa, listagem paginada e filtrável por cliente |
| Serviços e peças | CRUD do catálogo, estoque com baixa e reposição atômicas, filtro por nome |
| Ordens de Serviço | Criação com orçamento automático, máquina de estados, histórico de transições, notificação a cada mudança de status, listagem priorizada por urgência, relatórios de tempo médio de execução e por status |
| Área do cliente | `GET /ordens-servico/minhas`, `GET /ordens-servico/{id}/status` (com linha do tempo), aprovar e reprovar orçamento |
| Usuários | Cadastro de funcionários (senha com hash bcrypt) e acesso por perfil; o login é feito pela Function `auth-funcionario` |

## Autenticação e autorização

| Quem | Como obtém o token | Onde o token vale |
|---|---|---|
| Cliente | `POST /auth/cliente` no API Gateway com o CPF. A Function `auth-cpf` valida o CPF, confere se o cliente existe e está ativo e devolve um JWT com `perfil=CLIENTE` | Rotas da área do cliente |
| Funcionário | `POST /auth/funcionario` no API Gateway com e-mail e senha. A Function `auth-funcionario` confere a senha (bcrypt) do funcionário ativo e devolve um JWT com o perfil dele | Rotas administrativas, conforme o perfil |

As duas rotas de login aparecem no Swagger (`/docs`), na seção **autenticação
(serverless)**. Aberto pelo endereço do API Gateway, o "Try it out" chama a Function de
verdade. Os funcionários são cadastrados pela API (`POST /api/v1/usuarios`, só `ADMIN`),
que grava o hash da senha; a Function só lê.

Os dois tokens usam o mesmo segredo (`JWT_SECRET_KEY`, igual na API e nas Functions) e
são validados duas vezes:

1. **No API Gateway**, pelo Lambda authorizer: token ausente, adulterado ou expirado é
   recusado antes de chegar ao cluster.
2. **Na API**, que confere o perfil exigido pela rota e, nas rotas do cliente, se a OS
   pertence ao cliente do token.

Token de cliente não vale em rota de funcionário, e vice-versa.

## Banco de dados

**PostgreSQL 16 gerenciado (AWS RDS)**, uma instância por ambiente, provisionada pelo
[oficina-infra-db](https://github.com/leonardo-abe/oficina-infra-db).

Por que um banco relacional: o domínio é fortemente conectado (cliente → veículo → OS →
itens de serviço e peça), a baixa de estoque concorrente depende de `UPDATE` atômico
dentro de transação ACID, e valores monetários precisam de `NUMERIC` exato. Por que
gerenciado: backup, atualização de versão e disponibilidade ficam com a AWS, e o banco
deixa de competir por recursos com a aplicação dentro do cluster.

```mermaid
erDiagram
    clientes ||--o{ veiculos : possui
    clientes ||--o{ ordens_servico : solicita
    veiculos ||--o{ ordens_servico : "é atendido em"
    ordens_servico ||--o{ itens_servico : contém
    ordens_servico ||--o{ itens_peca : contém
    ordens_servico ||--o{ ordens_servico_historico_status : registra
    servicos ||--o{ itens_servico : "referenciado por"
    pecas ||--o{ itens_peca : "referenciada por"

    clientes {
        int id PK
        string nome
        string documento UK "CPF/CNPJ"
        string email
        string telefone
        bool ativo
    }
    veiculos {
        int id PK
        int cliente_id FK
        string placa UK
        string marca
        string modelo
        int ano
    }
    ordens_servico {
        int id PK
        int cliente_id FK
        int veiculo_id FK
        enum status
        timestamptz recebida_em
        timestamptz execucao_iniciada_em
        timestamptz finalizada_em
    }
    ordens_servico_historico_status {
        int id PK
        int ordem_servico_id FK
        enum status_anterior
        enum status_novo
        timestamptz ocorrida_em
    }
    itens_servico {
        int id PK
        int ordem_servico_id FK
        int servico_id FK
        string nome
        numeric valor
    }
    itens_peca {
        int id PK
        int ordem_servico_id FK
        int peca_id FK
        string nome
        int quantidade
        numeric valor_unitario
    }
    servicos {
        int id PK
        string nome
        string descricao
        numeric preco
    }
    pecas {
        int id PK
        string nome
        string descricao
        numeric preco
        int quantidade_disponivel
    }
    usuarios {
        int id PK
        string nome
        string email UK
        string senha_hash
        enum perfil
        bool ativo
    }
```

A justificativa completa, a configuração do RDS, as regras garantidas pelo banco e as
alternativas descartadas estão em [docs/banco-de-dados.md](docs/banco-de-dados.md) e na
[RFC-002](docs/rfc/RFC-002-banco-de-dados.md).

## Observabilidade

| Requisito | Como é atendido |
|---|---|
| Latência das APIs | APM do Datadog (`ddtrace-run`): latência por rota (p50, p95, p99), erros e traces até o banco e o SNS |
| CPU e memória do Kubernetes | Datadog Agent (DaemonSet) e metrics-server |
| Healthcheck e uptime | `/health` (que verifica o banco) nas probes do Kubernetes e num Synthetic test do Datadog |
| Alertas de falha no processamento de OS | Monitor sobre a métrica `oficina.os.falhas` |
| Logs estruturados com correlação | Uma linha JSON por evento com `request_id` (o `requestId` do API Gateway, propagado em `X-Request-ID`) e `dd.trace_id`/`dd.span_id`, que ligam o log ao trace |
| Volume diário de OS | Dashboard sobre `oficina.os.abertas` |
| Tempo médio por status (diagnóstico, execução, finalização) | Dashboard sobre `oficina.os.tempo_no_status` (por status). A mesma informação sai do banco em `GET /ordens-servico/relatorios/tempo-medio-por-status` |
| Erros e falhas nas integrações | Dashboard e monitor sobre `oficina.integracao.falhas` |

Dashboards e monitores são declarados em Terraform no
[oficina-infra-k8s](https://github.com/leonardo-abe/oficina-infra-k8s); as Functions
enviam logs e métricas pela extensão do Datadog para Lambda.

## Ambientes, CI/CD e deploy

| Branch | Ambiente | Namespace | Banco |
|---|---|---|---|
| `develop` | Homologação | `oficina-homolog` | RDS de homologação |
| `main` | Produção | `oficina-prod` | RDS de produção |

Regras comuns aos 4 repositórios:

- `main` e `develop` são protegidas: sem commit direto, merge só por Pull Request.
- Fluxo: branch de feature → PR para `develop` (deploy em homologação) → PR de `develop`
  para `main` (deploy em produção).
- Pull Requests rodam as validações (testes e lint na API e nas Functions, `fmt`,
  `validate` e `plan` no Terraform). O deploy só acontece no merge.

Pipeline deste repositório:

```mermaid
flowchart LR
    PR["Pull Request"] --> CI["lint, manifestos\ne testes"]
    PushD["merge em develop"] --> CI2["CI"] --> B1["build da imagem\nghcr.io/...:sha"] --> D1["deploy em\nhomologação"]
    PushM["merge em main"] --> CI3["CI"] --> B2["build da imagem\nghcr.io/...:sha"] --> D2["deploy em\nprodução"]
```

O job `deploy` lê do SSM o cluster e o banco do ambiente, cria o Secret e o ConfigMap,
roda a migration, aplica o overlay Kustomize com a imagem do commit, faz um smoke test e
publica o hostname do NLB interno. Os detalhes estão em [k8s/README.md](k8s/README.md).
Ele só roda com a variável de repositório `DEPLOY_HABILITADO=true` (Settings → Secrets
and variables → Actions → Variables); desligue enquanto o cluster e os bancos não
existirem, por exemplo entre sessões do AWS Academy. Para refazer o deploy sem um commit
novo (por exemplo, depois de recriar o cluster), use Actions → CI/CD → **Run workflow** na
branch do ambiente.

### Secrets deste repositório

| Escopo | Secret | Observação |
|---|---|---|
| Repositório | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` | Credenciais da sessão atual do AWS Academy (expiram em poucas horas) |
| Environments `homolog` e `production` | `JWT_SECRET_KEY` | Mesmo valor do environment correspondente no oficina-lambda-auth |
| Environments `homolog` e `production` | `SEED_ADMIN_SENHA`, `SEED_ATENDENTE_SENHA`, `SEED_MECANICO_SENHA` | Senhas dos usuários de teste |

### Como os repositórios se integram

Os repositórios não compartilham arquivos de estado: trocam informação pelo **SSM
Parameter Store** da conta.

| Parâmetro | Gravado por | Lido por |
|---|---|---|
| `/oficina/eks/cluster_name` | oficina-infra-k8s | oficina-app |
| `/oficina/<ambiente>/db/{host,port,name,username,password}` | oficina-infra-db | oficina-app, oficina-lambda-auth |
| `/oficina/<ambiente>/api/nlb_hostname` | oficina-app | oficina-lambda-auth (destino do VPC Link) |
| `/oficina/<ambiente>/sns/topic_arn` | oficina-lambda-auth | oficina-app (opcional: sem ele, a notificação vai para o log) |
| `/oficina/<ambiente>/api/gateway_url` | oficina-lambda-auth | oficina-app (exibido no resumo do deploy) |

## Subir o projeto na AWS do zero

O AWS Academy encerra a sessão em poucas horas e às vezes troca de conta, levando junto
cluster, bancos e state do Terraform. A ordem abaixo reconstrói tudo; cada passo é o
pipeline do repositório correspondente:

1. **Credenciais**: copie as credenciais da sessão (AWS Details → AWS CLI) para os
   secrets `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` e `AWS_SESSION_TOKEN` dos 4
   repositórios.
2. **[oficina-infra-db](https://github.com/leonardo-abe/oficina-infra-db)** e
   **[oficina-infra-k8s](https://github.com/leonardo-abe/oficina-infra-k8s)**, em
   paralelo: criam os bancos e o cluster e gravam os endereços no SSM.
3. **oficina-app** (este): com `DEPLOY_HABILITADO=true`, o deploy roda a migration,
   publica a API e grava o hostname do NLB.
4. **[oficina-lambda-auth](https://github.com/leonardo-abe/oficina-lambda-auth)**: cria o
   API Gateway apontando para o NLB, as Functions e o tópico SNS.
5. Rode o deploy da app mais uma vez (Actions → CI/CD → Run workflow) para ela passar a
   publicar no SNS.
6. Rode o apply do oficina-infra-k8s de novo para criar o Synthetic test de `/health`.

As instruções detalhadas de cada etapa estão no README de cada repositório.

## Executar a API localmente

Requisitos: [Docker](https://docs.docker.com/get-docker/) e Docker Compose, ou Python 3.12
com [uv](https://docs.astral.sh/uv/) e um Postgres acessível.

```bash
cp .env.example .env
docker compose up --build
docker compose exec api python -m scripts.seed_usuarios
```

Sem Docker:

```bash
uv sync
uv run alembic upgrade head
uv run python -m scripts.seed_usuarios
uv run uvicorn app.main:app --reload --port 8000
```

Localmente não há Datadog Agent: `METRICAS_BACKEND=log` (no `.env.example`) manda as
métricas para o log, e `DD_TRACE_ENABLED=false` (no `docker-compose.yml`) evita que o
`ddtrace-run` tente enviar traces. Rodando sem Docker, o `uvicorn` sobe sem `ddtrace-run`
e não há tracing.

O `seed_usuarios` cria um usuário por perfil (idempotente). Na AWS, use-os em
`POST /auth/funcionario` no API Gateway:

| Perfil | E-mail (`.env.example`) | Senha (`.env.example`) |
|---|---|---|
| `ADMIN` | `admin@oficina.com.br` | `admin123` |
| `ATENDENTE` | `atendente@oficina.com.br` | `atendente123` |
| `MECANICO` | `mecanico@oficina.com.br` | `mecanico123` |

Localmente não há API Gateway nem Functions de login. Para usar as rotas protegidas,
gere um token no mesmo formato, assinado com o `JWT_SECRET_KEY` do `.env`, e cole em
**Authorize** no Swagger:

```bash
uv run python -m scripts.gerar_token --perfil ADMIN --id 1     # funcionário
uv run python -m scripts.gerar_token --perfil CLIENTE --id 1   # cliente (id do cliente)
```

### Configuração do `.env`

Todas as variáveis do `.env.example` são obrigatórias: a aplicação não sobe se faltar
alguma (ver `app/shared/settings.py`). Destaques:

- `JWT_SECRET_KEY`: assina e valida os tokens. **O mesmo valor** precisa estar nas
  Functions do oficina-lambda-auth.
- `NOTIFICACAO_BACKEND`: `log` (só registra), `smtp` (e-mail direto, exige `SMTP_*`) ou
  `sns` (publica no tópico consumido pela Function de notificação, exige `SNS_TOPIC_ARN`).
- `LOG_FORMAT` (`json` ou `texto`), `LOG_LEVEL` e `METRICAS_BACKEND` (`datadog` ou `log`).

## Documentação da API

- **Swagger UI**: `/docs` em qualquer ambiente (local: http://localhost:8000/docs).
- **Collection do Postman com o fluxo completo**:
  [`docs/postman/oficina-fluxo-completo.postman_collection.json`](docs/postman/oficina-fluxo-completo.postman_collection.json).
  Faz, em ordem, o login do funcionário, os cadastros, o login do cliente pelo CPF, a
  abertura e o andamento da OS, a área do cliente e os relatórios, com testes em cada
  passo e os casos de recusa (senha errada, CPF inválido, rota sem token, token de cliente
  em rota de funcionário). No Postman, use **File → Import**, preencha as variáveis
  `baseUrl` (URL do API Gateway: aparece no resumo do job `deploy` do
  [oficina-lambda-auth](https://github.com/leonardo-abe/oficina-lambda-auth/actions) e no
  parâmetro SSM `/oficina/<ambiente>/api/gateway_url`; muda a cada vez que o ambiente é
  recriado no AWS Academy, por isso não vem fixa na collection) e
  `adminSenha`, e rode com **Run collection**. O CPF e a placa são gerados a cada
  execução.
- **Especificação OpenAPI**: [`docs/openapi.json`](docs/openapi.json), gerada do código
  (`app.openapi()`), com todas as rotas, inclusive as de login serverless. Também pode ser
  importada no Postman.

## Testes e qualidade

```bash
uv run pytest tests/unit                          # unitários (sem banco)
docker compose -f docker-compose.test.yml up -d   # Postgres efêmero na porta 5433
uv run pytest                                     # unitários + integração
uv run pytest --cov=app --cov-report=term-missing
```

Rodada mais recente: **346 testes**, cobertura total de **98%** (domínio e aplicação em
100%). O CI exige no mínimo 90%.

Segurança:

```bash
uv run bandit -r app scripts   # análise estática do código
uv run pip-audit               # CVEs conhecidas nas dependências
```

O resultado e a cobertura do OWASP Top 10 estão em
[docs/relatorio-vulnerabilidades.md](docs/relatorio-vulnerabilidades.md). O SonarCloud
analisa cada Pull Request.

## Documentação de arquitetura

| Documento | Conteúdo |
|---|---|
| [docs/arquitetura.md](docs/arquitetura.md) | Diagrama de componentes (nuvem, APIs, banco e monitoramento), diagramas de sequência (autenticação do cliente e do funcionário, abertura de OS), camadas e padrões da API |
| [docs/banco-de-dados.md](docs/banco-de-dados.md) | Justificativa do banco, configuração do RDS, diagrama ER, tabelas, relacionamentos e regras |
| [RFC-001](docs/rfc/RFC-001-nuvem-aws.md) | Provedor de nuvem e modelo de execução |
| [RFC-002](docs/rfc/RFC-002-banco-de-dados.md) | Banco de dados gerenciado |
| [RFC-003](docs/rfc/RFC-003-autenticacao.md) | Estratégia de autenticação e autorização |
| [ADRs](docs/adr/README.md) | 10 decisões de arquitetura (gateway único, login serverless, manifestos na app, ambientes, NLB interno, SNS, HPA, Datadog, NAT, SSM) |
| [docs/linguagem-ubiqua.md](docs/linguagem-ubiqua.md) | Vocabulário do domínio |
| [docs/relatorio-vulnerabilidades.md](docs/relatorio-vulnerabilidades.md) | Análise de segurança |
| [k8s/README.md](k8s/README.md) | Manifestos Kubernetes e deploy |

## Colaboradores

<table>
  <tr>
    <td align="center">
      <a href="https://github.com/leonardo-abe">
        <img src="https://github.com/leonardo-abe.png" width="100px;" alt="Foto de Leonardo Tadanory Abe no GitHub"/>
        <br />
        <sub><b>Leonardo Tadanory Abe</b></sub>
      </a>
    </td>
  </tr>
</table>
