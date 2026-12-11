from app.domain.usuario.value_objects import Perfil

from ._auth import auth_headers, cliente_headers

_CLIENTE = {
    "nome": "Maria Silva",
    "documento": "11144477735",
    "email": "maria@x.com",
    "telefone": "11999998888",
}


async def _criar_cliente_e_veiculo(client, documento=None, placa="ABC1234") -> tuple[int, int]:
    dados_cliente = dict(_CLIENTE)
    if documento is not None:
        dados_cliente["documento"] = documento
        dados_cliente["email"] = f"{documento}@x.com"

    cliente = (
        await client.post(
            "/api/v1/clientes/", json=dados_cliente, headers=auth_headers(Perfil.ADMIN)
        )
    ).json()
    veiculo = (
        await client.post(
            "/api/v1/veiculos/",
            json={
                "cliente_id": cliente["id"],
                "placa": placa,
                "marca": "Fiat",
                "modelo": "Uno",
                "ano": 2015,
            },
            headers=auth_headers(Perfil.ADMIN),
        )
    ).json()
    return cliente["id"], veiculo["id"]


async def _criar_servico_e_peca(client) -> tuple[int, int]:
    servico = (
        await client.post(
            "/api/v1/servicos/",
            json={"nome": "Troca de óleo", "descricao": "Óleo", "preco": "80.00"},
            headers=auth_headers(Perfil.ADMIN),
        )
    ).json()
    peca = (
        await client.post(
            "/api/v1/pecas/",
            json={
                "nome": "Filtro",
                "descricao": "Filtro",
                "preco": "30.00",
                "quantidade_inicial": 10,
            },
            headers=auth_headers(Perfil.ADMIN),
        )
    ).json()
    return servico["id"], peca["id"]


async def _criar_ordem_com_itens(client, documento=None, placa="ABC1234") -> dict:
    cliente_id, veiculo_id = await _criar_cliente_e_veiculo(
        client, documento=documento, placa=placa
    )
    servico_id, peca_id = await _criar_servico_e_peca(client)

    resposta = await client.post(
        "/api/v1/ordens-servico/",
        json={
            "cliente_id": cliente_id,
            "veiculo_id": veiculo_id,
            "itens_servico": [{"servico_id": servico_id}],
            "itens_peca": [{"peca_id": peca_id, "quantidade": 2}],
        },
        headers=auth_headers(Perfil.ATENDENTE),
    )
    return resposta.json()


async def test_criar_ordem_servico_com_itens(client):
    ordem = await _criar_ordem_com_itens(client)

    assert ordem["status"] == "RECEBIDA"
    assert ordem["orcamento"]["total"] == "140.00"


async def test_criar_ordem_servico_sem_itens_retorna_422(client):
    cliente_id, veiculo_id = await _criar_cliente_e_veiculo(client)

    resposta = await client.post(
        "/api/v1/ordens-servico/",
        json={"cliente_id": cliente_id, "veiculo_id": veiculo_id},
        headers=auth_headers(Perfil.ATENDENTE),
    )

    assert resposta.status_code == 422


async def test_criar_ordem_servico_como_mecanico_retorna_403(client):
    cliente_id, veiculo_id = await _criar_cliente_e_veiculo(client)

    resposta = await client.post(
        "/api/v1/ordens-servico/",
        json={"cliente_id": cliente_id, "veiculo_id": veiculo_id},
        headers=auth_headers(Perfil.MECANICO),
    )

    assert resposta.status_code == 403


async def test_fluxo_completo_de_status(client):
    ordem = await _criar_ordem_com_itens(client)
    ordem_id = ordem["id"]

    diagnostico = await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/diagnostico", headers=auth_headers(Perfil.MECANICO)
    )
    orcamento_gerado = await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/orcamento/gerar", headers=auth_headers(Perfil.MECANICO)
    )
    aprovado = await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/orcamento/aprovar",
        headers=cliente_headers(ordem["cliente_id"]),
    )
    finalizado = await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/execucao/finalizar",
        headers=auth_headers(Perfil.MECANICO),
    )
    entregue = await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/entrega", headers=auth_headers(Perfil.ATENDENTE)
    )

    assert diagnostico.status_code == 200
    assert diagnostico.json()["status"] == "EM_DIAGNOSTICO"
    assert orcamento_gerado.json()["status"] == "AGUARDANDO_APROVACAO"
    assert aprovado.json()["status"] == "EM_EXECUCAO"
    assert finalizado.json()["status"] == "FINALIZADA"
    assert entregue.json()["status"] == "ENTREGUE"


