import logging

from app.domain.usuario.value_objects import Perfil

from ._auth import auth_headers


async def test_gera_request_id_quando_nao_recebido(client):
    resposta = await client.get("/health")

    assert len(resposta.headers["X-Request-ID"]) == 32


async def test_reaproveita_request_id_recebido_do_api_gateway(client, caplog):
    with caplog.at_level(logging.INFO, logger="oficina.requisicao"):
        resposta = await client.get(
            "/api/v1/clientes/",
            headers={**auth_headers(Perfil.ADMIN), "X-Request-ID": "apigw-abc123"},
        )

    assert resposta.headers["X-Request-ID"] == "apigw-abc123"
    [registro] = [r for r in caplog.records if r.name == "oficina.requisicao"]
    assert registro.__dict__["http.route"] == "/api/v1/clientes/"
    assert registro.__dict__["http.status_code"] == 200
    assert registro.__dict__["duration_ms"] >= 0


async def test_descarta_request_id_malicioso(client):
    # quebra de linha/aspas no id seriam log injection - um id novo é gerado no lugar
    resposta = await client.get("/health", headers={"X-Request-ID": 'x"\\n{"admin":true}'})

    assert resposta.headers["X-Request-ID"] != 'x"\\n{"admin":true}'
    assert len(resposta.headers["X-Request-ID"]) == 32


async def test_falha_de_regra_de_negocio_em_rota_de_os_e_logada_com_status(client, caplog):
    with caplog.at_level(logging.INFO, logger="oficina.requisicao"):
        resposta = await client.post(
            "/api/v1/ordens-servico/",
            json={"cliente_id": 1, "veiculo_id": 1},
            headers=auth_headers(Perfil.ATENDENTE),
        )

    [registro] = [r for r in caplog.records if r.name == "oficina.requisicao"]
    assert registro.__dict__["http.status_code"] == resposta.status_code
