from app.application.ordem_servico.dtos import StatusOrdemServicoOutput, TransicaoStatusOutput
from app.application.ordem_servico.ports import OrdemServicoRepositoryProtocol
from app.domain.ordem_servico.exceptions import OrdemServicoNaoEncontradaError


class ConsultarStatusOrdemServicoUseCase:
    """Consulta de status (com a linha do tempo) feita pelo próprio cliente, autenticado
    por CPF - o cliente_id vem do JWT emitido pela Function de autenticação."""

    def __init__(self, ordem_servico_repository: OrdemServicoRepositoryProtocol) -> None:
        self._ordem_servico_repository = ordem_servico_repository

    async def executar(self, ordem_id: int, cliente_id: int) -> StatusOrdemServicoOutput:
        ordem = await self._ordem_servico_repository.buscar_por_id(ordem_id)

        # OS de outro cliente é tratada como inexistente (404) - não revela que o id existe.
        if ordem is None or ordem.cliente_id != cliente_id:
            raise OrdemServicoNaoEncontradaError(ordem_id)

        return StatusOrdemServicoOutput(
            id=ordem.id,
            status=ordem.status.value,
            recebida_em=ordem.recebida_em,
            execucao_iniciada_em=ordem.execucao_iniciada_em,
            finalizada_em=ordem.finalizada_em,
            historico=[
                TransicaoStatusOutput(
                    status_anterior=(
                        transicao.status_anterior.value if transicao.status_anterior else None
                    ),
                    status_novo=transicao.status_novo.value,
                    ocorrida_em=transicao.ocorrida_em,
                )
                for transicao in ordem.historico_status
            ],
        )
