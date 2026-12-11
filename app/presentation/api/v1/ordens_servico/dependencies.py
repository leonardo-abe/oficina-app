from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ordem_servico.ports import (
    MetricasOrdemServicoProtocol,
    NotificadorOrcamentoProtocol,
)
from app.application.ordem_servico.use_cases import (
    BuscarOrdemServicoUseCase,
    CalcularTempoMedioExecucaoUseCase,
    CalcularTempoMedioPorStatusUseCase,
    ConsultarStatusOrdemServicoUseCase,
    CriarOrdemServicoUseCase,
    DecidirOrcamentoExternoUseCase,
    GerarOrcamentoUseCase,
    ListarOrdensServicoDoClienteUseCase,
    ListarOrdensServicoUseCase,
    MudarStatusOrdemServicoUseCase,
)
from app.infrastructure.db.session import get_session
from app.infrastructure.notificacao.log_notificador_orcamento import LogNotificadorOrcamento
from app.infrastructure.notificacao.smtp_notificador_orcamento import SmtpNotificadorOrcamento
from app.infrastructure.notificacao.sns_notificador_orcamento import SnsNotificadorOrcamento
from app.infrastructure.observabilidade.metricas import get_metricas_ordem_servico
from app.infrastructure.persistence.cliente.repository import SQLAlchemyClienteRepository
from app.infrastructure.persistence.ordem_servico.repository import (
    SQLAlchemyOrdemServicoRepository,
)
from app.infrastructure.persistence.peca.repository import SQLAlchemyPecaRepository
from app.infrastructure.persistence.servico.repository import SQLAlchemyServicoRepository
from app.infrastructure.persistence.veiculo.repository import SQLAlchemyVeiculoRepository
from app.presentation.api.v1.clientes.dependencies import get_cliente_repository
from app.presentation.api.v1.ordens_servico.controller import OrdemServicoController
from app.presentation.api.v1.pecas.dependencies import get_peca_repository
from app.presentation.api.v1.servicos.dependencies import get_servico_repository
from app.presentation.api.v1.veiculos.dependencies import get_veiculo_repository
from app.shared.settings import settings


def get_ordem_servico_repository(
    session: AsyncSession = Depends(get_session),
) -> SQLAlchemyOrdemServicoRepository:
    return SQLAlchemyOrdemServicoRepository(session=session)


def get_metricas() -> MetricasOrdemServicoProtocol:
    return get_metricas_ordem_servico()


def get_criar_ordem_servico_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
    cliente_repository: SQLAlchemyClienteRepository = Depends(get_cliente_repository),
    veiculo_repository: SQLAlchemyVeiculoRepository = Depends(get_veiculo_repository),
    servico_repository: SQLAlchemyServicoRepository = Depends(get_servico_repository),
    peca_repository: SQLAlchemyPecaRepository = Depends(get_peca_repository),
    metricas: MetricasOrdemServicoProtocol = Depends(get_metricas),
) -> CriarOrdemServicoUseCase:
    return CriarOrdemServicoUseCase(
        ordem_servico_repository=ordem_servico_repository,
        cliente_repository=cliente_repository,
        veiculo_repository=veiculo_repository,
        servico_repository=servico_repository,
        peca_repository=peca_repository,
        metricas=metricas,
    )


def get_notificador_orcamento() -> NotificadorOrcamentoProtocol:
    if settings.notificacao_backend == "smtp":
        return SmtpNotificadorOrcamento(
            host=settings.smtp_host,
            port=settings.smtp_port,
            usuario=settings.smtp_usuario,
            senha=settings.smtp_senha,
            remetente=settings.smtp_remetente,
        )
    if settings.notificacao_backend == "sns":
        return SnsNotificadorOrcamento(topic_arn=settings.sns_topic_arn)
    return LogNotificadorOrcamento()


def get_mudar_status_ordem_servico_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
    peca_repository: SQLAlchemyPecaRepository = Depends(get_peca_repository),
    cliente_repository: SQLAlchemyClienteRepository = Depends(get_cliente_repository),
    notificador: NotificadorOrcamentoProtocol = Depends(get_notificador_orcamento),
    metricas: MetricasOrdemServicoProtocol = Depends(get_metricas),
) -> MudarStatusOrdemServicoUseCase:
    return MudarStatusOrdemServicoUseCase(
        ordem_servico_repository=ordem_servico_repository,
        peca_repository=peca_repository,
        cliente_repository=cliente_repository,
        notificador=notificador,
        metricas=metricas,
    )


