from datadog.dogstatsd import DogStatsd

from app.domain.ordem_servico.value_objects import StatusOS

# Nomes das métricas = contrato com os dashboards/monitores declarados em Terraform
# (oficina-infra-k8s/observabilidade). Renomear aqui exige renomear lá.
METRICA_OS_ABERTAS = "oficina.os.abertas"
METRICA_OS_TRANSICOES = "oficina.os.transicoes"
METRICA_OS_TEMPO_NO_STATUS = "oficina.os.tempo_no_status"
METRICA_OS_FALHAS = "oficina.os.falhas"
METRICA_INTEGRACAO_FALHAS = "oficina.integracao.falhas"


class DatadogMetricasOrdemServico:
    """Envia as métricas de negócio ao Datadog Agent via DogStatsD (UDP, não bloqueia).

    O host do Agent vem de DD_AGENT_HOST (no cluster, o IP do node - o Agent roda como
    DaemonSet) e as tags env/service/version de DD_ENV/DD_SERVICE/DD_VERSION
    (unified service tagging), lidas pelo próprio cliente DogStatsd.
    """

    def __init__(self, cliente: DogStatsd | None = None) -> None:
        self._statsd = cliente or DogStatsd()

    def registrar_criacao(self) -> None:
        # distribution com valor 1 (não increment): o Datadog conta cada OS exatamente
        # (count:oficina.os.abertas), sem a conversão de taxa por segundo do contador
        # DogStatsD, que deixava o painel de volume de OS com valores fracionados.
        self._statsd.distribution(METRICA_OS_ABERTAS, 1)

    def registrar_transicao(
        self,
        status_anterior: StatusOS,
        status_novo: StatusOS,
        segundos_no_status_anterior: float,
    ) -> None:
        self._statsd.increment(
            METRICA_OS_TRANSICOES,
            tags=[f"status_anterior:{status_anterior.value}", f"status_novo:{status_novo.value}"],
        )
        # distribution (não histogram): permite média/percentis globais entre todas as
        # réplicas da API - o painel "tempo médio por status" agrega por tag status.
        self._statsd.distribution(
            METRICA_OS_TEMPO_NO_STATUS,
            segundos_no_status_anterior,
            tags=[f"status:{status_anterior.value}"],
        )

    def registrar_falha_integracao(self, integracao: str, operacao: str) -> None:
        self._statsd.increment(
            METRICA_INTEGRACAO_FALHAS, tags=[f"integracao:{integracao}", f"operacao:{operacao}"]
        )

    def registrar_falha_processamento(self, operacao: str, tipo: str) -> None:
        self._statsd.increment(METRICA_OS_FALHAS, tags=[f"operacao:{operacao}", f"tipo:{tipo}"])
