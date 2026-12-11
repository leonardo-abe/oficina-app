import pytest

from app.application.ordem_servico.use_cases import ConsultarStatusOrdemServicoUseCase
from app.domain.ordem_servico.entities import OrdemServico
from app.domain.ordem_servico.exceptions import OrdemServicoNaoEncontradaError
from app.domain.ordem_servico.value_objects import StatusOS
from tests.unit.application.fakes import FakeOrdemServicoRepository


async def _preparar():
    repositorio = FakeOrdemServicoRepository()
    ordem = await repositorio.criar(OrdemServico(cliente_id=1, veiculo_id=1))
    return ConsultarStatusOrdemServicoUseCase(repositorio), ordem


async def test_consultar_status_da_propria_os_devolve_status_e_historico():
    use_case, ordem = await _preparar()
    ordem.mudar_status(StatusOS.EM_DIAGNOSTICO)

    resultado = await use_case.executar(ordem.id, cliente_id=1)

    assert resultado.id == ordem.id
    assert resultado.status == StatusOS.EM_DIAGNOSTICO.value
    assert [(t.status_anterior, t.status_novo) for t in resultado.historico] == [
        (None, StatusOS.RECEBIDA.value),
        (StatusOS.RECEBIDA.value, StatusOS.EM_DIAGNOSTICO.value),
    ]


async def test_consultar_status_ordem_inexistente_levanta_erro():
    use_case, _ = await _preparar()

    with pytest.raises(OrdemServicoNaoEncontradaError):
        await use_case.executar(999, cliente_id=1)


async def test_consultar_status_de_os_de_outro_cliente_levanta_nao_encontrada():
    # 404 e não 403: um cliente autenticado não pode descobrir que a OS de outro existe.
    use_case, ordem = await _preparar()

    with pytest.raises(OrdemServicoNaoEncontradaError):
        await use_case.executar(ordem.id, cliente_id=2)