def get_decidir_orcamento_externo_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
    mudar_status_use_case: MudarStatusOrdemServicoUseCase = Depends(
        get_mudar_status_ordem_servico_use_case
    ),
) -> DecidirOrcamentoExternoUseCase:
    return DecidirOrcamentoExternoUseCase(
        ordem_servico_repository=ordem_servico_repository,
        mudar_status_use_case=mudar_status_use_case,
    )


def get_gerar_orcamento_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
    cliente_repository: SQLAlchemyClienteRepository = Depends(get_cliente_repository),
    notificador: NotificadorOrcamentoProtocol = Depends(get_notificador_orcamento),
    metricas: MetricasOrdemServicoProtocol = Depends(get_metricas),
) -> GerarOrcamentoUseCase:
    return GerarOrcamentoUseCase(
        ordem_servico_repository=ordem_servico_repository,
        cliente_repository=cliente_repository,
        notificador=notificador,
        metricas=metricas,
    )


def get_listar_ordens_servico_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
) -> ListarOrdensServicoUseCase:
    return ListarOrdensServicoUseCase(ordem_servico_repository=ordem_servico_repository)


def get_listar_ordens_servico_do_cliente_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
) -> ListarOrdensServicoDoClienteUseCase:
    return ListarOrdensServicoDoClienteUseCase(ordem_servico_repository=ordem_servico_repository)


def get_buscar_ordem_servico_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
) -> BuscarOrdemServicoUseCase:
    return BuscarOrdemServicoUseCase(ordem_servico_repository=ordem_servico_repository)


def get_consultar_status_ordem_servico_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
) -> ConsultarStatusOrdemServicoUseCase:
    return ConsultarStatusOrdemServicoUseCase(ordem_servico_repository=ordem_servico_repository)


def get_calcular_tempo_medio_execucao_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
) -> CalcularTempoMedioExecucaoUseCase:
    return CalcularTempoMedioExecucaoUseCase(ordem_servico_repository=ordem_servico_repository)


def get_calcular_tempo_medio_por_status_use_case(
    ordem_servico_repository: SQLAlchemyOrdemServicoRepository = Depends(
        get_ordem_servico_repository
    ),
) -> CalcularTempoMedioPorStatusUseCase:
    return CalcularTempoMedioPorStatusUseCase(ordem_servico_repository=ordem_servico_repository)


def get_ordem_servico_controller(
    criar_use_case: CriarOrdemServicoUseCase = Depends(get_criar_ordem_servico_use_case),
    mudar_status_use_case: MudarStatusOrdemServicoUseCase = Depends(
        get_mudar_status_ordem_servico_use_case
    ),
    gerar_orcamento_use_case: GerarOrcamentoUseCase = Depends(get_gerar_orcamento_use_case),
    listar_use_case: ListarOrdensServicoUseCase = Depends(get_listar_ordens_servico_use_case),
    listar_do_cliente_use_case: ListarOrdensServicoDoClienteUseCase = Depends(
        get_listar_ordens_servico_do_cliente_use_case
    ),
    buscar_use_case: BuscarOrdemServicoUseCase = Depends(get_buscar_ordem_servico_use_case),
    consultar_status_use_case: ConsultarStatusOrdemServicoUseCase = Depends(
        get_consultar_status_ordem_servico_use_case
    ),
    calcular_tempo_medio_execucao_use_case: CalcularTempoMedioExecucaoUseCase = Depends(
        get_calcular_tempo_medio_execucao_use_case
    ),
    calcular_tempo_medio_por_status_use_case: CalcularTempoMedioPorStatusUseCase = Depends(
        get_calcular_tempo_medio_por_status_use_case
    ),
    decidir_orcamento_externo_use_case: DecidirOrcamentoExternoUseCase = Depends(
        get_decidir_orcamento_externo_use_case
    ),
) -> OrdemServicoController:
    return OrdemServicoController(
        criar_use_case=criar_use_case,
        mudar_status_use_case=mudar_status_use_case,
        gerar_orcamento_use_case=gerar_orcamento_use_case,
        listar_use_case=listar_use_case,
        listar_do_cliente_use_case=listar_do_cliente_use_case,
        buscar_use_case=buscar_use_case,
        consultar_status_use_case=consultar_status_use_case,
        calcular_tempo_medio_execucao_use_case=calcular_tempo_medio_execucao_use_case,
        calcular_tempo_medio_por_status_use_case=calcular_tempo_medio_por_status_use_case,
        decidir_orcamento_externo_use_case=decidir_orcamento_externo_use_case,
    )
