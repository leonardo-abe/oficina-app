import logging

from app.domain.ordem_servico.value_objects import StatusOS

logger = logging.getLogger(__name__)


class LogMetricasOrdemServico:
    """Adapter sem dependência externa: registra cada métrica como log estruturado.

    Usado com METRICAS_BACKEND=log (desenvolvimento local, testes, CI) - não precisa de
    um Datadog Agent rodando para a aplicação funcionar.
    """

    def registrar_criacao(self) -> None:
        logger.debug("metrica", extra={"metrica": "oficina.os.criadas"})

    def registrar_transicao(
        self,
        status_anterior: StatusOS,
        status_novo: StatusOS,
        segundos_no_status_anterior: float,
    ) -> None:
        logger.debug(
            "metrica",
            extra={
                "metrica": "oficina.os.transicoes",
                "status_anterior": status_anterior.value,
                "status_novo": status_novo.value,
                "segundos_no_status_anterior": segundos_no_status_anterior,
            },
        )

    def registrar_falha_integracao(self, integracao: str, operacao: str) -> None:
        logger.debug(
            "metrica",
            extra={
                "metrica": "oficina.integracao.falhas",
                "integracao": integracao,
                "operacao": operacao,
            },
        )

    def registrar_falha_processamento(self, operacao: str, tipo: str) -> None:
        logger.debug(
            "metrica",
            extra={"metrica": "oficina.os.falhas", "operacao": operacao, "tipo": tipo},
        )
