import logging

from app.domain.ordem_servico.value_objects import StatusOS
from app.infrastructure.observabilidade.datadog_metricas_ordem_servico import (
    METRICA_INTEGRACAO_FALHAS,
    METRICA_OS_CRIADAS,
    METRICA_OS_FALHAS,
    METRICA_OS_TEMPO_NO_STATUS,
    METRICA_OS_TRANSICOES,
    DatadogMetricasOrdemServico,
)
from app.infrastructure.observabilidade.log_metricas_ordem_servico import (
    LogMetricasOrdemServico,
)


class _FakeStatsd:
    def __init__(self) -> None:
        self.chamadas: list[tuple] = []

    def increment(self, metrica, tags=None):
        self.chamadas.append(("increment", metrica, None, tags))

    def distribution(self, metrica, valor, tags=None):
        self.chamadas.append(("distribution", metrica, valor, tags))


def test_datadog_registra_criacao():
    statsd = _FakeStatsd()

    DatadogMetricasOrdemServico(cliente=statsd).registrar_criacao()

    assert statsd.chamadas == [("increment", METRICA_OS_CRIADAS, None, None)]


def test_datadog_registra_transicao_com_contagem_e_tempo_no_status_anterior():
    statsd = _FakeStatsd()

    DatadogMetricasOrdemServico(cliente=statsd).registrar_transicao(
        StatusOS.EM_DIAGNOSTICO, StatusOS.AGUARDANDO_APROVACAO, 7200.0
    )

    assert statsd.chamadas == [
        (
            "increment",
            METRICA_OS_TRANSICOES,
            None,
            ["status_anterior:EM_DIAGNOSTICO", "status_novo:AGUARDANDO_APROVACAO"],
        ),
        ("distribution", METRICA_OS_TEMPO_NO_STATUS, 7200.0, ["status:EM_DIAGNOSTICO"]),
    ]


def test_datadog_registra_falhas_com_tags():
    statsd = _FakeStatsd()
    metricas = DatadogMetricasOrdemServico(cliente=statsd)

    metricas.registrar_falha_integracao("notificacao", "mudanca_status")
    metricas.registrar_falha_processamento("POST /api/v1/ordens-servico/", "erro_interno")

    assert statsd.chamadas == [
        (
            "increment",
            METRICA_INTEGRACAO_FALHAS,
            None,
            ["integracao:notificacao", "operacao:mudanca_status"],
        ),
        (
            "increment",
            METRICA_OS_FALHAS,
            None,
            ["operacao:POST /api/v1/ordens-servico/", "tipo:erro_interno"],
        ),
    ]


def test_log_metricas_registra_cada_metrica_em_log(caplog):
    metricas = LogMetricasOrdemServico()

    with caplog.at_level(logging.DEBUG):
        metricas.registrar_criacao()
        metricas.registrar_transicao(StatusOS.RECEBIDA, StatusOS.EM_DIAGNOSTICO, 1.5)
        metricas.registrar_falha_integracao("notificacao", "orcamento_gerado")
        metricas.registrar_falha_processamento("GET /x", "regra_negocio")

    assert [registro.metrica for registro in caplog.records] == [
        "oficina.os.criadas",
        "oficina.os.transicoes",
        "oficina.integracao.falhas",
        "oficina.os.falhas",
    ]
