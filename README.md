# Oficina Mecânica API (`oficina-app`)

Backend do **Sistema Integrado de Atendimento e Execução de Serviços** de uma oficina
mecânica — Tech Challenge da Pós-Tech Software Architecture (FIAP), **Fase 3**.

Este repositório é a **aplicação principal executando em Kubernetes**, um dos 4
repositórios do projeto:

| Repositório | Responsabilidade |
|---|---|
| **oficina-app** (este) | API FastAPI, imagem Docker, manifestos Kubernetes e deploy da aplicação |
| [oficina-lambda-auth](https://github.com/leonardo-abe/oficina-lambda-auth) | Functions serverless (autenticação por CPF, authorizer, notificação) e API Gateway |
| [oficina-infra-k8s](https://github.com/leonardo-abe/oficina-infra-k8s) | Cluster EKS, metrics-server, Datadog Agent, dashboards e monitores (Terraform) |
| [oficina-infra-db](https://github.com/leonardo-abe/oficina-infra-db) | Bancos PostgreSQL gerenciados (RDS) de homologação e produção (Terraform) |

## Propósito

A oficina não tinha como priorizar atendimentos, controlar estoque de peças ou dar ao
cliente visibilidade do andamento do serviço. A API resolve isso com:

- Cadastro de clientes (CPF/CNPJ validado, com status ativo/inativo), veículos (placa
  validada) e catálogo de serviços/peças com controle de estoque.
- Ordem de Serviço (OS) com orçamento calculado automaticamente e máquina de estados no
  domínio (`RECEBIDA` → `EM_DIAGNOSTICO` → `AGUARDANDO_APROVACAO` → `EM_EXECUCAO` →
  `FINALIZADA` → `ENTREGUE`, além de `REPROVADA`/`CANCELADA`), com **histórico de cada
  transição** e relatório de tempo médio por etapa.
- **Área do cliente**: o cliente se autentica pelo CPF (Function serverless) e, com o
  token recebido, consulta as próprias OS e aprova/reprova orçamentos.
- **Área administrativa**: login de funcionário com JWT e RBAC
  (`ADMIN`/`ATENDENTE`/`MECANICO`).
- Notificação do cliente a cada mudança de status via **SNS + Function serverless**.
- Observabilidade completa no **Datadog**: APM (latência e traces), logs JSON
  correlacionados e métricas de negócio das OS.

O que mudou em relação à Fase 2 está em [Evolução da Fase 2 para a Fase 3](#evolução-da-fase-2-para-a-fase-3).

## Arquitetura deste repositório

```mermaid
flowchart LR
    Cliente(["Cliente / Funcionário"]) -->|HTTPS| APIGW["API Gateway\n(oficina-lambda-auth)"]
    APIGW -->|"POST /auth (CPF)"| LambdaAuth["λ auth-cpf"]
    APIGW -->|"demais rotas via VPC Link\n(token validado pelo λ authorizer)"| LB

    subgraph EKS["Cluster EKS (oficina-infra-k8s)"]
        LB["NLB interno\n(Service LoadBalancer)"] --> Pods
        subgraph NS["namespace oficina-prod / oficina-homolog"]
            Job["Job oficina-migrate\n(alembic + seed)"]
            Pods["Deployment oficina-api\nFastAPI + ddtrace\nHPA 2-10 (prod)"]
        end
        DDAgent["Datadog Agent\n(DaemonSet)"]
    end

    Pods -->|SQLAlchemy async| RDS[("RDS PostgreSQL\n(oficina-infra-db)")]
    Job --> RDS
    Pods -->|"eventos de status"| SNS["SNS oficina-notificacoes"]
    SNS --> LambdaNotif["λ notificacao"]
    Pods -->|"traces :8126\nmétricas :8125\nlogs stdout"| DDAgent
    DDAgent --> Datadog[("Datadog")]
    LambdaAuth --> RDS
```

### Camadas (Clean Architecture)

```
app/
├── domain/          # entidades, value objects, máquina de estados da OS (sem dependências)
├── application/     # casos de uso + portas (repositórios, notificador, métricas)
├── infrastructure/  # SQLAlchemy, JWT, SNS/SMTP/log, Datadog/DogStatsD, logging JSON
└── presentation/    # FastAPI: routers, controllers, schemas, middleware de correlação
```

Detalhes em [docs/arquitetura.md](docs/arquitetura.md) e
[docs/linguagem-ubiqua.md](docs/linguagem-ubiqua.md); escolha e modelagem do banco em
[docs/banco-de-dados.md](docs/banco-de-dados.md).

## Tecnologias

- **Linguagem/runtime**: Python 3.12, FastAPI + Uvicorn
- **Banco**: PostgreSQL 16 (AWS RDS) via SQLAlchemy 2.0 assíncrono (`asyncpg`), migrações
  com Alembic
- **Autenticação**: JWT (`PyJWT`) — token de funcionário emitido por esta API
  (e-mail/senha, `bcrypt`), token de cliente emitido pela Function de CPF
- **Mensageria**: AWS SNS (`boto3`)
- **Observabilidade**: Datadog — `ddtrace` (APM), DogStatsD (`datadog`), logs JSON
- **Containers e orquestração**: Docker, Kubernetes (EKS) com Kustomize e HPA
- **CI/CD**: GitHub Actions, imagens no GitHub Container Registry (GHCR)
- **Testes e qualidade**: pytest (+asyncio, +cov), ruff, bandit, pip-audit, SonarQube
- **Gerenciador de pacotes**: [uv](https://docs.astral.sh/uv/)

## Funcionalidades principais

| Módulo | O que faz |
|---|---|
| Clientes | CRUD, CPF/CNPJ validado, status `ativo` (cliente inativo não consegue autenticar), busca por documento, listagem paginada |
| Veículos | CRUD, placa validada, busca por placa, listagem paginada e filtrável por cliente |
| Serviços / Peças | CRUD do catálogo, estoque com baixa/reposição atômica, filtro por nome |
| Ordens de Serviço | Criação com orçamento automático, máquina de estados, histórico de transições, notificação a cada mudança de status, listagem priorizada por urgência, relatórios de tempo médio de execução e **por status** |
| Área do cliente | `GET /ordens-servico/minhas`, `GET /ordens-servico/{id}/status` (com linha do tempo), aprovar/reprovar orçamento — todas com o token de cliente |
| Usuários/Auth | Login JWT de funcionário, RBAC por perfil |

### Autenticação

| Quem | Como obtém o token | Onde o token vale |
|---|---|---|
| Cliente | `POST /auth` no API Gateway com o CPF → Function serverless valida o CPF, confere se o cliente existe e está ativo, devolve JWT (`perfil=CLIENTE`) | Rotas da área do cliente |
| Funcionário | `POST /api/v1/auth/login` com e-mail/senha | Rotas administrativas, conforme o perfil |

Os dois tokens usam o mesmo segredo (`JWT_SECRET_KEY`) e são validados duas vezes: no
API Gateway (Lambda authorizer) e na própria API (que confere também o perfil e se a OS
pertence ao cliente do token). Token de cliente não vale em rota de funcionário e
vice-versa.

## Observabilidade

| O que | Como |
|---|---|
| Latência das APIs | APM do Datadog (`ddtrace-run`): latência por rota (p50/p95/p99), erros, traces até o banco e o SNS |
| CPU/memória do Kubernetes | Datadog Agent (DaemonSet) + metrics-server |
| Healthcheck e uptime | `/health` (verifica o banco) nas probes do Kubernetes e em Synthetic test do Datadog |
| Logs estruturados | Uma linha JSON por evento com `request_id` (o `requestId` do API Gateway, propagado em `X-Request-ID`) e `dd.trace_id`/`dd.span_id` — log ↔ trace no Datadog |
| Métricas de negócio | `oficina.os.criadas`, `oficina.os.transicoes`, `oficina.os.tempo_no_status` (por status), `oficina.os.falhas`, `oficina.integracao.falhas` |
| Alertas | Monitores (Terraform, oficina-infra-k8s) para falha no processamento de OS, falha de integração, latência e health |

Os dashboards (volume diário de OS, tempo médio por status, erros nas integrações) e os
monitores são declarados como código no [oficina-infra-k8s](https://github.com/leonardo-abe/oficina-infra-k8s).

## Executar localmente

Requisitos: [Docker](https://docs.docker.com/get-docker/) + Docker Compose (ou Python
3.12 + [uv](https://docs.astral.sh/uv/) + um Postgres acessível).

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

Localmente não há Datadog Agent: `METRICAS_BACKEND=log` (no `.env.example`) faz as
métricas irem para o log, e `DD_TRACE_ENABLED=false` (no `docker-compose.yml`) evita que o
`ddtrace-run` tente enviar traces. Rodando sem Docker, o `uvicorn` sobe sem `ddtrace-run`
e não há tracing.

O `seed_usuarios` cria um usuário por perfil (idempotente). Use-os em
`POST /api/v1/auth/login`:

| Perfil | E-mail (`.env.example`) | Senha (`.env.example`) |
|---|---|---|
| `ADMIN` | `admin@oficina.com.br` | `admin123` |
| `ATENDENTE` | `atendente@oficina.com.br` | `atendente123` |
| `MECANICO` | `mecanico@oficina.com.br` | `mecanico123` |

Para testar localmente as rotas do cliente sem a Lambda, gere um token de cliente com o
mesmo segredo do `.env`:

```bash
uv run python -c "import jwt,datetime as d;from app.shared.settings import settings as s;print(jwt.encode({'sub':'1','perfil':'CLIENTE','exp':d.datetime.now(d.UTC)+d.timedelta(hours=1)},s.jwt_secret_key,'HS256'))"
```

### Configuração do `.env`

Todas as variáveis do `.env.example` são obrigatórias — a aplicação não sobe se alguma
faltar (ver `app/shared/settings.py`). Destaques:

- `JWT_SECRET_KEY`: assina/valida os tokens — **o mesmo valor** precisa estar na Function
  de autenticação (oficina-lambda-auth).
- `NOTIFICACAO_BACKEND`: `log` (só registra), `smtp` (e-mail direto, exige `SMTP_*`) ou
  `sns` (publica no tópico consumido pela Function de notificação, exige `SNS_TOPIC_ARN`).
- `LOG_FORMAT` (`json`/`texto`), `LOG_LEVEL`, `METRICAS_BACKEND` (`datadog`/`log`).

## Documentação da API

- **Swagger UI**: `/docs` em qualquer ambiente (local: http://localhost:8000/docs).
- **Collection (Postman)**: [`docs/openapi.json`](docs/openapi.json) — gerado do código
  (`app.openapi()`). No Postman: **File → Import** → selecione o arquivo e ajuste a
  variável `baseUrl` para a URL do API Gateway do ambiente (impressa no resumo do job
  `deploy` do [oficina-lambda-auth](https://github.com/leonardo-abe/oficina-lambda-auth/actions))
  ou `http://localhost:8000`.

## Testes

```bash
uv run pytest tests/unit                          # unitários (sem banco)
docker compose -f docker-compose.test.yml up -d   # Postgres efêmero na porta 5433
uv run pytest                                     # unitários + integração
uv run pytest --cov=app --cov-report=term-missing
```

Rodada mais recente: **350 testes**, cobertura total de **98%** (domínio e aplicação em
100%). O CI exige no mínimo 90%.

## CI/CD e deploy

```mermaid
flowchart LR
    PR["Pull Request\n(develop ou main)"] --> CI["lint + manifestos\n+ testes"]
    PushD["push em develop"] --> CI2["CI"] --> B1["build imagem\nghcr.io/...:sha"] --> D1["deploy\nHOMOLOGAÇÃO\n(oficina-homolog)"]
    PushM["push em main"] --> CI3["CI"] --> B2["build imagem\nghcr.io/...:sha"] --> D2["deploy\nPRODUÇÃO\n(oficina-prod)"]
```

- `main` e `develop` são protegidas: sem commit direto, merge só por Pull Request com o
  CI verde.
- Fluxo: branch de feature → PR para `develop` (deploy em homologação) → PR de `develop`
  para `main` (deploy em produção).
- O job `deploy` lê do SSM o cluster e o banco do ambiente, cria Secret/ConfigMap, roda a
  migration, aplica o overlay Kustomize com a imagem do commit, faz smoke test e publica
  o hostname do NLB interno — detalhes em [k8s/README.md](k8s/README.md).

O job `deploy` só roda com a variável de repositório `DEPLOY_HABILITADO=true`
(Settings → Secrets and variables → Actions → Variables) — desligue enquanto o cluster e
os bancos não existirem (ex.: entre sessões do AWS Academy).

### Secrets necessários (Settings → Secrets and variables → Actions)

| Escopo | Secret | Observação |
|---|---|---|
| Repositório | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` | Credenciais da sessão atual do AWS Academy (expiram em poucas horas) |
| Environments `homolog` e `production` | `JWT_SECRET_KEY` | Mesmo valor do environment correspondente no oficina-lambda-auth |
| Environments `homolog` e `production` | `SEED_ADMIN_SENHA`, `SEED_ATENDENTE_SENHA`, `SEED_MECANICO_SENHA` | Senhas dos usuários de teste |

### Integração com os outros repositórios

Os repositórios não compartilham arquivos de estado: trocam informação pelo **SSM
Parameter Store**.

| Parâmetro | Gravado por | Lido por |
|---|---|---|
| `/oficina/eks/cluster_name` | oficina-infra-k8s | este repositório |
| `/oficina/<ambiente>/db/{host,port,name,username,password}` | oficina-infra-db | este repositório, oficina-lambda-auth |
| `/oficina/<ambiente>/sns/topic_arn` | oficina-lambda-auth | este repositório (opcional — sem ele, notificação em log) |
| `/oficina/<ambiente>/api/nlb_hostname` | este repositório | oficina-lambda-auth (destino do VPC Link do API Gateway) |
| `/oficina/<ambiente>/api/gateway_url` | oficina-lambda-auth | este repositório (exibido no resumo do deploy) |

Ordem para subir do zero: `oficina-infra-db` e `oficina-infra-k8s` → `oficina-app` →
`oficina-lambda-auth`.

## Evolução da Fase 2 para a Fase 3

| Fase 2 | Fase 3 |
|---|---|
| Um repositório com app + Terraform | 4 repositórios, cada um com CI/CD próprio |
| Postgres em container dentro do cluster | PostgreSQL gerenciado (RDS), um por ambiente |
| Um ambiente (`main`) | Homologação (`develop`) e produção (`main`) |
| Cliente provava posse da OS com `?documento=` em rota pública | Cliente autentica por CPF na Function serverless e usa JWT |
| Load Balancer público | NLB interno, acessível só pelo API Gateway (VPC Link), com Lambda authorizer |
| Notificação por SMTP direto da API | Evento no SNS, entregue por Function serverless |
| Logs em texto, sem métricas | Datadog: APM, logs JSON correlacionados, métricas de negócio, dashboards e alertas |
| Só os timestamps de execução da OS | Histórico de todas as transições (tempo por etapa) |

## Segurança

```bash
uv run bandit -r app scripts   # análise estática do código
uv run pip-audit               # CVEs conhecidas nas dependências
```

Resultado e cobertura do OWASP Top 10 em
[docs/relatorio-vulnerabilidades.md](docs/relatorio-vulnerabilidades.md).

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
