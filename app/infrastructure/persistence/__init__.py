from app.infrastructure.persistence.cliente.models import ClienteModel
from app.infrastructure.persistence.ordem_servico.models import (
    HistoricoStatusModel,
    ItemPecaModel,
    ItemServicoModel,
    OrdemServicoModel,
)
from app.infrastructure.persistence.peca.models import PecaModel
from app.infrastructure.persistence.servico.models import ServicoModel
from app.infrastructure.persistence.usuario.models import UsuarioModel
from app.infrastructure.persistence.veiculo.models import VeiculoModel

__all__ = [
    "ClienteModel",
    "HistoricoStatusModel",
    "ItemPecaModel",
    "ItemServicoModel",
    "OrdemServicoModel",
    "PecaModel",
    "ServicoModel",
    "UsuarioModel",
    "VeiculoModel",
]
