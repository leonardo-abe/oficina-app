from typing import Protocol

from app.application.ordem_servico.dtos import TempoMedioStatusOutput
from app.domain.ordem_servico.entities import OrdemServico


class OrdemServicoRepositoryProtocol(Protocol):
    async def criar(self, ordem: OrdemServico) -> OrdemServico: ...

    async def buscar_por_id(self, ordem_id: int) -> OrdemServico | None: ...

    async def listar(self, limit: int = 50, offset: int = 0) -> list[OrdemServico]: ...

    async def listar_por_cliente(
        self, cliente_id: int, limit: int = 50, offset: int = 0
    ) -> list[OrdemServico]: ...

    async def atualizar(self, ordem: OrdemServico) -> OrdemServico: ...

    async def tempo_medio_por_status(self) -> list[TempoMedioStatusOutput]: ...
