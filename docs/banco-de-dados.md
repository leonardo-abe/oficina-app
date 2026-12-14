# Banco de dados

O sistema usa **PostgreSQL 16 gerenciado (Amazon RDS)**, com uma instância por ambiente,
provisionada pelo repositório
[oficina-infra-db](https://github.com/leonardo-abe/oficina-infra-db). A proposta completa,
com as alternativas avaliadas, está na
[RFC-002](rfc/RFC-002-banco-de-dados.md).

- [Justificativa](#justificativa)
- [Infraestrutura](#infraestrutura)
- [Modelo de dados (diagrama ER)](#modelo-de-dados-diagrama-er)
- [Tabelas e relacionamentos](#tabelas-e-relacionamentos)
- [Regras garantidas pelo banco](#regras-garantidas-pelo-banco)
- [Quem acessa o banco](#quem-acessa-o-banco)
- [Evolução do schema](#evolução-do-schema)
- [Alternativas descartadas](#alternativas-descartadas)

## Justificativa

### Por que relacional

- **Domínio fortemente conectado.** Cliente → veículo → ordem de serviço → itens de
  serviço e de peça. Uma OS não existe sem cliente e veículo válidos, e um item de peça não
  existe sem a peça. Chaves estrangeiras garantem isso no próprio banco, sem depender da
  aplicação.
- **Concorrência na baixa de estoque.** Duas OS podem consumir a mesma peça ao mesmo
  tempo. A baixa é um `UPDATE pecas SET quantidade_disponivel = quantidade_disponivel - :qtd
  WHERE id = :id AND quantidade_disponivel >= :qtd`, na mesma transação ACID que grava a
  OS, os itens e o histórico. Se uma peça não tiver estoque, tudo é desfeito.
- **Precisão monetária.** Valores usam `Decimal` em todo o código (ver o value object
  `Money`), e o tipo `NUMERIC(10, 2)` preserva essa precisão sem passar por ponto
  flutuante.
- **Relatórios por agregação.** O tempo médio por status e o tempo médio de execução saem
  de consultas SQL sobre `ordens_servico_historico_status` e `ordens_servico`.

### Por que gerenciado

- Backup automático, aplicação de patches e troca de hardware ficam com a AWS.
- O banco não disputa CPU e memória com a API dentro do cluster, e o HPA pode escalar a
  API sem afetar o banco.
- O cluster EKS passa a ser descartável: destruir e recriar o cluster não perde dados.

### Por que PostgreSQL

- Gratuito, maduro e com driver assíncrono de primeira linha (`asyncpg`), que combina com
  o FastAPI assíncrono.
- A mesma versão roda localmente (`postgres:16-alpine` no `docker-compose.yml`) e no RDS,
  então os testes de integração rodam contra o mesmo motor de produção.
- O código da Fase 2 já usava PostgreSQL, então a migração para o RDS não exigiu mudança
  de schema nem de consulta.

## Infraestrutura

| | Homologação | Produção |
|---|---|---|
| Instância | `db.t3.micro` | `db.t3.small` |
| Disco | 20 GB `gp3`, crescimento automático até 30 GB | 20 GB `gp3`, crescimento automático até 50 GB |
| Backup automático | 1 dia de retenção | 7 dias de retenção |
| Multi-AZ | não | não (configurável pela variável `multi_az`) |

Comum aos dois ambientes:

- **Sem endereço público** (`publicly_accessible = false`). O security group só aceita a
  porta 5432 a partir do bloco de endereços da VPC, onde estão o cluster e as Functions.
- **TLS obrigatório** (`rds.force_ssl = 1` no parameter group). A API e as Functions
  conectam com o certificado da AWS.
- **Criptografia em repouso** do disco, dos backups e dos snapshots.
- **Credenciais no SSM Parameter Store**: o Terraform gera a senha e publica host, porta,
  nome do banco, usuário e senha (como `SecureString`) em `/oficina/<ambiente>/db/*`.
  O deploy da API e as Functions leem de lá.

## Modelo de dados (diagrama ER)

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
        varchar_150 nome
        varchar_14 documento UK "CPF ou CNPJ, só dígitos"
        varchar_255 email
        varchar_20 telefone
        bool ativo "padrão true"
    }
    veiculos {
        int id PK
        int cliente_id FK
        varchar_7 placa UK
        varchar_50 marca
        varchar_50 modelo
        int ano
    }
    ordens_servico {
        int id PK
        int cliente_id FK
        int veiculo_id FK
        enum status "status_os"
        timestamptz recebida_em
        timestamptz execucao_iniciada_em "nulo até iniciar"
        timestamptz finalizada_em "nulo até finalizar"
    }
    ordens_servico_historico_status {
        int id PK
        int ordem_servico_id FK "ON DELETE CASCADE"
        enum status_anterior "nulo na abertura"
        enum status_novo
        timestamptz ocorrida_em
    }
    itens_servico {
        int id PK
        int ordem_servico_id FK
        int servico_id FK
        varchar_100 nome "cópia do nome na abertura"
        numeric valor "cópia do preço na abertura"
    }
    itens_peca {
        int id PK
        int ordem_servico_id FK
        int peca_id FK
        varchar_100 nome "cópia do nome na abertura"
        int quantidade
        numeric valor_unitario "cópia do preço na abertura"
    }
    servicos {
        int id PK
        varchar_100 nome
        varchar_500 descricao
        numeric preco
    }
    pecas {
        int id PK
        varchar_100 nome
        varchar_500 descricao
        numeric preco
        int quantidade_disponivel "CHECK >= 0"
    }
    usuarios {
        int id PK
        varchar_120 nome
        varchar_255 email UK
        varchar_255 senha_hash "bcrypt"
        enum perfil "ADMIN, ATENDENTE, MECANICO"
        bool ativo
    }
```

## Tabelas e relacionamentos

| Tabela | Conteúdo | Relacionamentos |
|---|---|---|
| `clientes` | Pessoa física ou jurídica atendida pela oficina. `ativo = false` impede o login pelo CPF | 1:N com `veiculos` e `ordens_servico` |
| `veiculos` | Veículos dos clientes, identificados pela placa | N:1 com `clientes`; 1:N com `ordens_servico` |
| `servicos` | Catálogo de serviços (mão de obra) com preço | 1:N com `itens_servico` |
| `pecas` | Catálogo de peças e insumos, com estoque | 1:N com `itens_peca` |
| `ordens_servico` | A OS: cliente, veículo, status atual e as datas principais | N:1 com `clientes` e `veiculos`; 1:N com itens e histórico |
| `itens_servico` | Serviços incluídos numa OS | N:1 com `ordens_servico` e `servicos` |
| `itens_peca` | Peças incluídas numa OS, com quantidade | N:1 com `ordens_servico` e `pecas` |
| `ordens_servico_historico_status` | Uma linha por mudança de status, com data e hora. Base dos relatórios de tempo por etapa e da linha do tempo mostrada ao cliente | N:1 com `ordens_servico` |
| `usuarios` | Funcionários (`ADMIN`, `ATENDENTE`, `MECANICO`) com hash da senha | Nenhum |

Os itens guardam uma **cópia do nome e do preço** no momento da abertura da OS. Assim,
um reajuste no catálogo não altera orçamentos já emitidos.

## Regras garantidas pelo banco

| Regra | Como |
|---|---|
| Um CPF ou CNPJ por cliente | `UNIQUE` em `clientes.documento` |
| Uma placa por veículo | `UNIQUE` em `veiculos.placa` |
| Um e-mail por funcionário | `UNIQUE` em `usuarios.email` |
| Estoque nunca negativo | `CHECK (quantidade_disponivel >= 0)` em `pecas`, além do `UPDATE` condicional |
| OS só com cliente e veículo existentes | Chaves estrangeiras em `ordens_servico` |
| Histórico removido junto com a OS | `ON DELETE CASCADE` em `ordens_servico_historico_status` |
| Status sempre de um conjunto fechado | Tipo `ENUM` do PostgreSQL (`status_os`, `perfil_usuario`) |

### Índices

- Chaves estrangeiras de `veiculos`, `ordens_servico` e dos itens: buscas por cliente, por
  veículo e pelos itens de uma OS.
- `clientes.documento`, `veiculos.placa` e `usuarios.email`: buscas usadas no login (pelas
  Functions) e nas consultas por documento ou placa.
- `(ordem_servico_id, ocorrida_em)` em `ordens_servico_historico_status`: linha do tempo de
  uma OS e cálculo do tempo em cada status.

## Quem acessa o banco

| Quem | Acesso | Tabelas |
|---|---|---|
| API (`oficina-app`) | Leitura e escrita | Todas |
| Job de migration (`oficina-app`) | Altera o schema (Alembic) e cria os usuários de teste | Todas |
| λ `auth-cpf` | Só leitura | `clientes` (`id`, `ativo`) |
| λ `auth-funcionario` | Só leitura | `usuarios` (`id`, `senha_hash`, `perfil`, `ativo`) |

A API é a **dona do schema**. As Functions dependem só das colunas acima, e uma mudança
nelas exige ajuste coordenado com o `oficina-lambda-auth` (ver
[ADR-002](adr/ADR-002-login-100-serverless.md)).

## Evolução do schema

O schema é versionado com **Alembic**, em `migrations/versions/`. A cada deploy, o Job
`oficina-migrate` roda `alembic upgrade head` antes do rollout da API, uma única vez por
ambiente.

A migration da Fase 3 (`b7e4a1c2d9f0`):

- cria `ordens_servico_historico_status` e reconstrói o histórico das OS já existentes a
  partir das datas que a tabela `ordens_servico` já tinha;
- acrescenta `clientes.ativo`, com padrão `true` para os clientes existentes.

Ela tem `downgrade`, testado.

## Alternativas descartadas

| Alternativa | Por que não |
|---|---|
| **Amazon Aurora PostgreSQL** | Compatível com o código, mas a menor instância custa várias vezes a do RDS. Fica como evolução se o volume crescer. |
| **Amazon DynamoDB** | Sem chaves estrangeiras e sem a transação que junta baixa de estoque, OS e histórico. Os relatórios por status exigiriam agregação na aplicação. |
| **MongoDB (DocumentDB ou Atlas)** | O domínio não é feito de documentos independentes. Embutir cliente, veículo e peças na OS duplicaria dados e perderia a integridade entre eles. |
| **PostgreSQL em StatefulSet no EKS** (Fase 2) | Não atende ao requisito de banco gerenciado, e backup e alta disponibilidade ficariam com a equipe. |
| **SQLite** | Não suporta vários processos escrevendo ao mesmo tempo, que é o caso das réplicas da API. |
