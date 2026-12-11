from dataclasses import dataclass


@dataclass(frozen=True)
class TempoMedioStatusOutput:
    """Tempo médio que as OS passaram em um status, considerando só as passagens já
    concluídas (a OS entrou e depois saiu do status) - uma OS ainda parada no status
    não tem duração fechada e distorceria a média."""

    status: str
    quantidade_passagens: int
    tempo_medio_horas: float
