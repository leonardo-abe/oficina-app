from app.application.cliente.ports import ClienteRepositoryProtocol
from app.application.ordem_servico.dtos import OrdemServicoOutput
from app.application.ordem_servico.mappers import ordem_servico_to_output
from app.application.ordem_servico.ports import (
    MetricasOrdemServicoProtocol,
    NotificadorOrcamentoProtocol,
    OrdemServicoRepositoryProtocol,
)
from app.application.ordem_servico.use_cases._efeitos_transicao import (
    notificar_sem_reverter,
    registrar_metrica_transicao,
)
from app.domain.cliente.exceptions import ClienteNaoEncontradoError
from app.domain.ordem_servico.exceptions import OrdemServicoNaoEncontradaError
from app.domain.ordem_servico.value_objects import StatusOS


class GerarOrcamentoUseCase:
    def __init__(
        self,
        ordem_servico_repository: OrdemServicoRepositoryProtocol,
        cliente_repository: ClienteRepositoryProtocol,
        notificador: NotificadorOrcamentoProtocol,
        metricas: MetricasOrdemServicoProtocol,
    ) -> None:
        self._ordem_servico_repository = ordem_servico_repository
        self._cliente_repository = cliente_repository
        self._notificador = notificador
        self._metricas = metricas

    async def executar(self, ordem_id: int) -> OrdemServicoOutput:
        ordem = await self._ordem_servico_repository.buscar_por_id(ordem_id)
        if ordem is None:
            raise OrdemServicoNaoEncontradaError(ordem_id)

        cliente = await self._cliente_repository.buscar_por_id(ordem.cliente_id)
        if cliente is None:
            raise ClienteNaoEncontradoError(ordem.cliente_id)

        entrou_no_status_anterior_em = ordem.entrou_no_status_atual_em
        transicao = ordem.mudar_status(StatusOS.AGUARDANDO_APROVACAO)
        atualizada = await self._ordem_servico_repository.atualizar(ordem)
        resultado = ordem_servico_to_output(atualizada)
        registrar_metrica_transicao(self._metricas, transicao, entrou_no_status_anterior_em)

        # a notificação acontece depois da transição já persistida - se o envio falhar
        # (SNS/SMTP fora do ar, etc.), a OS já está em AGUARDANDO_APROVACAO e pode ser
        # reconsultada/reenviada, em vez de a ação inteira falhar por um problema de terceiro.
        await notificar_sem_reverter(
            self._notificador.notificar_orcamento_gerado(
                destinatario_nome=cliente.nome,
                destinatario_email=cliente.email,
                ordem=resultado,
            ),
            metricas=self._metricas,
            ordem_id=ordem_id,
            operacao="orcamento_gerado",
        )

        return resultado
