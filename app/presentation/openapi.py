"""Documentação, no Swagger da API, das rotas de login atendidas pelas Functions.

Os tokens são emitidos pelas Functions serverless (repositório oficina-lambda-auth),
atrás do mesmo API Gateway que expõe esta API. As rotas não existem aqui, mas ficam
documentadas no Swagger para que quem o abre pelo endereço do gateway veja o fluxo
completo e consiga usar o "Try it out": a chamada vai para o gateway, que a entrega à
Function. Rodando a API localmente, sem o gateway, essas rotas respondem 404 (para um
token local, veja scripts/gerar_token.py).
"""

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

TAG_AUTENTICACAO = "autenticação (serverless)"

_TOKEN = {
    "type": "object",
    "required": ["access_token", "token_type", "expires_in"],
    "properties": {
        "access_token": {"type": "string", "description": "JWT para o cabeçalho Authorization"},
        "token_type": {"type": "string", "example": "bearer"},
        "expires_in": {"type": "integer", "description": "Validade em segundos", "example": 3600},
    },
}

_ERRO = {"type": "object", "properties": {"detail": {"type": "string"}}}


def _rota_login(
    resumo: str, descricao: str, corpo: dict[str, Any], exemplo: dict[str, Any], erro_400: str
) -> dict[str, Any]:
    def resposta(descricao_resposta: str, schema: str) -> dict[str, Any]:
        return {
            "description": descricao_resposta,
            "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{schema}"}}},
        }

    return {
        "post": {
            "tags": [TAG_AUTENTICACAO],
            "summary": resumo,
            "description": descricao,
            "security": [],
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": corpo, "example": exemplo}},
            },
            "responses": {
                "200": resposta("Token emitido", "TokenServerless"),
                "400": resposta(erro_400, "ErroServerless"),
                "401": resposta("Credenciais não autorizadas", "ErroServerless"),
                "503": resposta("Banco de dados indisponível", "ErroServerless"),
            },
        }
    }


ROTAS_SERVERLESS: dict[str, dict[str, Any]] = {
    "/auth/cliente": _rota_login(
        resumo="Login do cliente por CPF",
        descricao=(
            "Atendida pela Function **auth-cpf** (AWS Lambda), não por esta API. Valida o "
            "CPF, confere se o cliente existe e está ativo e devolve um JWT com "
            "`perfil=CLIENTE`, aceito nas rotas da área do cliente (`/minhas`, status e "
            "decisão do orçamento). CPF inexistente e cliente inativo recebem o mesmo 401."
        ),
        corpo={
            "type": "object",
            "required": ["cpf"],
            "properties": {"cpf": {"type": "string", "description": "Com ou sem pontuação"}},
        },
        exemplo={"cpf": "529.982.247-25"},
        erro_400="CPF inválido ou corpo malformado",
    ),
    "/auth/funcionario": _rota_login(
        resumo="Login do funcionário por e-mail e senha",
        descricao=(
            "Atendida pela Function **auth-funcionario** (AWS Lambda), não por esta API. "
            "Confere e-mail e senha do funcionário cadastrado em `POST /api/v1/usuarios` "
            "e devolve um JWT com o perfil dele (ADMIN, ATENDENTE ou MECANICO). E-mail "
            "inexistente, funcionário inativo e senha errada recebem o mesmo 401."
        ),
        corpo={
            "type": "object",
            "required": ["email", "senha"],
            "properties": {
                "email": {"type": "string", "format": "email"},
                "senha": {"type": "string", "format": "password"},
            },
        },
        exemplo={"email": "admin@oficina.com.br", "senha": "<senha>"},
        erro_400="Corpo malformado",
    ),
}


def configurar_openapi(app: FastAPI) -> None:
    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            description=(
                "Todos os tokens são emitidos pelas Functions serverless de autenticação "
                f"(tag **{TAG_AUTENTICACAO}**); esta API só os valida. Obtenha um token, "
                "clique em **Authorize** e cole o `access_token`."
            ),
            routes=app.routes,
        )
        schema["paths"] = {**ROTAS_SERVERLESS, **schema["paths"]}
        componentes = schema.setdefault("components", {}).setdefault("schemas", {})
        componentes["TokenServerless"] = _TOKEN
        componentes["ErroServerless"] = _ERRO
        app.openapi_schema = schema
        return schema

    app.openapi = openapi
