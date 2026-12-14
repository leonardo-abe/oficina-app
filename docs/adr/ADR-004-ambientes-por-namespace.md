# ADR-004: Homologação e produção no mesmo cluster, separadas por namespace

- **Status:** aceita
- **Data:** 2026-12-12

## Contexto

O projeto precisa de dois ambientes (homologação na branch `develop` e produção na
`main`). Cada cluster EKS tem um custo fixo por hora, além dos nós, e consome crédito do
AWS Academy.

## Decisão

- **Um cluster EKS**, com os namespaces `oficina-homolog` e `oficina-prod`.
- **Um banco RDS por ambiente**, criado pelo `oficina-infra-db`.
- **Um API Gateway e um conjunto de Functions por ambiente**, criados pelo
  `oficina-lambda-auth`.
- Os parâmetros de cada ambiente ficam no SSM sob `/oficina/<ambiente>/...`, e os segredos
  ficam nos environments `homolog` e `production` do GitHub.
- Homologação roda com menos réplicas (1 a 3) que produção (2 a 10).

## Consequências

- Metade do custo do control plane do EKS e dos nós.
- Os dados ficam isolados de verdade, porque cada ambiente tem o próprio banco, o próprio
  segredo de JWT e o próprio gateway. Um token de homologação não vale em produção.
- **O isolamento de recursos dentro do cluster é menor.** Uma carga alta em homologação
  disputa os mesmos nós que produção. Os `requests` e `limits` dos pods e o limite de
  réplicas de homologação reduzem esse risco.
- Uma atualização do cluster (versão do Kubernetes, add-ons) afeta os dois ambientes ao
  mesmo tempo.

## Alternativas descartadas

- **Um cluster por ambiente:** isolamento completo, mas o dobro do custo fixo e do tempo
  para reconstruir a cada sessão do Academy. Seria a escolha numa conta real.
- **Um banco só, com dois schemas:** economizaria uma instância, mas um erro de migration
  em homologação poderia afetar produção.
