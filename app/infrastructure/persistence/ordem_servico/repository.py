from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.ordem_servico.dtos import TempoMedioStatusOutput
from app.domain.ordem_servico.entities import (
    ItemPeca,
    ItemServico,
    OrdemServico,
    TransicaoStatus,
)
from app.domain.ordem_servico.value_objects import StatusOS
from app.domain.shared.value_objects import Money
from app.infrastructure.persistence.ordem_servico.models import (
    HistoricoStatusModel,
    ItemPecaModel,
    ItemServicoModel,
    OrdemServicoModel,
)

# a listagem administrativa prioriza OS mais "urgentes" (mais perto da entrega) primeiro;
# status fora do mapa (FINALIZADA/ENTREGUE) nunca aparecem aqui - são excluídos abaixo.
_PRIORIDADE_STATUS_LISTAGEM = {
    StatusOS.EM_EXECUCAO: 0,
    StatusOS.AGUARDANDO_APROVACAO: 1,
    StatusOS.EM_DIAGNOSTICO: 2,
    StatusOS.RECEBIDA: 3,
}
_STATUS_EXCLUIDOS_DA_LISTAGEM = (StatusOS.FINALIZADA, StatusOS.ENTREGUE)

_CARREGAR_AGREGADO = (
    selectinload(OrdemServicoModel.itens_servico),
    selectinload(OrdemServicoModel.itens_peca),
    selectinload(OrdemServicoModel.historico_status),
)


class SQLAlchemyOrdemServicoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def criar(self, ordem: OrdemServico) -> OrdemServico:
        model = OrdemServicoModel(
            cliente_id=ordem.cliente_id,
            veiculo_id=ordem.veiculo_id,
            status=ordem.status,
            recebida_em=ordem.recebida_em,
            execucao_iniciada_em=ordem.execucao_iniciada_em,
            finalizada_em=ordem.finalizada_em,
            itens_servico=[
                ItemServicoModel(
                    servico_id=item.servico_id, nome=item.nome, valor=item.valor.valor
                )
                for item in ordem.itens_servico
            ],
            itens_peca=[
                ItemPecaModel(
                    peca_id=item.peca_id,
                    nome=item.nome,
                    quantidade=item.quantidade,
                    valor_unitario=item.valor_unitario.valor,
                )
                for item in ordem.itens_peca
            ],
            historico_status=[self._transicao_to_model(t) for t in ordem.historico_status],
        )
        self._session.add(model)
        # flush() já popula os ids autoincrementados de model e dos filhos em cascata
        # (via relationship); refresh() aqui expiraria as coleções e o acesso a
        # model.itens_servico/itens_peca faria lazy-load síncrono, que não funciona
        # no motor assíncrono (MissingGreenlet).
        await self._session.flush()
        return self._to_entity(model)

    async def buscar_por_id(self, ordem_id: int) -> OrdemServico | None:
        model = await self._buscar_model_com_itens(ordem_id)
        return self._to_entity(model) if model else None

    async def listar(self, limit: int = 50, offset: int = 0) -> list[OrdemServico]:
        prioridade = case(
            *(
                (OrdemServicoModel.status == status.value, prioridade)
                for status, prioridade in _PRIORIDADE_STATUS_LISTAGEM.items()
            ),
            else_=len(_PRIORIDADE_STATUS_LISTAGEM),
        )
        resultado = await self._session.execute(
            select(OrdemServicoModel)
            .options(*_CARREGAR_AGREGADO)
            .where(
                OrdemServicoModel.status.notin_(
                    [status.value for status in _STATUS_EXCLUIDOS_DA_LISTAGEM]
                )
            )
            # exclusão lógica: finalizadas/entregues continuam no banco e acessíveis via
            # buscar_por_id, só não aparecem nesta listagem administrativa.
            .order_by(prioridade, OrdemServicoModel.recebida_em.asc())
            .limit(limit)
            .offset(offset)
        )
        return [self._to_entity(model) for model in resultado.scalars().all()]

    async def listar_por_cliente(
        self, cliente_id: int, limit: int = 50, offset: int = 0
    ) -> list[OrdemServico]:
        # visão do próprio cliente: todas as OS dele (inclusive finalizadas/entregues),
        # mais recentes primeiro.
        resultado = await self._session.execute(
            select(OrdemServicoModel)
            .options(*_CARREGAR_AGREGADO)
            .where(OrdemServicoModel.cliente_id == cliente_id)
            .order_by(OrdemServicoModel.recebida_em.desc())
            .limit(limit)
            .offset(offset)
        )
        return [self._to_entity(model) for model in resultado.scalars().all()]

    async def atualizar(self, ordem: OrdemServico) -> OrdemServico:
        # busca com os itens já carregados (não usa session.get()) porque o identity map
        # é por referência fraca: o model da consulta anterior pode já ter sido coletado
        # pelo GC, e um session.get() puro traria um model novo sem itens_servico/itens_peca
        # carregados - _to_entity acessando essas coleções lazy dispararia uma query
        # síncrona fora do greenlet do SQLAlchemy async (MissingGreenlet).
        model = await self._buscar_model_com_itens(ordem.id)
        model.status = ordem.status
        model.execucao_iniciada_em = ordem.execucao_iniciada_em
        model.finalizada_em = ordem.finalizada_em
        # o histórico é append-only: só as transições que a entidade ganhou desde a
        # leitura (as que passam do tamanho já persistido) viram linhas novas.
        for transicao in ordem.historico_status[len(model.historico_status) :]:
            model.historico_status.append(self._transicao_to_model(transicao))
        await self._session.flush()
        return self._to_entity(model)

    async def tempo_medio_por_status(self) -> list[TempoMedioStatusOutput]:
        # para cada transição, a próxima transição da mesma OS marca a saída do status;
        # a diferença entre as duas é o tempo que a OS ficou naquele status.
        saida = (
            func.lead(HistoricoStatusModel.ocorrida_em)
            .over(
                partition_by=HistoricoStatusModel.ordem_servico_id,
                order_by=HistoricoStatusModel.ocorrida_em,
            )
            .label("saiu_em")
        )
        passagens = select(
            HistoricoStatusModel.status_novo.label("status"),
            HistoricoStatusModel.ocorrida_em.label("entrou_em"),
            saida,
        ).subquery()
        duracao_segundos = func.extract("epoch", passagens.c.saiu_em - passagens.c.entrou_em)

        resultado = await self._session.execute(
            select(
                passagens.c.status,
                func.count().label("quantidade"),
                func.avg(duracao_segundos).label("media_segundos"),
            )
            .where(passagens.c.saiu_em.is_not(None))
            .group_by(passagens.c.status)
            .order_by(passagens.c.status)
        )
        return [
            TempoMedioStatusOutput(
                status=StatusOS(linha.status).value,
                quantidade_passagens=linha.quantidade,
                tempo_medio_horas=float(linha.media_segundos) / 3600,
            )
            for linha in resultado.all()
        ]

    async def _buscar_model_com_itens(self, ordem_id: int) -> OrdemServicoModel | None:
        resultado = await self._session.execute(
            select(OrdemServicoModel)
            .options(*_CARREGAR_AGREGADO)
            .where(OrdemServicoModel.id == ordem_id)
        )
        return resultado.scalar_one_or_none()

    @staticmethod
    def _transicao_to_model(transicao: TransicaoStatus) -> HistoricoStatusModel:
        return HistoricoStatusModel(
            status_anterior=transicao.status_anterior,
            status_novo=transicao.status_novo,
            ocorrida_em=transicao.ocorrida_em,
        )

    @staticmethod
    def _to_entity(model: OrdemServicoModel) -> OrdemServico:
        return OrdemServico(
            id=model.id,
            cliente_id=model.cliente_id,
            veiculo_id=model.veiculo_id,
            status=StatusOS(model.status),
            recebida_em=model.recebida_em,
            execucao_iniciada_em=model.execucao_iniciada_em,
            finalizada_em=model.finalizada_em,
            itens_servico=[
                ItemServico(
                    id=item.id,
                    servico_id=item.servico_id,
                    nome=item.nome,
                    valor=Money(valor=item.valor),
                )
                for item in model.itens_servico
            ],
            itens_peca=[
                ItemPeca(
                    id=item.id,
                    peca_id=item.peca_id,
                    nome=item.nome,
                    quantidade=item.quantidade,
                    valor_unitario=Money(valor=item.valor_unitario),
                )
                for item in model.itens_peca
            ],
            historico_status=[
                TransicaoStatus(
                    status_anterior=(
                        StatusOS(item.status_anterior) if item.status_anterior else None
                    ),
                    status_novo=StatusOS(item.status_novo),
                    ocorrida_em=item.ocorrida_em,
                )
                for item in model.historico_status
            ],
        )
