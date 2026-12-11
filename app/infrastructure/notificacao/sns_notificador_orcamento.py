import asyncio
import json
from typing import Any

import boto3

from app.application.ordem_servico.dtos import OrdemServicoOutput
from app.infrastructure.observabilidade.contexto_requisicao import request_id_atual

# Tipos de evento = contrato com a Function de notificação (oficina-lambda-auth,
# função "notificacao"), que assina o tópico e filtra por este atributo.
EVENTO_ORCAMENTO_GERADO = "ORCAMENTO_GERADO"
EVENTO_STATUS_ALTERADO = "STATUS_ALTERADO"


class SnsNotificadorOrcamento:
    """Adapter serverless: publica o evento num tópico SNS e não envia e-mail aqui.

    Quem monta e entrega a mensagem ao cliente é a Function de notificação, inscrita no
    tópico. A API fica desacoplada do canal de entrega (e-mail hoje, SMS/WhatsApp
    amanhã) e não espera o envio - só a publicação no tópico.
    """

    def __init__(self, topic_arn: str, cliente_sns: Any | None = None) -> None:
        self._topic_arn = topic_arn
        # credenciais/região vêm da cadeia padrão do boto3: no EKS, o instance profile
        # (LabRole) dos nodes; localmente, as variáveis AWS_* do ambiente.
        self._sns = cliente_sns or boto3.client("sns")

    async def notificar_orcamento_gerado(
        self,
        destinatario_nome: str,
        destinatario_email: str,
        ordem: OrdemServicoOutput,
    ) -> None:
        await self._publicar(EVENTO_ORCAMENTO_GERADO, destinatario_nome, destinatario_email, ordem)

    async def notificar_mudanca_status(
        self,
        destinatario_nome: str,
        destinatario_email: str,
        ordem: OrdemServicoOutput,
    ) -> None:
        await self._publicar(EVENTO_STATUS_ALTERADO, destinatario_nome, destinatario_email, ordem)

    async def _publicar(
        self,
        tipo_evento: str,
        destinatario_nome: str,
        destinatario_email: str,
        ordem: OrdemServicoOutput,
    ) -> None:
        evento = {
            "tipo": tipo_evento,
            "request_id": request_id_atual.get(),
            "ordem": {
                "id": ordem.id,
                "status": ordem.status,
                "total": str(ordem.orcamento.total),
                "itens_servico": [
                    {"nome": item.nome, "valor": str(item.valor)} for item in ordem.itens_servico
                ],
                "itens_peca": [
                    {
                        "nome": item.nome,
                        "quantidade": item.quantidade,
                        "valor_total": str(item.valor_total),
                    }
                    for item in ordem.itens_peca
                ],
            },
            "cliente": {"nome": destinatario_nome, "email": destinatario_email},
        }
        # boto3 é síncrono - roda em thread para não travar o event loop.
        await asyncio.to_thread(
            self._sns.publish,
            TopicArn=self._topic_arn,
            Message=json.dumps(evento, ensure_ascii=False),
            MessageAttributes={
                "tipo": {"DataType": "String", "StringValue": tipo_evento},
            },
        )
