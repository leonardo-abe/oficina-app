# ADR-010: Integração entre os repositórios pelo SSM Parameter Store

- **Status:** aceita
- **Data:** 2026-12-12

## Contexto

Os 4 repositórios dependem uns dos outros em tempo de deploy: a app precisa do endereço do
banco e do nome do cluster; o gateway precisa do hostname do NLB da app; a app precisa do
tópico SNS criado junto com as Functions. Cada repositório tem o próprio Terraform state.

## Decisão

- Cada repositório **publica** o que os outros precisam no **SSM Parameter Store**, sob
  `/oficina/...`, e **lê** o que precisa dos outros por lá.
- Segredos (senha do banco, segredo do JWT) são `SecureString`. Os outros valores são
  `String`.
- O contrato completo (parâmetro, quem grava, quem lê) está no README do `oficina-app`, na
  seção "Como os repositórios se integram".

## Consequências

- Nenhum repositório lê o Terraform state de outro, e cada um pode trocar a forma de
  provisionar sem quebrar os demais, desde que mantenha os parâmetros.
- A ordem de criação importa: banco e cluster primeiro, depois a app, depois o gateway. A
  ordem está documentada no README do `oficina-app`.
- O parâmetro do SNS é opcional para a app: sem ele, a notificação vai para o log, e a app
  sobe mesmo antes do `oficina-lambda-auth`.

## Alternativas descartadas

- **`terraform_remote_state`:** acoplaria cada repositório ao formato do state do outro e
  daria a cada pipeline permissão de leitura nos states alheios, que contêm segredos.
- **Valores copiados à mão para os secrets do GitHub:** frágil numa conta que muda a cada
  sessão do Academy; um endereço desatualizado quebraria o deploy sem aviso.
