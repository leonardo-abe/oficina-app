# ADR-003: Manifestos Kubernetes da aplicação ficam no repositório da aplicação

- **Status:** aceita
- **Data:** 2026-12-12

## Contexto

O enunciado separa a "infraestrutura Kubernetes com Terraform" (`oficina-infra-k8s`) da
"aplicação principal executando no Kubernetes" (`oficina-app`). Era preciso decidir em
qual dos dois ficam o Deployment, o Service, o HPA, o ConfigMap e o Job de migration da
API.

## Decisão

- `oficina-infra-k8s` tem o **cluster**: EKS, node group, add-ons (metrics-server),
  Datadog Agent e a configuração de monitoramento no Datadog.
- `oficina-app` tem os **manifestos da aplicação**, em `k8s/`, organizados com
  **Kustomize**:
  - `k8s/base`: Deployment, Service, HPA e ConfigMap comuns;
  - `k8s/overlays/homolog` e `k8s/overlays/prod`: namespace, réplicas, limites do HPA e
    variáveis de cada ambiente;
  - `k8s/jobs`: Job de migration (Alembic e seed).
- O pipeline da app faz o build da imagem e aplica o overlay do ambiente com a tag do
  commit.

## Consequências

- Uma mudança na API que precisa de uma variável, porta ou probe nova vai num único PR,
  junto com o código.
- O pipeline do cluster não precisa saber qual versão da API está rodando, e o da app não
  precisa de permissão para alterar o cluster.
- O contrato entre os dois repositórios é pequeno: o nome do cluster, publicado no SSM
  pelo `oficina-infra-k8s`.
- Kustomize em vez de Helm: só há dois ambientes e as diferenças são poucas. Patches
  declarativos são mais fáceis de revisar num PR do que templates.

## Alternativas descartadas

- **Manifestos no `oficina-infra-k8s`:** toda mudança da API pediria dois PRs
  coordenados em dois repositórios.
- **Manifestos aplicados pelo Terraform** (`kubernetes_manifest`): misturaria o ciclo de
  vida do cluster com o de cada versão da aplicação, e o `plan` do cluster passaria a
  depender da imagem da API.
