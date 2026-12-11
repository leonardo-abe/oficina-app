from app.application.ordem_servico.dtos import TempoMedioStatusOutput
from app.application.ordem_servico.ports import OrdemServicoRepositoryProtocol


class CalcularTempoMedioPorStatusUseCase:
    """Tempo médio que as OS passam em cada etapa (Diagnóstico, Execução,
    Finalização...), calculado a partir do histórico de status no banco.

    É a mesma informação do painel "tempo médio por status" do Datadog, mas sobre todo
    o histórico persistido - o painel cobre só a janela de retenção das métricas.
    """

    def __init__(self, ordem_servico_repository: OrdemServicoRepositoryProtocol) -> None:
        self._ordem_servico_repository = ordem_servico_repository

    async def executar(self) -> list[TempoMedioStatusOutput]:
        return await self._ordem_servico_repository.tempo_medio_por_status()
