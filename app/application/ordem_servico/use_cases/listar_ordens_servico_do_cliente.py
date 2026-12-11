from app.application.ordem_servico.dtos import OrdemServicoOutput
from app.application.ordem_servico.mappers import ordem_servico_to_output
from app.application.ordem_servico.ports import OrdemServicoRepositoryProtocol


class ListarOrdensServicoDoClienteUseCase:
    """OS do próprio cliente autenticado por CPF (cliente_id vem do JWT do cliente)."""

    def __init__(self, ordem_servico_repository: OrdemServicoRepositoryProtocol) -> None:
        self._ordem_servico_repository = ordem_servico_repository

    async def executar(
        self, cliente_id: int, limit: int = 50, offset: int = 0
    ) -> list[OrdemServicoOutput]:
        ordens = await self._ordem_servico_repository.listar_por_cliente(
            cliente_id, limit=limit, offset=offset
        )
        return [ordem_servico_to_output(ordem) for ordem in ordens]
