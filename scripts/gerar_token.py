"""Gera um JWT de teste para usar a API localmente, sem o API Gateway.

Na AWS, os tokens são emitidos pelas Functions de autenticação (oficina-lambda-auth).
Localmente elas não existem, então este script assina um token no mesmo formato com o
JWT_SECRET_KEY do .env; a API o aceita porque confere a assinatura com esse segredo.
Só serve para desenvolvimento: na AWS o segredo fica no Parameter Store.

    uv run python -m scripts.gerar_token --perfil ADMIN --id 1
    uv run python -m scripts.gerar_token --perfil CLIENTE --id 3
"""

import argparse
from datetime import UTC, datetime, timedelta

import jwt

from app.domain.usuario.value_objects import Perfil
from app.infrastructure.security.jwt_provider import PERFIL_CLIENTE
from app.shared.settings import settings

PERFIS = [*(p.value for p in Perfil), PERFIL_CLIENTE]


def gerar_token(perfil: str, sub: int, minutos: int) -> str:
    agora = datetime.now(UTC)
    payload = {
        "sub": str(sub),
        "perfil": perfil,
        "iat": agora,
        "exp": agora + timedelta(minutes=minutos),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--perfil", choices=PERFIS, required=True)
    parser.add_argument("--id", type=int, required=True, help="id do usuário ou do cliente")
    parser.add_argument("--minutos", type=int, default=settings.jwt_expiracao_minutos)
    args = parser.parse_args(argv)
    print(gerar_token(args.perfil, args.id, args.minutos))


if __name__ == "__main__":
    main()
