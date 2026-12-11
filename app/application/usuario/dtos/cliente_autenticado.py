from dataclasses import dataclass


@dataclass(frozen=True)
class ClienteAutenticado:
    """Identidade do cliente final extraída do JWT emitido pela Function serverless de
    autenticação por CPF (repositório oficina-lambda-auth). Esta API não emite tokens de
    cliente - só os valida."""

    cliente_id: int
