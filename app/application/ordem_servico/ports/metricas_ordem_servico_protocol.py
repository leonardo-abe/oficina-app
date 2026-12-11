from typing import Protocol

from app.domain.ordem_servico.value_objects import StatusOS


class MetricasOrdemServicoProtocol(Protocol):
    """Métricas de negócio das OS - alimentam os dashboards e monitores (Datadog).

    Fica na aplicação como porta para os casos de uso não conhecerem o fornecedor de
    observabilidade: trocar Datadog por New Relic/Prometheus é só um novo adapter.
    """

    def registrar_criacao(self) -> None: ...

    def registrar_transicao(
        self,
        status_anterior: StatusOS,
        status_novo: StatusOS,
        segundos_no_status_anterior: float,
    ) -> None: ...

    def registrar_falha_integracao(self, integracao: str, operacao: str) -> None: ...

    def registrar_falha_processamento(self, operacao: str, tipo: str) -> None: ...