async def test_transicao_com_perfil_errado_retorna_403(client):
    ordem = await _criar_ordem_com_itens(client)

    resposta = await client.post(
        f"/api/v1/ordens-servico/{ordem['id']}/diagnostico", headers=auth_headers(Perfil.ATENDENTE)
    )

    assert resposta.status_code == 403


async def test_transicao_invalida_retorna_409(client):
    ordem = await _criar_ordem_com_itens(client)

    resposta = await client.post(
        f"/api/v1/ordens-servico/{ordem['id']}/entrega", headers=auth_headers(Perfil.ATENDENTE)
    )

    assert resposta.status_code == 409


async def test_cancelamento(client):
    ordem = await _criar_ordem_com_itens(client)

    resposta = await client.post(
        f"/api/v1/ordens-servico/{ordem['id']}/cancelamento", headers=auth_headers(Perfil.ATENDENTE)
    )

    assert resposta.status_code == 200
    assert resposta.json()["status"] == "CANCELADA"


async def test_gerar_orcamento_notifica_cliente_por_log(client, caplog):
    ordem = await _criar_ordem_com_itens(client)
    ordem_id = ordem["id"]
    await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/diagnostico", headers=auth_headers(Perfil.MECANICO)
    )

    with caplog.at_level("INFO"):
        resposta = await client.post(
            f"/api/v1/ordens-servico/{ordem_id}/orcamento/gerar",
            headers=auth_headers(Perfil.MECANICO),
        )

    assert resposta.status_code == 200
    assert resposta.json()["status"] == "AGUARDANDO_APROVACAO"
    # NOTIFICACAO_BACKEND=log (padrão de dev/teste) - a "entrega" do orçamento ao
    # cliente vira uma linha de log em vez de um e-mail real (sem depender de rede).
    mensagens = [registro.getMessage() for registro in caplog.records]
    assert any(
        str(ordem_id) in mensagem and _CLIENTE["email"] in mensagem for mensagem in mensagens
    )


async def test_reprovacao(client):
    ordem = await _criar_ordem_com_itens(client)
    ordem_id = ordem["id"]
    await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/diagnostico", headers=auth_headers(Perfil.MECANICO)
    )
    await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/orcamento/gerar", headers=auth_headers(Perfil.MECANICO)
    )

    resposta = await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/orcamento/reprovar",
        headers=cliente_headers(ordem["cliente_id"]),
    )

    assert resposta.status_code == 200
    assert resposta.json()["status"] == "REPROVADA"


async def test_aprovacao_de_orcamento_de_outro_cliente_retorna_404(client):
    ordem = await _criar_ordem_com_itens(client)
    ordem_id = ordem["id"]
    await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/diagnostico", headers=auth_headers(Perfil.MECANICO)
    )
    await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/orcamento/gerar", headers=auth_headers(Perfil.MECANICO)
    )

    resposta = await client.post(
        f"/api/v1/ordens-servico/{ordem_id}/orcamento/aprovar",
        headers=cliente_headers(ordem["cliente_id"] + 1),
    )

    assert resposta.status_code == 404


async def test_aprovacao_de_orcamento_sem_token_de_cliente_retorna_401(client):
    ordem = await _criar_ordem_com_itens(client)

    sem_token = await client.post(f"/api/v1/ordens-servico/{ordem['id']}/orcamento/aprovar")
    # token de funcionário não vale nas rotas do cliente final
    token_funcionario = await client.post(
        f"/api/v1/ordens-servico/{ordem['id']}/orcamento/aprovar",
        headers=auth_headers(Perfil.ADMIN),
    )

    assert sem_token.status_code == 401
    assert token_funcionario.status_code == 401


