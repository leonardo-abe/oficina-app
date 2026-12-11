from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TransicaoStatusOutput:
    status_anterior: str | None
    status_novo: str
    ocorrida_em: datetime
