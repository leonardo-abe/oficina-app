import pytest

from app.application.ordem_servico.use_cases import (
    DecidirOrcamentoExternoUseCase,
    MudarStatusOrdemServicoUseCase,
)
from app.domain.ordem_servico.entities import OrdemServico
from app.domain.ordem_servico.exceptions import (
    OrdemServicoNaoEncontradaError,
    TransicaoStatusInvalidaError,
)
from app.domain.ordem_servico.value_objects import StatusOS
from tests.unit.application.fakes import (
    FakeClienteRepository,
    FakeMetricasOrdemServico,
    FakeNotificadorOrcamento,
    FakeOrdemServicoRepository,
    FakePecaRepository,
)

from ._fixtures import criar_cliente_padrao


async def _preparar(status: StatusOS = StatusOS.AGUARDANDO_APROVACAO):
    cliente_repositorio = FakeClienteRepository()
    cliente = await criar_cliente_padrao(cliente_repositorio)
    ordem_repositorio = FakeOrdemServicoRepository()
    ordem = await ordem_repositorio.criar(
        OrdemServico(cliente_id=cliente.id, veiculo_id=1, status=status)
    )
    mudar_status_use_case = MudarStatusOrdemServicoUseCase(
        ordem_repositorio,
        FakePecaRepository(),
        cliente_repositorio,
        FakeNotificadorOrcamento(),
        FakeMetricasOrdemServico(),
    )
    use_case = DecidirOrcamentoExternoUseCase(ordem_repositorio, mudar_status_use_case)
    return use_case, ordem


async def test_aprovar_orcamento_da_propria_os_transiciona_para_em_execucao():
    use_case, ordem = await _preparar()

    resultado = await use_case.executar(ordem.id, ordem.cliente_id, aprovar=True)

    assert resultado.status == StatusOS.EM_EXECUCAO.value


async def test_reprovar_orcamento_da_propria_os_transiciona_para_reprovada():
    use_case, ordem = await _preparar()

    resultado = await use_case.executar(ordem.id, ordem.cliente_id, aprovar=False)

    assert resultado.status == StatusOS.REPROVADA.value


async def test_decidir_orcamento_de_os_de_outro_cliente_levanta_nao_encontrada():
    use_case, ordem = await _preparar()

    with pytest.raises(OrdemServicoNaoEncontradaError):
        await use_case.executar(ordem.id, ordem.cliente_id + 1, aprovar=True)


async def test_decidir_orcamento_ordem_inexistente_levanta_nao_encontrada():
    use_case, ordem = await _preparar()

    with pytest.raises(OrdemServicoNaoEncontradaError):
        await use_case.executar(999, ordem.cliente_id, aprovar=True)


async def test_decidir_orcamento_fora_de_aguardando_aprovacao_levanta_erro():
    use_case, ordem = await _preparar(status=StatusOS.RECEBIDA)

    with pytest.raises(TransicaoStatusInvalidaError):
        await use_case.executar(ordem.id, ordem.cliente_id, aprovar=True)
