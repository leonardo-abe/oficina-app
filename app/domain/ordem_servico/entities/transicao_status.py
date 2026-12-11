from dataclasses import dataclass
from datetime import datetime

from app.domain.ordem_servico.value_objects import StatusOS


@dataclass(frozen=True)
class TransicaoStatus:
    """Registro imutável de cada entrada da OS em um status.

    É a fonte de verdade para "quanto tempo a OS ficou em cada etapa" (Diagnóstico,
    Execução, Finalização...): o tempo em um status é a diferença entre a transição que
    entrou nele e a transição seguinte. status_anterior é None só na abertura da OS.
    """

    status_novo: StatusOS
    ocorrida_em: datetime
    status_anterior: StatusOS | None = None
