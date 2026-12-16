from typing import Protocol

from app.application.usuario.dtos import ClienteAutenticado, TokenPayload


class TokenProviderProtocol(Protocol):
    def decodificar_token(self, token: str) -> TokenPayload: ...
    def decodificar_token_cliente(self, token: str) -> ClienteAutenticado: ...
