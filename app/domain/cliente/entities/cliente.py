from dataclasses import dataclass

from app.domain.cliente.value_objects import Documento


@dataclass
class Cliente:
    nome: str
    documento: Documento
    email: str
    telefone: str
    id: int | None = None
    # cliente inativo continua no cadastro (histórico de OS preservado), mas não consegue
    # mais se autenticar por CPF - a Function de autenticação checa este campo.
    ativo: bool = True
