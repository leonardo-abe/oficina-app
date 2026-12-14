# Registros de decisão de arquitetura (ADRs)

Cada ADR registra uma decisão: o contexto, o que foi decidido, as consequências e as
alternativas descartadas. As propostas maiores, que motivaram várias dessas decisões,
estão nas [RFCs](../rfc/).

| ADR | Decisão |
|---|---|
| [ADR-001](ADR-001-api-gateway-unico-com-authorizer.md) | Um único API Gateway, com Lambda authorizer e revalidação na API |
| [ADR-002](ADR-002-login-100-serverless.md) | Toda emissão de token em Functions serverless, inclusive a do funcionário |
| [ADR-003](ADR-003-manifestos-k8s-no-repositorio-da-app.md) | Manifestos Kubernetes da aplicação no repositório da aplicação (Kustomize) |
| [ADR-004](ADR-004-ambientes-por-namespace.md) | Homologação e produção no mesmo cluster, separadas por namespace |
| [ADR-005](ADR-005-nlb-interno-com-vpc-link.md) | API sem endereço público, atrás de um NLB interno e do VPC Link |
| [ADR-006](ADR-006-notificacao-assincrona-sns.md) | Notificação do cliente assíncrona, por SNS e Function |
| [ADR-007](ADR-007-escala-horizontal-com-hpa.md) | Escala horizontal da API com HPA por CPU |
| [ADR-008](ADR-008-datadog-para-observabilidade.md) | Datadog como plataforma de observabilidade, configurado como código |
| [ADR-009](ADR-009-lambdas-na-vpc-com-nat.md) | Functions dentro da VPC, com NAT Gateway para a telemetria |
| [ADR-010](ADR-010-integracao-entre-repositorios-via-ssm.md) | Integração entre os repositórios pelo SSM Parameter Store |

## RFCs

| RFC | Proposta |
|---|---|
| [RFC-001](../rfc/RFC-001-nuvem-aws.md) | Provedor de nuvem (AWS) e modelo de execução |
| [RFC-002](../rfc/RFC-002-banco-de-dados.md) | Banco de dados gerenciado (RDS PostgreSQL) |
| [RFC-003](../rfc/RFC-003-autenticacao.md) | Estratégia de autenticação e autorização |