async def test_listar_e_buscar_administrativo(client):
    ordem = await _criar_ordem_com_itens(client)

    listagem = await client.get("/api/v1/ordens-servico/", headers=auth_headers(Perfil.MECANICO))
    busca = await client.get(
        f"/api/v1/ordens-servico/{ordem['id']}", headers=auth_headers(Perfil.ATENDENTE)
    )
    inexistente = await client.get("/api/v1/ordens-servico/999", headers=auth_headers(Perfil.ADMIN))

    assert listagem.status_code == 200
    assert len(listagem.json()) == 1
    assert busca.status_code == 200
    assert inexistente.status_code == 404


async def test_listar_ordens_servico_respeita_limit(client):
    await _criar_ordem_com_itens(client)
    await _criar_ordem_com_itens(client, documento="52998224725", placa="DEF5678")

    resposta = await client.get(
        "/api/v1/ordens-servico/", params={"limit": 1}, headers=auth_headers(Perfil.MECANICO)
    )

    assert resposta.status_code == 200
    assert len(resposta.json()) == 1


async def test_listagem_ordena_por_prioridade_de_status_e_exclui_finalizadas_e_entregues(client):
    cliente_id, veiculo_id = await _criar_cliente_e_veiculo(client)
    servico_id, peca_id = await _criar_servico_e_peca(client)

    async def _nova_ordem() -> dict:
        resposta = await client.post(
            "/api/v1/ordens-servico/",
            json={
                "cliente_id": cliente_id,
                "veiculo_id": veiculo_id,
                "itens_servico": [{"servico_id": servico_id}],
                "itens_peca": [{"peca_id": peca_id, "quantidade": 1}],
            },
            headers=auth_headers(Perfil.ATENDENTE),
        )
        return resposta.json()

    recebida = await _nova_ordem()
    diagnostico = await _nova_ordem()
    aguardando = await _nova_ordem()
    execucao = await _nova_ordem()
    entregue = await _nova_ordem()

    await client.post(
        f"/api/v1/ordens-servico/{diagnostico['id']}/diagnostico",
        headers=auth_headers(Perfil.MECANICO),
    )

    await client.post(
        f"/api/v1/ordens-servico/{aguardando['id']}/diagnostico",
        headers=auth_headers(Perfil.MECANICO),
    )
    await client.post(
        f"/api/v1/ordens-servico/{aguardando['id']}/orcamento/gerar",
        headers=auth_headers(Perfil.MECANICO),
    )

    await client.post(
        f"/api/v1/ordens-servico/{execucao['id']}/diagnostico",
        headers=auth_headers(Perfil.MECANICO),
    )
    await client.post(
        f"/api/v1/ordens-servico/{execucao['id']}/orcamento/gerar",
        headers=auth_headers(Perfil.MECANICO),
    )
    await client.post(
        f"/api/v1/ordens-servico/{execucao['id']}/orcamento/aprovar",
        headers=cliente_headers(cliente_id),
    )

    await client.post(
        f"/api/v1/ordens-servico/{entregue['id']}/diagnostico",
        headers=auth_headers(Perfil.MECANICO),
    )
    await client.post(
        f"/api/v1/ordens-servico/{entregue['id']}/orcamento/gerar",
        headers=auth_headers(Perfil.MECANICO),
    )
    await client.post(
        f"/api/v1/ordens-servico/{entregue['id']}/orcamento/aprovar",
        headers=cliente_headers(cliente_id),
    )
    await client.post(
        f"/api/v1/ordens-servico/{entregue['id']}/execucao/finalizar",
        headers=auth_headers(Perfil.MECANICO),
    )
    await client.post(
        f"/api/v1/ordens-servico/{entregue['id']}/entrega", headers=auth_headers(Perfil.ATENDENTE)
    )

    resposta = await client.get("/api/v1/ordens-servico/", headers=auth_headers(Perfil.ADMIN))
    ids_em_ordem = [item["id"] for item in resposta.json()]

    # prioridade: Em Execução > Aguardando Aprovação > Diagnóstico > Recebida, mais
    # antigas primeiro em caso de empate; Finalizada/Entregue não aparecem na listagem.
    assert ids_em_ordem == [execucao["id"], aguardando["id"], diagnostico["id"], recebida["id"]]
    assert entregue["id"] not in ids_em_ordem


