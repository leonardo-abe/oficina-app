from functools import lru_cache

from app.application.ordem_servico.ports import MetricasOrdemServicoProtocol
from app.shared.settings import settings


@lru_cache
def get_metricas_ordem_servico() -> MetricasOrdemServicoProtocol:
    # uma instância por processo: o cliente DogStatsd mantém o socket UDP aberto.
    if settings.metricas_backend == "datadog":
        from app.infrastructure.observabilidade.datadog_metricas_ordem_servico import (
            DatadogMetricasOrdemServico,
        )

        return DatadogMetricasOrdemServico()

    from app.infrastructure.observabilidade.log_metricas_ordem_servico import (
        LogMetricasOrdemServico,
    )

    return LogMetricasOrdemServico()
