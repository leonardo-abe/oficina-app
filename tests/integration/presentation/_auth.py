from datetime import UTC, datetime, timedelta

import jwt

from app.domain.usuario.value_objects import Perfil
from app.infrastructure.security.jwt_provider import PERFIL_CLIENTE, JWTTokenProvider
from app.shared.settings import settings

_token_provider = JWTTokenProvider()


def auth_headers(perfil: Perfil, usuario_id: int = 1) -> dict[str, str]:
    token = _token_provider.gerar_token(usuario_id=usuario_id, perfil=perfil)
    return {"Authorization": f"Bearer {token}"}


def cliente_headers(cliente_id: int) -> dict[str, str]:
    """Token de cliente como a Function de autenticação por CPF emite (a API não tem
    endpoint que gere este token - só o valida)."""
    token = jwt.encode(
        {
            "sub": str(cliente_id),
            "perfil": PERFIL_CLIENTE,
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}
