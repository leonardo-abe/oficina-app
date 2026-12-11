import json
import logging

from app.infrastructure.observabilidade.contexto_requisicao import request_id_atual
from app.infrastructure.observabilidade.logging_config import JsonFormatter


def _registro(mensagem: str = "ola", **extra) -> logging.LogRecord:
    registro = logging.LogRecord("oficina.teste", logging.INFO, __file__, 1, mensagem, None, None)
    for chave, valor in extra.items():
        setattr(registro, chave, valor)
    return registro


def test_formata_uma_linha_json_com_campos_basicos_e_extras():
    linha = JsonFormatter().format(_registro(ordem_id=7, **{"http.status_code": 200}))

    evento = json.loads(linha)
    assert evento["message"] == "ola"
    assert evento["level"] == "INFO"
    assert evento["logger"] == "oficina.teste"
    assert evento["ordem_id"] == 7
    assert evento["http.status_code"] == 200
    assert "request_id" not in evento


def test_inclui_request_id_da_requisicao_em_andamento():
    token = request_id_atual.set("abc-123")
    try:
        evento = json.loads(JsonFormatter().format(_registro()))
    finally:
        request_id_atual.reset(token)

    assert evento["request_id"] == "abc-123"


def test_inclui_detalhes_da_excecao():
    try:
        raise ValueError("deu ruim")
    except ValueError:
        import sys

        registro = logging.LogRecord(
            "oficina.teste", logging.ERROR, __file__, 1, "falhou", None, sys.exc_info()
        )

    evento = json.loads(JsonFormatter().format(registro))
    assert evento["error.kind"] == "ValueError"
    assert evento["error.message"] == "deu ruim"
    assert "Traceback" in evento["error.stack"]
