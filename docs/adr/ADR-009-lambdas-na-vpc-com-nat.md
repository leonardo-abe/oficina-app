# ADR-009: Functions dentro da VPC, com NAT Gateway para a telemetria

- **Status:** aceita
- **Data:** 2026-12-13

## Contexto

As Functions de login precisam consultar o RDS, que não tem endereço público. Para isso
elas rodam dentro da VPC. Uma Lambda dentro da VPC não tem acesso à internet, e precisa
dele para:

- enviar traces, logs e métricas ao Datadog (extensão);
- ler o SSM Parameter Store (segredo do JWT e dados do banco).

## Decisão

- O `oficina-lambda-auth` tem uma stack de rede própria (`terraform/rede`), compartilhada
  pelos dois ambientes, com **subnets privadas** e um **NAT Gateway** na VPC default da
  conta, a mesma do cluster EKS e do RDS.
- As Functions que acessam o banco (`auth-cpf` e `auth-funcionario`) rodam nessas subnets.
- O authorizer e a `notificacao` não acessam o banco e rodam fora da VPC.
- O security group do RDS aceita a porta 5432 a partir do bloco de endereços da VPC.

## Consequências

- As Functions de login aparecem no Datadog junto com a API: tentativas de login, erros e
  latência ficam no mesmo lugar.
- **Custo:** o NAT Gateway cobra por hora e por GB trafegado. Ele é destruído ao fim de
  cada sessão (ação `destroy-rede` do pipeline).
- A partida a frio dentro da VPC é mais lenta. As Functions de login têm 512 MB de memória
  e timeout de 15 segundos.

## Alternativas descartadas

- **Sem telemetria no Datadog** (só logs no CloudWatch): sem NAT e sem custo extra, mas a
  autenticação, que é a parte mais sensível, ficaria fora do dashboard e dos alertas.
- **VPC endpoints para o SSM, sem NAT:** resolveria o SSM, mas não o envio ao Datadog, que
  é um serviço externo à AWS.
- **Function fora da VPC com o RDS público:** exporia o banco à internet.
