# ADR-006: Notificação do cliente assíncrona, por SNS e Function

- **Status:** aceita
- **Data:** 2026-12-13

## Contexto

O cliente deve ser avisado quando o orçamento fica pronto e quando o status da OS muda.
Na Fase 2 a API mandava o e-mail direto, de forma síncrona, dentro da mesma operação que
mudava o status. Se o envio falhasse, a mudança de status era desfeita.

## Decisão

- A API publica um evento (`ORCAMENTO_GERADO` ou `STATUS_ALTERADO`) num **tópico SNS** e
  não espera o envio.
- A Function `notificacao`, assinante do tópico, monta o e-mail e o entrega pelo SES ou,
  em contas sem SES, publicando o texto já formatado no tópico SNS `oficina-emails-<ambiente>`,
  assinado por e-mail.
- A publicação no SNS é feita dentro da mesma requisição que muda o status, e **uma falha
  na publicação é capturada** (`notificar_sem_reverter`). A transação segue para o commit,
  e a falha vira log de erro e a métrica `oficina.integracao.falhas`, que tem alerta no
  Datadog.
- A forma de notificar continua atrás de uma porta (`NotificadorOrcamentoProtocol`), com
  três adaptadores: `log`, `smtp` e `sns`, escolhidos pela variável `NOTIFICACAO_BACKEND`.

## Consequências

- O tempo de resposta da API não depende do provedor de e-mail.
- Uma falha no e-mail não impede o andamento da OS.
- O SNS invoca a Function de forma assíncrona, e a Lambda faz novas tentativas
  automáticas se a execução falhar.
- **Sem garantia de exatamente uma entrega**: o cliente pode receber um e-mail repetido
  em caso de nova tentativa.
- **Sem outbox:** como a publicação acontece antes do commit, se o commit falhar depois
  de publicar, o cliente recebe o aviso de uma mudança que não foi gravada; e se a
  publicação falhar, o aviso se perde (fica só o log e a métrica). Para avisos ao cliente
  isso é aceitável. Um padrão outbox (gravar o evento numa tabela na mesma transação e
  publicar depois) resolveria os dois casos, ao custo de uma tabela e de um processo a
  mais.
- O AWS Academy bloqueia o SES. Por isso, no lab, o e-mail sai pelo tópico SNS de e-mail:
  ele chega à caixa que confirmou a assinatura (a configurada em `EMAIL_NOTIFICACAO`), não
  ao endereço de cada cliente. Numa conta com SES, basta definir `EMAIL_REMETENTE` para o
  envio ir direto ao cliente, sem mudar código. Sem nenhum dos dois, a Function registra a
  notificação no log, que aparece no Datadog.

## Alternativas descartadas

- **E-mail síncrono na API** (como na Fase 2): acopla a mudança de status à
  disponibilidade do provedor de e-mail.
- **SQS entre o SNS e a Function:** daria fila de mensagens com falha (DLQ) e controle de
  vazão. É a evolução natural se o volume crescer; hoje o SNS invocando a Function direto
  atende.
- **EventBridge:** mais recursos de roteamento do que o necessário para um único tipo de
  consumidor.
