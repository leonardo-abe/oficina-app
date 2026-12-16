# RFC-001: Provedor de nuvem e modelo de execução

| | |
|---|---|
| Status | Aceita |
| Data | 2026-12-12 |
| Escopo | Os 4 repositórios |

## Contexto

Na Fase 2 a API já rodava em Kubernetes, com o PostgreSQL dentro do próprio cluster. A
Fase 3 pede:

- Um **API Gateway** na frente do sistema, protegendo as rotas sensíveis.
- Uma **Function serverless** para autenticar o cliente pelo CPF.
- Um **banco de dados gerenciado**, provisionado por Terraform.
- O cluster Kubernetes e o banco provisionados por Terraform, cada um no seu repositório,
  com deploy automatizado.

O projeto precisa caber num orçamento de estudante e ser reconstruído do zero a cada
sessão, porque a conta usada expira em poucas horas.

## Proposta

Usar a **AWS**, na conta do **AWS Academy Learner Lab**, com:

| Necessidade | Serviço |
|---|---|
| API Gateway | Amazon API Gateway (HTTP API) |
| Functions serverless | AWS Lambda (Python 3.13) |
| Kubernetes gerenciado | Amazon EKS (2 a 4 nós `t3.medium`) |
| Banco gerenciado | Amazon RDS for PostgreSQL 16 |
| Mensageria da notificação | Amazon SNS: tópico de eventos das OS e tópico de e-mail (o AWS Academy bloqueia o SES; numa conta com SES, o envio vai direto ao cliente) |
| Configuração compartilhada entre repositórios | SSM Parameter Store |
| State do Terraform | Bucket S3, criado pelo próprio pipeline |
| Registro de imagens | GitHub Container Registry (GHCR) |

Todos os recursos são criados por Terraform ou pelos pipelines do GitHub Actions. Nenhum é
criado manualmente no console.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| **Azure** (AKS, Functions, API Management, Azure Database for PostgreSQL) | Atende tecnicamente, mas não há conta de estudo equivalente ao Academy com créditos para o grupo. O API Management também tem provisionamento lento (dezenas de minutos), o que pesa numa conta que precisa ser reconstruída a cada sessão. |
| **GCP** (GKE, Cloud Functions, API Gateway, Cloud SQL) | Mesmo motivo do crédito. O GKE Autopilot seria mais barato que o EKS, mas a equipe já tinha a infraestrutura da Fase 2 escrita para AWS. |
| **Manter tudo dentro do cluster** (Kong ou NGINX como gateway, Knative ou OpenFaaS para Functions, Postgres em StatefulSet) | Não atende ao requisito de banco gerenciado nem ao espírito de Function serverless. A operação de banco e de gateway ficaria com a equipe. |

## Consequências

**Positivas**

- Todos os requisitos têm um serviço gerenciado correspondente na mesma conta e na mesma
  rede (VPC), sem tráfego entre nuvens.
- A `LabRole` do Academy já tem as permissões necessárias para EKS, RDS, Lambda, API
  Gateway, SNS e SSM.

**Negativas e mitigações**

- **A sessão do Academy expira e às vezes troca de conta.** Mitigação: tudo é código; a
  ordem para reconstruir o ambiente está no README do `oficina-app`, e o bucket de state é
  criado pelo próprio pipeline.
- **Não é possível criar IAM roles próprias.** Todas as Functions, o cluster e os nós
  usam a `LabRole`. Numa conta real, cada componente teria a própria role com privilégio
  mínimo.
- **Custo por hora do EKS, do NAT Gateway e do RDS.** Mitigação: os pipelines têm a ação
  `destroy`, e o ambiente é destruído ao fim de cada sessão.
