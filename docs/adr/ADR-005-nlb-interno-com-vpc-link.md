# ADR-005: API sem endereço público, atrás de um NLB interno e do VPC Link

- **Status:** aceita
- **Data:** 2026-12-13

## Contexto

Na Fase 2 a API era exposta por um load balancer público. Na Fase 3 o API Gateway passa a
ser a porta de entrada, com o authorizer. Se a API continuasse pública, daria para chamar
o cluster direto e pular o gateway.

## Decisão

- O Service da API é do tipo `LoadBalancer` com as anotações de **NLB interno**
  (`aws-load-balancer-type: nlb` e `aws-load-balancer-internal: "true"`).
- O API Gateway chega ao NLB por um **VPC Link**.
- O deploy da app publica o hostname do NLB no SSM
  (`/oficina/<ambiente>/api/nlb_hostname`), e o `oficina-lambda-auth` o usa como destino
  da integração.
- O gateway envia o `requestId` dele no cabeçalho `X-Request-ID`, que a API usa como id de
  correlação nos logs.

## Consequências

- A única forma de chegar à API pela internet é pelo gateway, com authorizer e throttling.
- O NLB trabalha na camada 4 e não termina TLS. O trecho entre o gateway e o NLB fica
  dentro da VPC.
- **Ordem de criação:** o gateway só pode ser criado depois que a API estiver no ar, para
  o hostname do NLB existir no SSM. Isso está documentado no README do `oficina-app`.
- Recriar o Service da API troca o hostname do NLB, e o pipeline do `oficina-lambda-auth`
  precisa rodar de novo.

## Alternativas descartadas

- **ALB público com o gateway na frente:** o ALB continuaria alcançável sem passar pelo
  authorizer.
- **ALB interno com o AWS Load Balancer Controller:** permitiria roteamento por caminho,
  mas exige instalar o controller e uma IAM role para ele, que o Academy não permite
  criar. O NLB é provisionado pelo próprio controlador de nuvem do EKS, sem instalação.
