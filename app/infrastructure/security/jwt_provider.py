from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from app.application.usuario.dtos import ClienteAutenticado, TokenPayload
from app.domain.usuario.exceptions import TokenInvalidoError
from app.domain.usuario.value_objects import Perfil
from app.shared.settings import settings

# Contrato de claims compartilhado com a Function de autenticação por CPF
# (oficina-lambda-auth) e com o Lambda authorizer do API Gateway: mesmo algoritmo, mesmo
# segredo (JWT_SECRET_KEY) e "perfil" distinguindo funcionário (ADMIN/ATENDENTE/MECANICO)
# de cliente final (CLIENTE). Mudar qualquer um destes pontos exige mudar os dois lados.
PERFIL_CLIENTE = "CLIENTE"


class JWTTokenProvider:
    _ALGORITHM = "HS256"
    _CLAIMS_OBRIGATORIAS = ["sub", "perfil", "exp"]

    def gerar_token(self, usuario_id: int, perfil: Perfil) -> str:
        agora = datetime.now(UTC)
        payload = {
            "sub": str(usuario_id),
            "perfil": perfil.value,
            "iat": agora,
            "exp": agora + timedelta(minutes=settings.jwt_expiracao_minutos),
        }
        return jwt.encode(payload, settings.jwt_secret_key, algorithm=self._ALGORITHM)

    def decodificar_token(self, token: str) -> TokenPayload:
        """Token de funcionário. Token de cliente (perfil CLIENTE) é rejeitado aqui."""
        payload = self._decodificar(token)
        try:
            return TokenPayload(usuario_id=int(payload["sub"]), perfil=Perfil(payload["perfil"]))
        except (TypeError, ValueError) as erro:
            # perfil fora do enum (inclusive CLIENTE) ou sub não numérico: antes isso
            # escapava como ValueError e virava 500; é token inválido para esta rota.
            raise TokenInvalidoError from erro

    def decodificar_token_cliente(self, token: str) -> ClienteAutenticado:
        """Token de cliente final, emitido pela Function de autenticação por CPF."""
        payload = self._decodificar(token)
        if payload["perfil"] != PERFIL_CLIENTE:
            raise TokenInvalidoError
        try:
            return ClienteAutenticado(cliente_id=int(payload["sub"]))
        except (TypeError, ValueError) as erro:
            raise TokenInvalidoError from erro

    def _decodificar(self, token: str) -> dict[str, Any]:
        try:
            return jwt.decode(
                token,
                settings.jwt_secret_key,
                algorithms=[self._ALGORITHM],
                options={"require": self._CLAIMS_OBRIGATORIAS},
            )
        except jwt.PyJWTError as erro:
            raise TokenInvalidoError from erro
