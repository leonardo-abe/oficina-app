# ADR-007: Escala horizontal da API com HPA por CPU

- **Status:** aceita (mantida da Fase 2)
- **Data:** 2026-12-12

## Contexto

O volume de requisições varia ao longo do dia (picos na abertura da oficina e no fim do
expediente). A API é stateless: o estado fica no RDS e a sessão fica no token.

## Decisão

- **HorizontalPodAutoscaler** (`autoscaling/v2`) na API, com alvo de **70% de CPU** média.
- Produção: de 2 a 10 réplicas. Homologação: de 1 a 3.
- O **metrics-server** é instalado como add-on gerenciado do EKS pelo `oficina-infra-k8s`.
- O node group do EKS vai de 2 a 4 nós `t3.medium`.
- A migration roda num **Job** separado, antes do rollout, para que várias réplicas
  subindo ao mesmo tempo não executem o Alembic em paralelo.

## Consequências

- A API acompanha a demanda sem intervenção manual, e o mínimo de 2 réplicas em produção
  mantém o serviço durante um rollout ou a perda de um nó.
- O banco não escala junto. O limite de conexões do RDS precisa comportar o máximo de
  réplicas vezes o tamanho do pool de cada uma.
- **Não há cluster autoscaler.** Se as réplicas não couberem nos nós existentes, ficam
  pendentes até um nó ser adicionado. Numa conta real, Karpenter ou o Cluster Autoscaler
  resolveria isso.
- As métricas de réplicas e de CPU aparecem no dashboard do Datadog.

## Alternativas descartadas

- **Escala por latência ou requisições por segundo** (métrica customizada via Datadog
  Cluster Agent): reage melhor a carga de I/O, mas acrescenta uma dependência externa no
  caminho da escala. Fica como evolução.
- **Réplicas fixas:** custo constante e sem reação a picos.
