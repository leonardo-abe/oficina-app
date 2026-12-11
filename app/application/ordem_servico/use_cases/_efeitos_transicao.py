"""Efeitos colaterais comuns a toda transição de status de OS (métrica + notificação).

Compartilhado por MudarStatusOrdemServicoUseCase e GerarOrcamentoUseCase, que são os
dois pontos onde uma OS muda de status.
"""

import logging
from collections.abc import Awaitable
from datetime import datetime

from app.application.ordem_servico.ports import MetricasOrdemServicoProtocol
from app.domain.ordem_servico.entities import TransicaoStatus

logger = logging.getLogger(__name__)


def registrar_metrica_transicao(
    metricas: MetricasOrdemServicoProtocol, transicao: TransicaoStatus, entrou_em: datetime
) -> None:
    metricas.registrar_transicao(
        status_anterior=transicao.status_anterior,
        status_novo=transicao.status_novo,
        segundos_no_status_anterior=(transicao.ocorrida_em - entrou_em).total_seconds(),
    )


async def notificar_sem_reverter(
    notificacao: Awaitable[None],
    metricas: MetricasOrdemServicoProtocol,
    ordem_id: int,
    operacao: str,
) -> None:
    """Executa a notificação ao cliente sem deixar uma falha dela desfazer a transição.

    A sessão do banco faz commit por request e rollback em qualquer exceção: se a
    notificação (SNS/SMTP, um terceiro) propagasse o erro, a mudança de status já
    gravada seria revertida por causa de um problema de integração. Aqui a falha vira
    log de erro + métrica de "falha em integração" (dashboard/alerta) e a OS segue.
    """
    try:
        await notificacao
    except Exception:
        # except amplo intencional: qualquer falha do canal de notificação (rede,
        # credencial, throttling do provedor...) tem o mesmo tratamento.
        logger.exception(
            "falha ao notificar cliente sobre a OS",
            extra={"ordem_id": ordem_id, "operacao": operacao, "integracao": "notificacao"},
        )
        metricas.registrar_falha_integracao(integracao="notificacao", operacao=operacao)
