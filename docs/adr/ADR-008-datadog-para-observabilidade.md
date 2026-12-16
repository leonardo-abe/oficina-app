# ADR-008: Datadog como plataforma de observabilidade, configurado como código

- **Status:** aceita
- **Data:** 2026-12-12

## Contexto

A Fase 3 pede monitoramento de latência, consumo do cluster, healthcheck e uptime,
alertas de falha no processamento de OS, logs estruturados com correlação e dashboards de
negócio (volume diário de OS, tempo médio por status, erros de integração). O enunciado
sugere Datadog ou New Relic.

## Decisão

- **Datadog**, com:
  - **Agent e Cluster Agent** no EKS, instalados por Helm no Terraform do
    `oficina-infra-k8s`, coletando métricas do cluster, logs de todos os containers e
    traces;
  - **APM** na API com `ddtrace-run`, que instrumenta FastAPI, SQLAlchemy e o cliente da
    AWS;
  - **métricas de negócio** enviadas pela API via DogStatsD (`oficina.os.criadas`,
    `oficina.os.transicoes`, `oficina.os.tempo_no_status`, `oficina.os.falhas`,
    `oficina.integracao.falhas`);
  - **extensão do Datadog para Lambda** nas Functions, com traces, logs e a métrica
    `oficina.auth.tentativas`;
  - **logs em JSON** com `request_id`, `dd.trace_id` e `dd.span_id`, para ir do log ao
    trace;
  - **dashboard, 6 monitores e Synthetic test** de `/health` declarados no Terraform do
    `oficina-infra-k8s`.
- A API depende de uma porta (`MetricasOrdemServicoProtocol`), com dois adaptadores:
  `datadog` e `log`. Localmente as métricas vão para o log.

## Consequências

- Uma ferramenta só para métricas, logs, traces e monitoramento sintético, com correlação
  automática entre eles.
- Dashboards e alertas versionados e revisados em PR. Se a conta for recriada, o `apply`
  os reconstrói.
- O provider do Datadog no Terraform valida as chaves já no `plan`, então o pipeline do
  cluster precisa das chaves mesmo só para validar um PR.
- **Custo:** a conta usada é um trial de 14 dias. Num ambiente real, o custo é por host,
  por volume de logs e por trace indexado. Os processos dos nós não são coletados, para
  reduzir volume.
- Trocar de ferramenta exige trocar o adaptador de métricas da API, a instrumentação e o
  Terraform de monitoramento. O domínio e os casos de uso não mudam.

## Alternativas descartadas

- **New Relic:** atende os mesmos requisitos e tem plano gratuito permanente. O Datadog
  foi escolhido pela integração mais direta com EKS e Lambda (Helm chart e extensão
  oficiais) e pelo provider Terraform que cobre dashboard, monitores e Synthetic test.
- **CloudWatch, Prometheus e Grafana:** sem custo de licença, mas com mais peças para
  operar (Prometheus, Loki, Tempo e Grafana) e sem APM equivalente pronto.
