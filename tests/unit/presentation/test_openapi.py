from app.main import app
from app.presentation.openapi import TAG_AUTENTICACAO


def test_swagger_documenta_as_rotas_de_login_serverless():
    schema = app.openapi()

    for rota in ("/auth/cliente", "/auth/funcionario"):
        operacao = schema["paths"][rota]["post"]
        assert operacao["tags"] == [TAG_AUTENTICACAO]
        assert operacao["security"] == []
        assert set(operacao["responses"]) == {"200", "400", "401", "503"}
    assert "TokenServerless" in schema["components"]["schemas"]


def test_api_nao_tem_mais_rota_propria_de_login():
    schema = app.openapi()

    assert "/api/v1/auth/login" not in schema["paths"]
    assert not any(getattr(r, "path", None) == "/auth/cliente" for r in app.routes)


def test_schema_e_gerado_uma_vez():
    assert app.openapi() is app.openapi()
