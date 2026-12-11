from decimal import Decimal

import pytest

from app.application.ordem_servico.use_cases import MudarStatusOrdemServicoUseCase
from app.domain.cliente.entities import Cliente
from app.domain.cliente.value_objects import Documento
from app.domain.ordem_servico.entities import ItemPeca, OrdemServico
from app.domain.ordem_servico.exceptions import (
    OrdemServicoNaoEncontradaError,
    TransicaoStatusInvalidaError,
)
from app.domain.ordem_servico.value_objects import StatusOS
from app.domain.peca.entities import Peca
from app.domain.shared.value_objects import Money
from tests.unit.application.fakes import (
    FakeClienteRepository,
    FakeMetricasOrdemServico,
    FakeNotificadorOrcamento,
    FakeNotificadorQueFalha,
    FakeOrdemServicoRepository,
    FakePecaRepository,
)

from ._fixtures import criar_cliente_padrao


def _use_case(
    ordem_repositorio=None,
    peca_repositorio=None,
    cliente_repositorio=None,
    notificador=None,
    metricas=None,
) -> tuple[MudarStatusOrdemServicoUseCase, FakeNotificadorOrcamento]:
    notificador = notificador or FakeNotificadorOrcamento()
    use_case = MudarStatusOrdemServicoUseCase(
        ordem_repositorio or FakeOrdemServicoRepository(),
        peca_repositorio or FakePecaRepository(),
        cliente_repositorio or FakeClienteRepository(),
        notificador,
        metricas or FakeMetricasOrdemServico(),
    )
    return use_case, notificador


async def test_mudar_status_registra_historico_e_metrica_de_tempo_no_status():
    repositorio = FakeOrdemServicoRepository()
    ordem = await repositorio.criar(OrdemServico(cliente_id=1, veiculo_id=1))
    metricas = FakeMetricasOrdemServico()
    use_case, _ = _use_case(ordem_repositorio=repositorio, metricas=metricas)

    await use_case.executar(ordem.id, StatusOS.EM_DIAGNOSTICO)

    atualizada = await repositorio.buscar_por_id(ordem.id)
    assert [t.status_novo for t in atualizada.historico_status] == [
        StatusOS.RECEBIDA,
        StatusOS.EM_DIAGNOSTICO,
    ]
    [(anterior, novo, segundos)] = metricas.transicoes
    assert (anterior, novo) == (StatusOS.RECEBIDA.value, StatusOS.EM_DIAGNOSTICO.value)
    assert segundos >= 0


async def test_mudar_status_com_falha_na_notificacao_mantem_transicao_e_registra_falha():
    cliente_repositorio = FakeClienteRepository()
    cliente = await criar_cliente_padrao(cliente_repositorio)
    ordem_repositorio = FakeOrdemServicoRepository()
    ordem = await ordem_repositorio.criar(OrdemServico(cliente_id=cliente.id, veiculo_id=1))
    metricas = FakeMetricasOrdemServico()
    use_case, _ = _use_case(
        ordem_repositorio=ordem_repositorio,
        cliente_repositorio=cliente_repositorio,
        notificador=FakeNotificadorQueFalha(),
        metricas=metricas,
    )

    resultado = await use_case.executar(ordem.id, StatusOS.EM_DIAGNOSTICO)

    assert resultado.status == StatusOS.EM_DIAGNOSTICO.value
    assert metricas.falhas_integracao == [("notificacao", "mudanca_status")]


async def test_mudar_status_sucesso():
    repositorio = FakeOrdemServicoRepository()
    ordem = await repositorio.criar(OrdemServico(cliente_id=1, veiculo_id=1))
    use_case, _ = _use_case(ordem_repositorio=repositorio)

    resultado = await use_case.executar(ordem.id, StatusOS.EM_DIAGNOSTICO)

    assert resultado.status == StatusOS.EM_DIAGNOSTICO.value


async def test_mudar_status_ordem_inexistente_levanta_erro():
    use_case, _ = _use_case()

    with pytest.raises(OrdemServicoNaoEncontradaError):
        await use_case.executar(999, StatusOS.EM_DIAGNOSTICO)


