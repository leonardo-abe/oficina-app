import json

from app.infrastructure.notificacao.sns_notificador_orcamento import (
    EVENTO_ORCAMENTO_GERADO,
    EVENTO_STATUS_ALTERADO,
    SnsNotificadorOrcamento,
)
from app.infrastructure.observabilidade.contexto_requisicao import request_id_atual

from ._fixtures import ordem_output_padrao

_TOPICO = "arn:aws:sns:us-east-1:123456789012:oficina-notificacoes"


class _FakeSnsClient:
    def __init__(self) -> None:
        self.publicacoes: list[dict] = []

    def publish(self, **kwargs) -> dict:
        self.publicacoes.append(kwargs)
        return {"MessageId": "1"}


async def test_orcamento_gerado_publica_evento_no_topico_com_atributo_de_tipo():
    sns = _FakeSnsClient()
    token = request_id_atual.set("req-123")
    try:
        await SnsNotificadorOrcamento(_TOPICO, cliente_sns=sns).notificar_orcamento_gerado(
            destinatario_nome="Maria",
            destinatario_email="maria@x.com",
            ordem=ordem_output_padrao(),
        )
    finally:
        request_id_atual.reset(token)

    [publicacao] = sns.publicacoes
    assert publicacao["TopicArn"] == _TOPICO
    assert publicacao["MessageAttributes"]["tipo"]["StringValue"] == EVENTO_ORCAMENTO_GERADO
    evento = json.loads(publicacao["Message"])
    assert evento["tipo"] == EVENTO_ORCAMENTO_GERADO
    assert evento["request_id"] == "req-123"
    assert evento["cliente"] == {"nome": "Maria", "email": "maria@x.com"}
    assert evento["ordem"]["id"] == 42
    assert evento["ordem"]["total"] == "140.00"
    assert evento["ordem"]["itens_peca"][0]["quantidade"] == 2


async def test_mudanca_status_publica_evento_de_status_alterado():
    sns = _FakeSnsClient()

    await SnsNotificadorOrcamento(_TOPICO, cliente_sns=sns).notificar_mudanca_status(
        destinatario_nome="Maria",
        destinatario_email="maria@x.com",
        ordem=ordem_output_padrao(),
    )

    evento = json.loads(sns.publicacoes[0]["Message"])
    assert evento["tipo"] == EVENTO_STATUS_ALTERADO
    assert evento["ordem"]["status"] == "AGUARDANDO_APROVACAO"
    assert evento["request_id"] is None
