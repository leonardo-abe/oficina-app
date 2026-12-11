from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from app.domain.ordem_servico.entities.item_peca import ItemPeca
from app.domain.ordem_servico.entities.item_servico import ItemServico
from app.domain.ordem_servico.entities.transicao_status import TransicaoStatus
from app.domain.ordem_servico.exceptions.ordem_servico_sem_itens import OrdemServicoSemItensError
from app.domain.ordem_servico.exceptions.transicao_status_invalida import (
    TransicaoStatusInvalidaError,
)
from app.domain.ordem_servico.value_objects import Orcamento, StatusOS
from app.domain.shared.value_objects import Money

_TRANSICOES_VALIDAS: dict[StatusOS, frozenset[StatusOS]] = {
    StatusOS.RECEBIDA: frozenset({StatusOS.EM_DIAGNOSTICO, StatusOS.CANCELADA}),
    StatusOS.EM_DIAGNOSTICO: frozenset({StatusOS.AGUARDANDO_APROVACAO, StatusOS.CANCELADA}),
    StatusOS.AGUARDANDO_APROVACAO: frozenset(
        {StatusOS.EM_EXECUCAO, StatusOS.REPROVADA, StatusOS.CANCELADA}
    ),
    StatusOS.EM_EXECUCAO: frozenset({StatusOS.FINALIZADA}),
    StatusOS.FINALIZADA: frozenset({StatusOS.ENTREGUE}),
    StatusOS.ENTREGUE: frozenset(),
    StatusOS.REPROVADA: frozenset(),
    StatusOS.CANCELADA: frozenset(),
}


@dataclass
class OrdemServico:
    cliente_id: int
    veiculo_id: int
    id: int | None = None
    status: StatusOS = StatusOS.RECEBIDA
    itens_servico: list[ItemServico] = field(default_factory=list)
    itens_peca: list[ItemPeca] = field(default_factory=list)
    recebida_em: datetime = field(default_factory=lambda: datetime.now(UTC))
    execucao_iniciada_em: datetime | None = None
    finalizada_em: datetime | None = None
    historico_status: list[TransicaoStatus] = field(default_factory=list)

    def __post_init__(self) -> None:
        # OS nova (ainda sem id) nasce com a transição de abertura; OS reconstituída do
        # banco já traz o histórico persistido e não ganha uma entrada duplicada.
        if self.id is None and not self.historico_status:
            self.historico_status.append(
                TransicaoStatus(status_novo=self.status, ocorrida_em=self.recebida_em)
            )

    @property
    def entrou_no_status_atual_em(self) -> datetime:
        if self.historico_status:
            return self.historico_status[-1].ocorrida_em
        return self.recebida_em

    def adicionar_item_servico(self, item: ItemServico) -> None:
        self.itens_servico.append(item)

    def adicionar_item_peca(self, item: ItemPeca) -> None:
        self.itens_peca.append(item)

    def validar_possui_itens(self) -> None:
        if not self.itens_servico and not self.itens_peca:
            raise OrdemServicoSemItensError

    def mudar_status(self, novo_status: StatusOS) -> TransicaoStatus:
        if novo_status not in _TRANSICOES_VALIDAS[self.status]:
            raise TransicaoStatusInvalidaError(self.id, self.status, novo_status)

        agora = datetime.now(UTC)
        transicao = TransicaoStatus(
            status_anterior=self.status, status_novo=novo_status, ocorrida_em=agora
        )
        self.historico_status.append(transicao)
        self.status = novo_status
        if novo_status == StatusOS.EM_EXECUCAO:
            self.execucao_iniciada_em = agora
        elif novo_status == StatusOS.FINALIZADA:
            self.finalizada_em = agora
        return transicao

    def calcular_orcamento(self) -> Orcamento:
        total_servicos = Money(valor=Decimal("0.00"))
        for item in self.itens_servico:
            total_servicos = total_servicos.somar(item.valor)

        total_pecas = Money(valor=Decimal("0.00"))
        for item in self.itens_peca:
            total_pecas = total_pecas.somar(item.valor_total)

        return Orcamento(total_servicos=total_servicos, total_pecas=total_pecas)
