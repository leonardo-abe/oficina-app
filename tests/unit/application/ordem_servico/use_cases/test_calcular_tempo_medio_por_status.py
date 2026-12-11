from datetime import UTC, datetime, timedelta

import pytest

from app.application.ordem_servico.use_cases import CalcularTempoMedioPorStatusUseCase
from app.domain.ordem_servico.entities import OrdemServico, TransicaoStatus
from app.domain.ordem_servico.value_objects import StatusOS
from tests.unit.application.fakes import FakeOrdemServicoRepository

_INICIO = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def _ordem_com_historico(*etapas: tuple[StatusOS, float]) -> OrdemServico:
    """etapas: (status, horas desde o início) em ordem cronológica."""
    historico = []
    anterior = None
    for status, horas in etapas:
        historico.append(
            TransicaoStatus(
                status_anterior=anterior,
                status_novo=status,
                ocorrida_em=_INICIO + timedelta(hours=horas),
            )
        )
        anterior = status
    return OrdemServico(
        cliente_id=1, veiculo_id=1, status=anterior, historico_status=historico
    )


async def test_sem_ordens_devolve_lista_vazia():
    use_case = CalcularTempoMedioPorStatusUseCase(FakeOrdemServicoRepository())

    assert await use_case.executar() == []


async def test_calcula_media_por_status_ignorando_status_ainda_em_aberto():
    repositorio = FakeOrdemServicoRepository()
    await repositorio.criar(
        _ordem_com_historico(
            (StatusOS.RECEBIDA, 0),
            (StatusOS.EM_DIAGNOSTICO, 1),
            (StatusOS.AGUARDANDO_APROVACAO, 3),  # 2h em diagnóstico
            (StatusOS.EM_EXECUCAO, 4),
            (StatusOS.FINALIZADA, 8),  # 4h em execução; FINALIZADA ainda em aberto
        )
    )
    await repositorio.criar(
        _ordem_com_historico(
            (StatusOS.RECEBIDA, 0),
            (StatusOS.EM_DIAGNOSTICO, 2),
            (StatusOS.AGUARDANDO_APROVACAO, 6),  # 4h em diagnóstico
        )
    )

    resultado = {
        item.status: item
        for item in await CalcularTempoMedioPorStatusUseCase(repositorio).executar()
    }

    assert resultado[StatusOS.EM_DIAGNOSTICO.value].quantidade_passagens == 2
    assert resultado[StatusOS.EM_DIAGNOSTICO.value].tempo_medio_horas == pytest.approx(3.0)
    assert resultado[StatusOS.EM_EXECUCAO.value].tempo_medio_horas == pytest.approx(4.0)
    assert StatusOS.FINALIZADA.value not in resultado
