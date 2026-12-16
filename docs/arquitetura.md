# Arquitetura

Este documento descreve o sistema em três níveis: os componentes na nuvem, os fluxos
principais entre eles e a organização interna da API. As decisões que levaram a essa
forma estão nas [RFCs](rfc/) e nos [ADRs](adr/README.md).

- [Diagrama de componentes](#diagrama-de-componentes)
- [Diagramas de sequência](#diagramas-de-sequência)
- [Camadas da API](#camadas-da-api)
- [Domain-Driven Design](#domain-driven-design)
- [Portas e adapters](#portas-e-adapters)
- [Decisões de arquitetura](#decisões-de-arquitetura)

## Diagrama de componentes

```mermaid
flowchart TB
    Cliente(["Cliente"])
    Func(["Funcionário"])
    Dev(["Desenvolvedor"])

    subgraph GH["GitHub"]
        Repos["4 repositórios\n(main e develop protegidas)"]
        Actions["GitHub Actions\n(CI/CD de cada repositório)"]
        GHCR[("GHCR\nimagem da API")]
    end

    subgraph AWS["AWS — us-east-1"]
        subgraph Borda["Borda (oficina-lambda-auth)"]
            APIGW["API Gateway HTTP API\nthrottling e logs de acesso"]
            Authz["λ authorizer\nvalida o JWT"]
            SNS["SNS\noficina-notificacoes"]
            Notif["λ notificacao"]
            SES["SNS e-mail / SES"]
        end

        subgraph VPC["VPC"]
            subgraph Privada["Subnets privadas + NAT Gateway (oficina-lambda-auth)"]
                AuthCli["λ auth-cpf\nPOST /auth/cliente"]
                AuthFunc["λ auth-funcionario\nPOST /auth/funcionario"]
            end
            VPCLink["VPC Link"]
            subgraph EKS["Cluster EKS (oficina-infra-k8s)"]
                NLB["NLB interno"]
                subgraph NS["namespaces oficina-homolog e oficina-prod (oficina-app)"]
                    API["Deployment oficina-api\nFastAPI + ddtrace\nHPA 70% CPU"]
                    Migr["Job oficina-migrate\nAlembic + seed"]
                end
                MS["metrics-server"]
                Agent["Datadog Agent\n+ Cluster Agent"]
            end
            RDS[("RDS PostgreSQL 16\nhomolog e prod\n(oficina-infra-db)")]
        end

        SSM[("SSM Parameter Store\n/oficina/...")]
        S3[("S3\nTerraform state")]
    end

    DD[("Datadog\nAPM, logs, métricas,\ndashboard, monitores,\nSynthetic test")]

    Cliente -->|HTTPS| APIGW
    Func -->|HTTPS| APIGW
    APIGW --> AuthCli
    APIGW --> AuthFunc
    APIGW -.->|"rotas /api/..."| Authz
    APIGW --> VPCLink --> NLB --> API
    AuthCli -->|"SELECT clientes (TLS)"| RDS
    AuthFunc -->|"SELECT usuarios (TLS)"| RDS
    API -->|"SQLAlchemy async (TLS)"| RDS
    Migr --> RDS
    API -->|"evento de status"| SNS --> Notif --> SES -->|e-mail| Cliente
    MS -.->|"CPU dos pods"| API
    API -->|"traces, DogStatsD, logs"| Agent --> DD
    Borda -.->|"extensão do Datadog"| DD
    DD -.->|"Synthetic test GET /health"| APIGW

    Dev -->|"Pull Request"| Repos --> Actions
    Actions -->|"build e push"| GHCR
    Actions -->|"terraform apply,\nkubectl apply"| AWS
    Actions -->|"dashboard e monitores\n(Terraform)"| DD
    GHCR -.->|"pull da imagem"| API
    AuthCli -.->|"segredo do JWT,\ndados do banco"| SSM
    AuthFunc -.-> SSM
    Actions -.->|"lê e grava contratos"| SSM
    Actions -.-> S3
```

| Componente | Repositório | Papel |
|---|---|---|
| API Gateway HTTP API | `oficina-lambda-auth` | Ponto único de entrada; rotas de login para as Functions, `/api/...` para a API pelo VPC Link |
| λ authorizer | `oficina-lambda-auth` | Valida assinatura e expiração do JWT antes de encaminhar ao cluster |
| λ auth-cpf | `oficina-lambda-auth` | Login do cliente pelo CPF; emite o JWT `CLIENTE` |
| λ auth-funcionario | `oficina-lambda-auth` | Login do funcionário por e-mail e senha; emite o JWT com o perfil |
| SNS e λ notificacao | `oficina-lambda-auth` | Recebe os eventos de status da API e envia o e-mail ao cliente: pelo SES ou, no AWS Academy (sem SES), pelo tópico SNS `oficina-emails-<ambiente>` |
| Cluster EKS | `oficina-infra-k8s` | 2 a 4 nós `t3.medium`, metrics-server e Datadog Agent |
| oficina-api e Job de migration | `oficina-app` | API de negócio e evolução do schema, um namespace por ambiente |
| RDS PostgreSQL | `oficina-infra-db` | Um banco por ambiente, sem endereço público, TLS obrigatório |
| SSM Parameter Store | todos | Contrato entre os repositórios ([ADR-010](adr/ADR-010-integracao-entre-repositorios-via-ssm.md)) |
| Datadog | `oficina-infra-k8s` (configuração) | Observabilidade da API, do cluster e das Functions ([ADR-008](adr/ADR-008-datadog-para-observabilidade.md)) |

## Diagramas de sequência

### Autenticação do cliente por CPF

```mermaid
sequenceDiagram
    autonumber
    actor C as Cliente
    participant GW as API Gateway
    participant LA as λ auth-cpf
    participant SSM as SSM
    participant DB as RDS PostgreSQL
    participant AZ as λ authorizer
    participant API as oficina-api (EKS)

    C->>GW: POST /auth/cliente {"cpf": "..."}
    GW->>LA: invoca (throttling 5 req/s)
    LA->>LA: valida formato e dígitos do CPF
    alt CPF inválido
        LA-->>C: 400
    end
    LA->>SSM: segredo do JWT e dados do banco (só na partida a frio)
    LA->>DB: SELECT id, ativo FROM clientes WHERE documento = :cpf
    alt não encontrado ou inativo
        LA-->>C: 401 "CPF não autorizado" (mesma resposta nos dois casos)
    end
    LA->>LA: gera JWT HS256 {sub: cliente_id, perfil: CLIENTE, exp: +60 min}
    LA-->>C: 200 {"access_token": "...", "token_type": "bearer"}

    C->>GW: GET /api/v1/ordens-servico/minhas (Bearer token)
    GW->>AZ: valida assinatura e expiração (cache de 5 min por token)
    AZ-->>GW: autorizado
    GW->>API: encaminha pelo VPC Link, com X-Request-ID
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
    GW->>LF: invoca (throttling 5 req/s)
    LF->>LF: valida o corpo
    alt corpo inválido
        LF-->>F: 400
    end
    LF->>DB: SELECT id, senha_hash, perfil, ativo FROM usuarios WHERE email = :email
    LF->>LF: bcrypt.checkpw (com hash descartável se o e-mail não existe)
    alt não encontrado, inativo ou senha errada
        LF-->>F: 401 "E-mail ou senha inválidos"
    end
    LF->>LF: gera JWT HS256 {sub: usuario_id, perfil: ADMIN/ATENDENTE/MECANICO}
    LF-->>F: 200 {"access_token": "..."}

    F->>GW: POST /api/v1/clientes (Bearer token)
    GW->>AZ: valida o token
    GW->>API: encaminha
    API->>API: valida o token e exige perfil ADMIN ou ATENDENTE
    API-->>F: 201
```

### Abertura e andamento de uma ordem de serviço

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

    F->>GW: POST /api/v1/ordens-servico (token ADMIN ou ATENDENTE)
    GW->>API: encaminha
    API->>DB: valida cliente e veículo, busca serviços e peças
    API->>DB: baixa de estoque (UPDATE atômico condicional)
    API->>DB: grava OS + histórico (RECEBIDA) na mesma transação
    alt estoque insuficiente ou regra violada
        API-->>DD: oficina.os.falhas
        API-->>F: 4xx (transação desfeita)
    end
    API-->>DD: oficina.os.abertas
    API-->>F: 201 OS com orçamento calculado

    F->>GW: POST /{id}/diagnostico e /{id}/orcamento/gerar (MECANICO)
    GW->>API: encaminha
    API->>DB: muda o status e grava a transição
    API-->>DD: oficina.os.transicoes, oficina.os.tempo_no_status
    API->>SNS: publica ORCAMENTO_GERADO
    alt falha ao publicar
        API-->>DD: oficina.integracao.falhas (o status continua gravado)
    end
    SNS->>LN: entrega o evento
    LN-->>C: e-mail com o orçamento (SNS e-mail ou SES)

    C->>GW: POST /{id}/orcamento/aprovar (token CLIENTE)
    GW->>API: encaminha
    API->>DB: confere se a OS é do cliente, muda para EM_EXECUCAO
    API->>SNS: publica STATUS_ALTERADO
    API-->>C: 200
```

## Camadas da API

A API segue Clean Architecture, com uma regra de dependência única: nada em `domain`
importa de fora dele, `application` só conhece `domain` e os `Protocol`s que ela mesma
declara, e `infrastructure` e `presentation` dependem das camadas internas, nunca o
contrário.

```mermaid
graph LR
    P[presentation<br/>routers, schemas Pydantic, controllers,<br/>middleware de correlação] --> A[application<br/>casos de uso, DTOs, ports/Protocol]
    I[infrastructure<br/>SQLAlchemy, JWT, bcrypt,<br/>SNS/SMTP, Datadog, logging JSON] --> A
    A --> D[domain<br/>entidades, value objects,<br/>máquina de estados, exceções]
```

| Camada | Caminho | Responsabilidade |
|---|---|---|
| `domain` | `app/domain/` | Entidades, value objects e exceções de negócio. Nenhum import de FastAPI, SQLAlchemy ou Pydantic. |
| `application` | `app/application/` | Casos de uso, que orquestram o domínio, e os `Protocol`s (portas) que a infraestrutura implementa. |
| `infrastructure` | `app/infrastructure/` | Adaptadores concretos: repositórios SQLAlchemy, hash de senha, validação de JWT, notificação (log, SMTP, SNS), métricas (Datadog, log) e logging estruturado. |
| `presentation` | `app/presentation/` | Routers FastAPI, schemas de entrada e saída, mapeamento de exceção de domínio para status HTTP, middleware de `X-Request-ID` e a documentação OpenAPI das rotas de login serverless. |

A composição (qual implementação concreta atende cada `Protocol`) acontece nos
`dependencies.py` de cada módulo em `presentation/api/v1/`, via `Depends()` do FastAPI. É
o único lugar do código que conhece a implementação real por trás de uma porta.

## Domain-Driven Design

### Entidades (têm identidade e ciclo de vida)

`Cliente`, `Veiculo`, `Servico`, `Peca`, `Usuario` e `OrdemServico`, cada uma com `id`
próprio e igualdade por identidade.

### Value Objects (imutáveis, igualdade por valor, sempre válidos ao construir)

| Value Object | Local | Garante |
|---|---|---|
| `Documento` | `app/domain/cliente/value_objects/documento.py` | CPF ou CNPJ com dígito verificador válido |
| `Placa` | `app/domain/veiculo/value_objects/placa.py` | Formato de placa válido |
| `Money` | `app/domain/shared/value_objects/money.py` | Valor monetário em `Decimal`, arredondado a 2 casas, nunca negativo |
| `Orcamento` | `app/domain/ordem_servico/value_objects/orcamento.py` | Soma de serviços e peças de uma OS |
| `TransicaoStatus` | `app/domain/ordem_servico/entities/transicao_status.py` | Uma mudança de status com data e hora, base do histórico e dos relatórios de tempo |

### Aggregate

`OrdemServico` é o aggregate root da OS: `ItemServico`, `ItemPeca` e o histórico de
transições só existem dentro dela, e nunca são acessados nem persistidos separadamente. A
máquina de estados vive dentro da própria entidade (`_TRANSICOES_VALIDAS`), e cada
transição válida gera uma `TransicaoStatus`:

```mermaid
stateDiagram-v2
    [*] --> RECEBIDA
    RECEBIDA --> EM_DIAGNOSTICO
    RECEBIDA --> CANCELADA
    EM_DIAGNOSTICO --> AGUARDANDO_APROVACAO
    EM_DIAGNOSTICO --> CANCELADA
    AGUARDANDO_APROVACAO --> EM_EXECUCAO
    AGUARDANDO_APROVACAO --> REPROVADA
    AGUARDANDO_APROVACAO --> CANCELADA
    EM_EXECUCAO --> FINALIZADA
    FINALIZADA --> ENTREGUE
    ENTREGUE --> [*]
    REPROVADA --> [*]
    CANCELADA --> [*]
```

### Linguagem ubíqua

Glossário dos termos de negócio e onde cada um vive no código:
[linguagem-ubiqua.md](linguagem-ubiqua.md).

## Portas e adapters

Toda dependência de infraestrutura é declarada como `Protocol` em `application/*/ports/`
e implementada em `infrastructure/`:

| Porta | Adaptadores | Escolha |
|---|---|---|
| `*RepositoryProtocol` (um por agregado) | Repositórios SQLAlchemy | Fixa |
| `NotificadorOrcamentoProtocol` | `LogNotificadorOrcamento`, `SmtpNotificadorOrcamento`, `SnsNotificadorOrcamento` | Variável `NOTIFICACAO_BACKEND` |
| `MetricasOrdemServicoProtocol` | `DatadogMetricasOrdemServico` (DogStatsD), `LogMetricasOrdemServico` | Variável `METRICAS_BACKEND` |
| `PasswordHasherProtocol` | `BcryptPasswordHasher` | Fixa |
| `TokenProviderProtocol` | `JWTTokenProvider` (só valida; quem emite são as Functions) | Fixa |

Nenhum caso de uso importa uma biblioteca concreta, só o `Protocol`. Por isso a troca do
e-mail síncrono pelo SNS e a inclusão do Datadog na Fase 3 aconteceram só em
`infrastructure/` e nos `dependencies.py`, sem mudar o domínio.

## Decisões de arquitetura

As propostas estruturais estão nas RFCs e cada decisão pontual num ADR:

| Documento | Assunto |
|---|---|
| [RFC-001](rfc/RFC-001-nuvem-aws.md) | Provedor de nuvem e modelo de execução |
| [RFC-002](rfc/RFC-002-banco-de-dados.md) | Banco de dados gerenciado |
| [RFC-003](rfc/RFC-003-autenticacao.md) | Autenticação e autorização |
| [ADRs](adr/README.md) | 10 decisões, do API Gateway único à integração pelo SSM |