async def test_mudar_status_transicao_invalida_levanta_erro():
    repositorio = FakeOrdemServicoRepository()
    ordem = await repositorio.criar(OrdemServico(cliente_id=1, veiculo_id=1))
    use_case, _ = _use_case(ordem_repositorio=repositorio)

    with pytest.raises(TransicaoStatusInvalidaError):
        await use_case.executar(ordem.id, StatusOS.FINALIZADA)


async def test_mudar_status_notifica_cliente_da_mudanca():
    cliente_repositorio = FakeClienteRepository()
    cliente = await cliente_repositorio.criar(
        Cliente(
            nome="Maria",
            documento=Documento(valor="11144477735"),
            email="maria@x.com",
            telefone="11999998888",
        )
    )
    ordem_repositorio = FakeOrdemServicoRepository()
    ordem = await ordem_repositorio.criar(OrdemServico(cliente_id=cliente.id, veiculo_id=1))
    use_case, notificador = _use_case(
        ordem_repositorio=ordem_repositorio, cliente_repositorio=cliente_repositorio
    )

    await use_case.executar(ordem.id, StatusOS.EM_DIAGNOSTICO)

    assert notificador.notificacoes_de_status == [
        ("Maria", "maria@x.com", ordem.id, StatusOS.EM_DIAGNOSTICO.value)
    ]


async def _criar_ordem_com_peca_reservada(peca_repositorio, ordem_repositorio, status: StatusOS):
    peca = await peca_repositorio.criar(
        Peca(
            nome="Filtro de óleo",
            descricao="",
            preco=Money(valor=Decimal("30.00")),
            quantidade_disponivel=2,
        )
    )
    ordem = OrdemServico(cliente_id=1, veiculo_id=1, status=status)
    ordem.adicionar_item_peca(
        ItemPeca(peca_id=peca.id, nome=peca.nome, quantidade=3, valor_unitario=peca.preco)
    )
    ordem = await ordem_repositorio.criar(ordem)
    return ordem, peca


async def test_mudar_status_para_reprovada_estorna_estoque_das_pecas():
    ordem_repositorio = FakeOrdemServicoRepository()
    peca_repositorio = FakePecaRepository()
    ordem, peca = await _criar_ordem_com_peca_reservada(
        peca_repositorio, ordem_repositorio, StatusOS.AGUARDANDO_APROVACAO
    )
    use_case, _ = _use_case(ordem_repositorio=ordem_repositorio, peca_repositorio=peca_repositorio)

    resultado = await use_case.executar(ordem.id, StatusOS.REPROVADA)

    assert resultado.status == StatusOS.REPROVADA.value
    peca_atualizada = await peca_repositorio.buscar_por_id(peca.id)
    assert peca_atualizada.quantidade_disponivel == 5


async def test_mudar_status_para_cancelada_estorna_estoque_das_pecas():
    ordem_repositorio = FakeOrdemServicoRepository()
    peca_repositorio = FakePecaRepository()
    ordem, peca = await _criar_ordem_com_peca_reservada(
        peca_repositorio, ordem_repositorio, StatusOS.EM_DIAGNOSTICO
    )
    use_case, _ = _use_case(ordem_repositorio=ordem_repositorio, peca_repositorio=peca_repositorio)

    resultado = await use_case.executar(ordem.id, StatusOS.CANCELADA)

    assert resultado.status == StatusOS.CANCELADA.value
    peca_atualizada = await peca_repositorio.buscar_por_id(peca.id)
    assert peca_atualizada.quantidade_disponivel == 5


async def test_mudar_status_para_em_execucao_nao_mexe_no_estoque():
    ordem_repositorio = FakeOrdemServicoRepository()
    peca_repositorio = FakePecaRepository()
    ordem, peca = await _criar_ordem_com_peca_reservada(
        peca_repositorio, ordem_repositorio, StatusOS.AGUARDANDO_APROVACAO
    )
    use_case, _ = _use_case(ordem_repositorio=ordem_repositorio, peca_repositorio=peca_repositorio)

    resultado = await use_case.executar(ordem.id, StatusOS.EM_EXECUCAO)

    assert resultado.status == StatusOS.EM_EXECUCAO.value
    peca_atualizada = await peca_repositorio.buscar_por_id(peca.id)
    assert peca_atualizada.quantidade_disponivel == 2
