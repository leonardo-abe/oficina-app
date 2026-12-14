# RFC-002: Banco de dados gerenciado

| | |
|---|---|
| Status | Aceita |
| Data | 2026-12-12 |
| Escopo | `oficina-infra-db`, `oficina-app`, `oficina-lambda-auth` |

## Contexto

Na Fase 2 o PostgreSQL rodava como container dentro do cluster, com volume persistente.
A Fase 3 exige um banco **gerenciado**, provisionado por Terraform num repositório
próprio, e permite escolher qual banco, desde que a escolha seja justificada.

Quem acessa o banco:

- A API, para todo o domínio (clientes, veículos, catálogo, ordens de serviço, usuários).
- As Functions `auth-cpf` e `auth-funcionario`, só para leitura de `clientes` e
  `usuarios`.

## Proposta

**Amazon RDS for PostgreSQL 16**, uma instância por ambiente:

| | Homologação | Produção |
|---|---|---|
| Classe | `db.t3.micro` | `db.t3.small` |
| Disco | 20 GB `gp3`, até 30 GB automático | 20 GB `gp3`, até 50 GB automático |
| Backup automático | 1 dia | 7 dias |
| Multi-AZ | não | não (configurável por variável) |

Comum aos dois ambientes:

- **Sem endereço público.** O security group só aceita a porta 5432 a partir da VPC
  (cluster e Functions).
- **TLS obrigatório** (`rds.force_ssl = 1`). A API e as Functions conectam com o
  certificado da AWS.
- **Criptografia em repouso** do disco, dos backups e dos snapshots.
- **Senha gerada pelo Terraform** e gravada como `SecureString` no SSM Parameter Store,
  junto com host, porta, nome do banco e usuário. Ninguém copia a senha à mão.
- **Schema versionado pelo Alembic**, que roda num Job do Kubernetes a cada deploy da
  API. O repositório do banco cria a instância; a aplicação é dona do schema.

A modelagem (diagrama ER) está em [banco-de-dados.md](../banco-de-dados.md).

## Por que relacional

- **O domínio é fortemente conectado**: cliente → veículo → ordem de serviço → itens de
  serviço e de peça. Uma OS não existe sem cliente e veículo válidos, e um item de peça
  não existe sem a peça. Chaves estrangeiras garantem isso no próprio banco.
- **A baixa de estoque é concorrente.** Duas OS podem consumir a mesma peça ao mesmo
  tempo. A correção depende de um `UPDATE ... WHERE quantidade_disponivel >= :qtd`
  dentro de uma transação ACID, junto com a gravação da OS e do histórico de status.
- **Valores monetários exatos**: `NUMERIC` preserva o `Decimal` do domínio sem passar por
  ponto flutuante.
- **Relatórios por agregação**: tempo médio por status e volume de OS saem de consultas
  SQL simples sobre o histórico de status.

## Por que gerenciado

- Backup, aplicação de patches e substituição de hardware ficam com a AWS.
- O banco deixa de competir por CPU e memória com a API dentro do cluster, e o HPA da API
  pode escalar sem afetar o banco.
- O cluster passa a ser descartável: destruir e recriar o EKS não perde dados.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Amazon Aurora PostgreSQL** | Compatível com o código atual, mas a menor instância provisionada custa várias vezes a do RDS, e o Aurora Serverless v2 não escala a zero no Academy. Fica como evolução se o volume crescer. |
| **Amazon DynamoDB** | Sem chaves estrangeiras nem transações relacionais com a flexibilidade necessária para a baixa de estoque junto com a OS. Os relatórios por status exigiriam índices e agregações feitos na aplicação. |
| **MongoDB (DocumentDB ou Atlas)** | O domínio não é feito de documentos independentes. Embutir cliente, veículo e peças na OS duplicaria dados e perderia a integridade entre eles. |
| **PostgreSQL em StatefulSet no EKS** (como na Fase 2) | Não atende ao requisito de banco gerenciado. Backup e alta disponibilidade ficariam com a equipe. |

## Consequências

- O mesmo banco é lido por dois serviços (API e Functions de login). As Functions só
  fazem `SELECT` em `clientes` e `usuarios`, e a API continua sendo a única dona do schema.
  Ver [ADR-002](../adr/ADR-002-login-100-serverless.md).
- As Functions precisam rodar dentro da VPC para alcançar o RDS. Ver
  [ADR-009](../adr/ADR-009-lambdas-na-vpc-com-nat.md).
- Evoluções para um ambiente real: Multi-AZ em produção, `deletion_protection` e snapshot
  final ligados, réplica de leitura para relatórios e autenticação IAM no lugar de senha
  (o RDS já está com a autenticação IAM habilitada).
