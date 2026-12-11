from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.domain.usuario.exceptions import TokenInvalidoError
from app.domain.usuario.value_objects import Perfil
from app.infrastructure.security.jwt_provider import PERFIL_CLIENTE, JWTTokenProvider
from app.shared.settings import settings


def _token(**claims) -> str:
    """Simula um token emitido pela Function de autenticação por CPF (mesmo segredo)."""
    base = {"exp": datetime.now(UTC) + timedelta(minutes=5)}
    return jwt.encode({**base, **claims}, settings.jwt_secret_key, algorithm="HS256")


def test_token_de_cliente_valido_devolve_cliente_autenticado():
    cliente = JWTTokenProvider().decodificar_token_cliente(
        _token(sub="12", perfil=PERFIL_CLIENTE)
    )

    assert cliente.cliente_id == 12


def test_token_de_funcionario_nao_vale_como_token_de_cliente():
    token = JWTTokenProvider().gerar_token(1, Perfil.ADMIN)

    with pytest.raises(TokenInvalidoError):
        JWTTokenProvider().decodificar_token_cliente(token)


def test_token_de_cliente_nao_vale_como_token_de_funcionario():
    # antes, um perfil fora do enum escapava como ValueError (500); agora é 401.
    with pytest.raises(TokenInvalidoError):
        JWTTokenProvider().decodificar_token(_token(sub="12", perfil=PERFIL_CLIENTE))


@pytest.mark.parametrize(
    "claims",
    [
        {"perfil": PERFIL_CLIENTE},  # sem sub
        {"sub": "12"},  # sem perfil
        {"sub": "abc", "perfil": PERFIL_CLIENTE},  # sub não numérico
    ],
)
def test_token_de_cliente_com_claims_invalidas_e_rejeitado(claims):
    with pytest.raises(TokenInvalidoError):
        JWTTokenProvider().decodificar_token_cliente(_token(**claims))


def test_token_sem_expiracao_e_rejeitado():
    token = jwt.encode(
        {"sub": "12", "perfil": PERFIL_CLIENTE}, settings.jwt_secret_key, algorithm="HS256"
    )

    with pytest.raises(TokenInvalidoError):
        JWTTokenProvider().decodificar_token_cliente(token)


def test_token_assinado_com_outro_segredo_e_rejeitado():
    token = jwt.encode(
        {
            "sub": "12",
            "perfil": PERFIL_CLIENTE,
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        "outro-segredo-qualquer-com-mais-de-32-bytes",
        algorithm="HS256",
    )

    with pytest.raises(TokenInvalidoError):
        JWTTokenProvider().decodificar_token_cliente(token)