async def test_cliente_consulta_status_e_historico_da_propria_os(client):
    ordem = await _criar_ordem_com_itens(client)
    await client.post(
        f"/api/v1/ordens-servico/{ordem['id']}/diagnostico", headers=auth_headers(Perfil.MECANICO)
    )

    propria = await client.get(
        f"/api/v1/ordens-servico/{ordem['id']}/status",
        headers=cliente_headers(ordem["cliente_id"]),
    )
    de_outro = await client.get(
        f"/api/v1/ordens-servico/{ordem['id']}/status",
        headers=cliente_headers(ordem["cliente_id"] + 1),
    )
    inexistente = await client.get(
        "/api/v1/ordens-servico/999/status", headers=cliente_headers(ordem["cliente_id"])
    )
    sem_token = await client.get(f"/api/v1/ordens-servico/{ordem['id']}/status")

    assert propria.status_code == 200
    assert propria.json()["status"] == "EM_DIAGNOSTICO"
    assert [item["status_novo"] for item in propria.json()["historico"]] == [
        "RECEBIDA",
        "EM_DIAGNOSTICO",
    ]
    # OS de outro cliente = 404 (igual a inexistente), nunca 403
    assert de_outro.status_code == 404
    assert inexistente.status_code == 404
    assert sem_token.status_code == 401


async def test_cliente_lista_somente_as_proprias_os(client):
    ordem = await _criar_ordem_com_itens(client)
    await _criar_ordem_com_itens(client, documento="52998224725", placa="DEF5678")

    resposta = await client.get(
        "/api/v1/ordens-servico/minhas", headers=cliente_headers(ordem["cliente_id"])
    )

    assert resposta.status_code == 200
    assert [item["id"] for item in resposta.json()] == [ordem["id"]]


async def test_relatorio_tempo_medio_por_status(client):
    ordem = await _criar_ordem_com_itens(client)
    await client.post(
        f"/api/v1/ordens-servico/{ordem['id']}/diagnostico", headers=auth_headers(Perfil.MECANICO)
    )
    await client.post(
        f"/api/v1/ordens-servico/{ordem['id']}/orcamento/gerar",
        headers=auth_headers(Perfil.MECANICO),
    )

    resposta_admin = await client.get(
        "/api/v1/ordens-servico/relatorios/tempo-medio-por-status",
        headers=auth_headers(Perfil.ADMIN),
    )
    resposta_mecanico = await client.get(
        "/api/v1/ordens-servico/relatorios/tempo-medio-por-status",
        headers=auth_headers(Perfil.MECANICO),
    )

    assert resposta_admin.status_code == 200
    por_status = {item["status"]: item for item in resposta_admin.json()}
    # RECEBIDA e EM_DIAGNOSTICO já foram concluídos; AGUARDANDO_APROVACAO segue em aberto
    assert set(por_status) == {"RECEBIDA", "EM_DIAGNOSTICO"}
    assert por_status["EM_DIAGNOSTICO"]["quantidade_passagens"] == 1
    assert resposta_mecanico.status_code == 403


async def test_relatorio_tempo_medio_execucao_apenas_admin(client):
    resposta_admin = await client.get(
        "/api/v1/ordens-servico/relatorios/tempo-medio-execucao", headers=auth_headers(Perfil.ADMIN)
    )
    resposta_atendente = await client.get(
        "/api/v1/ordens-servico/relatorios/tempo-medio-execucao",
        headers=auth_headers(Perfil.ATENDENTE),
    )

    assert resposta_admin.status_code == 200
    assert resposta_admin.json()["quantidade_ordens_finalizadas"] == 0
    assert resposta_atendente.status_code == 403
