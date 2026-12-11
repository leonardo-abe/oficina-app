from app.application.cliente.dtos import ClienteOutput
from app.application.cliente.mappers import cliente_to_output
from app.application.cliente.ports import ClienteRepositoryProtocol


class ListarClientesUseCase:
    def __init__(self, cliente_repository: ClienteRepositoryProtocol) -> None:
        self._cliente_repository = cliente_repository

    async def executar(self, limit: int = 50, offset: int = 0) -> list[ClienteOutput]:
        clientes = await self._cliente_repository.listar(limit=limit, offset=offset)

        return [
            cliente_to_output(cliente)
            for cliente in clientes
        ]
