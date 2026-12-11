from app.application.ordem_servico.dtos import OrdemServicoOutput
from app.application.ordem_servico.ports import OrdemServicoRepositoryProtocol
from app.application.ordem_servico.use_cases.mudar_status_ordem_servico import (
    MudarStatusOrdemServicoUseCase,
)
from app.domain.ordem_servico.exceptions import OrdemServicoNaoEncontradaError
from app.domain.ordem_servico.value_objects import StatusOS


class DecidirOrcamentoExternoUseCase:
    """Permite ao próprio cliente aprovar/recusar o orçamento da sua OS.

    O cliente se autentica por CPF na Function serverless (fora desta API), que devolve
    um JWT com o id dele; o cliente_id que chega aqui vem desse token já validado.
    """

    def __init__(
        self,
        ordem_servico_repository: OrdemServicoRepositoryProtocol,
        mudar_status_use_case: MudarStatusOrdemServicoUseCase,
    ) -> None:
        self._ordem_servico_repository = ordem_servico_repository
        self._mudar_status_use_case = mudar_status_use_case

    async def executar(self, ordem_id: int, cliente_id: int, aprovar: bool) -> OrdemServicoOutput:
        ordem = await self._ordem_servico_repository.buscar_por_id(ordem_id)

        # OS de outro cliente vira 404, nunca 403: um 403 confirmaria a um cliente
        # autenticado que aquele id de OS existe (enumeração de OS alheias).
        if ordem is None or ordem.cliente_id != cliente_id:
            raise OrdemServicoNaoEncontradaError(ordem_id)

        novo_status = StatusOS.EM_EXECUCAO if aprovar else StatusOS.REPROVADA
        return await self._mudar_status_use_case.executar(ordem_id, novo_status)
