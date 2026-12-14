# Kubernetes (`/k8s`)

Manifestos da **aplicação** (API + migration), organizados com Kustomize. O cluster EKS
é provisionado pelo repositório [oficina-infra-k8s](https://github.com/leonardo-abe/oficina-infra-k8s)
(que também instala o `metrics-server` e o Datadog Agent) e os bancos RDS pelo
[oficina-infra-db](https://github.com/leonardo-abe/oficina-infra-db).

```
k8s/
├── base/                 # comum aos dois ambientes (sem namespace fixo)
│   ├── configmap.yaml    # variáveis não sensíveis + Datadog (DD_SERVICE, logs JSON)
│   ├── deployment.yaml   # API com ddtrace-run (APM), probes em /health
│   ├── service.yaml      # NLB interno - só o API Gateway (VPC Link) chega nele
│   └── hpa.yaml          # autoscaling por CPU (70%)
├── overlays/
│   ├── homolog/          # namespace oficina-homolog, 1-3 réplicas, DD_ENV=homolog
│   └── prod/             # namespace oficina-prod, 2-10 réplicas, DD_ENV=prod
├── jobs/
│   └── migrate-job.yaml  # alembic upgrade head + seed, roda ANTES do Deployment
└── secret.yaml.example   # só referência para deploy manual
```

| Ambiente | Branch | Namespace | Réplicas (HPA) | Banco |
|---|---|---|---|---|
| Homologação | `develop` | `oficina-homolog` | 1 a 3 | RDS `oficina-homolog` |
| Produção | `main` | `oficina-prod` | 2 a 10 | RDS `oficina-prod` |

## Deploy automático (caminho normal)

O CI/CD ([`.github/workflows/ci-cd.yml`](../.github/workflows/ci-cd.yml)) faz tudo a
cada push em `develop` ou `main`:

1. Lê do SSM Parameter Store o nome do cluster e as credenciais do RDS do ambiente.
2. Cria/atualiza o namespace, o Secret `oficina-secrets` (`DATABASE_URL`,
   `JWT_SECRET_KEY`, senhas de seed) e o ConfigMap `oficina-runtime` (backend de
   notificação, tópico SNS, versão).
3. Roda o Job de migration e espera completar.
4. Aplica o overlay com a imagem do commit (`kustomize edit set image`), espera o
   rollout e faz um smoke test em `/health`.
5. Grava o hostname do NLB interno em `/oficina/<ambiente>/api/nlb_hostname` - o VPC
   Link do API Gateway (oficina-lambda-auth) aponta para ele. O NLB não tem endereço
   público: o único caminho de fora para a API é o API Gateway.

> Antes de destruir o cluster, apague os Services para o NLB não ficar órfão na VPC:
> `kubectl delete svc oficina-api -n oficina-prod` e o mesmo com `-n oficina-homolog`.

## Deploy manual (diagnóstico)

Com `kubectl` apontando para o cluster (`aws eks update-kubeconfig --name oficina`):

```bash
AMBIENTE=homolog            # ou prod
NAMESPACE=oficina-$AMBIENTE
TAG=<sha-do-commit>         # imagem já publicada no GHCR

kubectl apply -f overlays/$AMBIENTE/namespace.yaml
# Secret e ConfigMap de runtime: ver secret.yaml.example
kubectl kustomize overlays/$AMBIENTE | yq 'select(.kind == "ConfigMap")' | kubectl apply -f -
sed "s|:local|:$TAG|" jobs/migrate-job.yaml | kubectl apply -n $NAMESPACE -f -
kubectl wait --for=condition=complete job/oficina-migrate -n $NAMESPACE --timeout=180s
(cd overlays/$AMBIENTE && kustomize edit set image ghcr.io/leonardo-abe/oficina-app=ghcr.io/leonardo-abe/oficina-app:$TAG)
kubectl apply -k overlays/$AMBIENTE
```

Para ver o que seria aplicado sem aplicar: `kubectl kustomize overlays/prod`.

## Imagem

`ghcr.io/leonardo-abe/oficina-app:<sha>` - sempre a tag do commit (imutável), nunca
`latest`. O pacote no GHCR precisa estar **público** para os nodes do EKS puxarem sem
credencial (GitHub → Packages → oficina-app → Package settings → Change visibility).

## Observabilidade

O Datadog Agent (DaemonSet instalado pelo oficina-infra-k8s) expõe DogStatsD e APM na
porta do host. O Deployment aponta `DD_AGENT_HOST` para o IP do node e marca os pods com
`tags.datadoghq.com/service` e `tags.datadoghq.com/env`, o que liga métricas de
container, traces e logs ao mesmo serviço e ambiente no Datadog.

## Testar o HPA

```bash
kubectl get hpa -n oficina-prod -w
# em outro terminal, gere carga (ex.: hey/k6) contra a URL do API Gateway
```
