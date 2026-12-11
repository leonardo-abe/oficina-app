from dataclasses import dataclass, field
from datetime import datetime

from app.application.ordem_servico.dtos.transicao_status_output import TransicaoStatusOutput


@dataclass(frozen=True)
class StatusOrdemServicoOutput:
    id: int
    status: str
    recebida_em: datetime
    execucao_iniciada_em: datetime | None
    finalizada_em: datetime | None
    historico: list[TransicaoStatusOutput] = field(default_factory=list)
