from app.application.cliente.dtos import ClienteOutput
from app.application.cliente.mappers import cliente_to_output
from app.application.cliente.ports import ClienteRepositoryProtocol
from app.domain.cliente.exceptions import ClienteNaoEncontradoError


class BuscarClienteUseCase:
    def __init__(self, cliente_repository: ClienteRepositoryProtocol) -> None:
        self._cliente_repository = cliente_repository

    async def executar(self, cliente_id: int) -> ClienteOutput:
        cliente = await self._cliente_repository.buscar_por_id(cliente_id)
        if cliente is None:
            raise ClienteNaoEncontradoError(cliente_id)

        return cliente_to_output(cliente)
