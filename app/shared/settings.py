from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKENDS_NOTIFICACAO_VALIDOS = {"log", "smtp", "sns"}
_CAMPOS_SMTP_OBRIGATORIOS = (
    "smtp_host",
    "smtp_port",
    "smtp_usuario",
    "smtp_senha",
    "smtp_remetente",
)
_BACKENDS_METRICAS_VALIDOS = {"log", "datadog"}
_FORMATOS_LOG_VALIDOS = {"json", "texto"}


def _validar_opcao(campo: str, valor: str, opcoes_validas: set[str]) -> None:
    if valor not in opcoes_validas:
        opcoes = ", ".join(sorted(opcoes_validas))
        raise ValueError(f"{campo} deve ser um de: {opcoes} (recebido: {valor!r})")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str
    environment: str
    # versão em execução: o pipeline grava o commit curto em DD_VERSION (a mesma tag
    # de versão que o Datadog usa nos traces); fora do cluster fica "local".
    dd_version: str = "local"
    database_url: str

    jwt_secret_key: str
    jwt_expiracao_minutos: int

    seed_admin_email: str
    seed_admin_senha: str
    seed_atendente_email: str
    seed_atendente_senha: str
    seed_mecanico_email: str
    seed_mecanico_senha: str

    # observabilidade: log_format "json" em qualquer ambiente com coleta de logs
    # (cluster/Datadog), "texto" para leitura humana local. metricas_backend "datadog"
    # envia as métricas de negócio ao Datadog Agent (DogStatsD); "log" só registra.
    log_level: str
    log_format: str
    metricas_backend: str

    # notificacao_backend é obrigatório (segue o padrão do resto das configs), mas os
    # campos smtp_*/sns_* são condicionalmente obrigatórios - só fazem sentido quando o
    # backend escolhido é "smtp"/"sns". Por isso ficam com default None em vez de seguir
    # a regra geral "todo campo é obrigatório": aqui, "obrigatório" depende de outro
    # campo, o que só o model_validator abaixo consegue expressar.
    notificacao_backend: str
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_usuario: str | None = None
    smtp_senha: str | None = None
    smtp_remetente: str | None = None
    sns_topic_arn: str | None = None

    @model_validator(mode="after")
    def _validar_configuracao_de_notificacao(self) -> "Settings":
        _validar_opcao(
            "notificacao_backend", self.notificacao_backend, _BACKENDS_NOTIFICACAO_VALIDOS
        )

        if self.notificacao_backend == "smtp":
            faltando = [
                campo for campo in _CAMPOS_SMTP_OBRIGATORIOS if getattr(self, campo) is None
            ]
            if faltando:
                raise ValueError(
                    "notificacao_backend=smtp exige os campos: " + ", ".join(faltando)
                )

        if self.notificacao_backend == "sns" and not self.sns_topic_arn:
            raise ValueError("notificacao_backend=sns exige o campo: sns_topic_arn")

        return self

    @model_validator(mode="after")
    def _validar_configuracao_de_observabilidade(self) -> "Settings":
        _validar_opcao("metricas_backend", self.metricas_backend, _BACKENDS_METRICAS_VALIDOS)
        _validar_opcao("log_format", self.log_format, _FORMATOS_LOG_VALIDOS)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
