import jwt
import pytest

from app.infrastructure.security.jwt_provider import JWTTokenProvider
from app.shared.settings import settings
from scripts import gerar_token


def test_token_de_funcionario_e_aceito_pela_api(capsys):
    gerar_token.main(["--perfil", "ATENDENTE", "--id", "4"])

    token = capsys.readouterr().out.strip()
    payload = JWTTokenProvider().decodificar_token(token)
    assert payload.usuario_id == 4
    assert payload.perfil.value == "ATENDENTE"


def test_token_de_cliente_e_aceito_pela_api(capsys):
    gerar_token.main(["--perfil", "CLIENTE", "--id", "9", "--minutos", "5"])

    token = capsys.readouterr().out.strip()
    assert JWTTokenProvider().decodificar_token_cliente(token).cliente_id == 9
    claims = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 300


def test_recusa_perfil_desconhecido():
    with pytest.raises(SystemExit):
        gerar_token.main(["--perfil", "ROOT", "--id", "1"])
