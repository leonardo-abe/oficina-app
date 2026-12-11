from app.application.cliente.dtos import ClienteOutput
from app.domain.cliente.entities import Cliente


def cliente_to_output(cliente: Cliente) -> ClienteOutput:
    return ClienteOutput(
        id=cliente.id,
        nome=cliente.nome,
        documento=cliente.documento.valor,
        email=cliente.email,
        telefone=cliente.telefone,
        ativo=cliente.ativo,
    )
