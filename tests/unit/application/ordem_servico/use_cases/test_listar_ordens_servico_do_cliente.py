from app.application.ordem_servico.use_cases import ListarOrdensServicoDoClienteUseCase
from app.domain.ordem_servico.entities import OrdemServico
from app.domain.ordem_servico.value_objects import StatusOS
from tests.unit.application.fakes import FakeOrdemServicoRepository


async def test_lista_so_as_ordens_do_cliente_inclusive_finalizadas():
    repositorio = FakeOrdemServicoRepository()
    propria = await repositorio.criar(OrdemServico(cliente_id=1, veiculo_id=1))
    entregue = await repositorio.criar(
        OrdemServico(cliente_id=1, veiculo_id=1, status=StatusOS.ENTREGUE)
    )
    await repositorio.criar(OrdemServico(cliente_id=2, veiculo_id=2))

    resultado = await ListarOrdensServicoDoClienteUseCase(repositorio).executar(cliente_id=1)

    assert {item.id for item in resultado} == {propria.id, entregue.id}


async def test_cliente_sem_ordens_recebe_lista_vazia():
    resultado = await ListarOrdensServicoDoClienteUseCase(
        FakeOrdemServicoRepository()
    ).executar(cliente_id=42)

    assert resultado == []
