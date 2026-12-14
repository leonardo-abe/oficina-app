from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.application.usuario.dtos import ClienteAutenticado
from app.domain.usuario.value_objects import Perfil
from app.presentation.api.v1.auth.dependencies import get_cliente_autenticado, require_roles
from app.presentation.api.v1.ordens_servico.controller import OrdemServicoController
from app.presentation.api.v1.ordens_servico.dependencies import get_ordem_servico_controller
from app.presentation.api.v1.ordens_servico.schemas import (
    OrdemServicoCreateSchema,
    OrdemServicoSchema,
    OrdemServicoStatusSchema,
    RelatorioTempoMedioExecucaoSchema,
    TempoMedioStatusSchema,
)

router = APIRouter(prefix="/api/v1/ordens-servico", tags=["ordens-servico"])

# Permissões seguem a tabela do desafio: diagnóstico/execução são do MECANICO,
# entrega/cancelamento são do ATENDENTE, ADMIN pode tudo. Consulta administrativa é
# liberada a qualquer perfil autenticado.
#
# Rotas do cliente final (minhas OS, status, aprovar/reprovar orçamento) exigem o JWT
# de cliente, obtido autenticando por CPF na Function serverless (POST /auth/cliente no
# API Gateway). O cliente só enxerga as próprias OS - o id dele vem do token.
_admin_atendente = Depends(require_roles(Perfil.ADMIN, Perfil.ATENDENTE))
_admin_mecanico = Depends(require_roles(Perfil.ADMIN, Perfil.MECANICO))
_qualquer_perfil = Depends(require_roles(Perfil.ADMIN, Perfil.ATENDENTE, Perfil.MECANICO))
_apenas_admin = Depends(require_roles(Perfil.ADMIN))
ClienteLogado = Annotated[ClienteAutenticado, Depends(get_cliente_autenticado)]
Controller = Annotated[OrdemServicoController, Depends(get_ordem_servico_controller)]


@router.post("/", status_code=status.HTTP_201_CREATED, dependencies=[_admin_atendente])
async def criar_ordem_servico(
    dados: OrdemServicoCreateSchema, controller: Controller
) -> OrdemServicoSchema:
    return await controller.criar(dados)


@router.post("/{ordem_id}/diagnostico", dependencies=[_admin_mecanico])
async def iniciar_diagnostico(ordem_id: int, controller: Controller) -> OrdemServicoSchema:
    return await controller.iniciar_diagnostico(ordem_id)


@router.post("/{ordem_id}/orcamento/gerar", dependencies=[_admin_mecanico])
async def gerar_orcamento(ordem_id: int, controller: Controller) -> OrdemServicoSchema:
    return await controller.gerar_orcamento(ordem_id)


@router.post("/{ordem_id}/orcamento/aprovar", tags=["cliente"])
async def aprovar_orcamento(
    ordem_id: int, cliente: ClienteLogado, controller: Controller
) -> OrdemServicoSchema:
    return await controller.aprovar_orcamento(ordem_id, cliente.cliente_id)


@router.post("/{ordem_id}/orcamento/reprovar", tags=["cliente"])
async def reprovar_orcamento(
    ordem_id: int, cliente: ClienteLogado, controller: Controller
) -> OrdemServicoSchema:
    return await controller.reprovar_orcamento(ordem_id, cliente.cliente_id)


@router.post("/{ordem_id}/execucao/finalizar", dependencies=[_admin_mecanico])
async def finalizar_execucao(ordem_id: int, controller: Controller) -> OrdemServicoSchema:
    return await controller.finalizar_execucao(ordem_id)


@router.post("/{ordem_id}/entrega", dependencies=[_admin_atendente])
async def entregar_ordem_servico(ordem_id: int, controller: Controller) -> OrdemServicoSchema:
    return await controller.entregar(ordem_id)


@router.post("/{ordem_id}/cancelamento", dependencies=[_admin_atendente])
async def cancelar_ordem_servico(ordem_id: int, controller: Controller) -> OrdemServicoSchema:
    return await controller.cancelar(ordem_id)


@router.get("/", dependencies=[_qualquer_perfil])
async def listar_ordens_servico(
    controller: Controller,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[OrdemServicoSchema]:
    return await controller.listar(limit=limit, offset=offset)


# declarada antes de "/{ordem_id}" - senão "minhas" seria lido como um ordem_id.
@router.get("/minhas", tags=["cliente"])
async def listar_minhas_ordens_servico(
    cliente: ClienteLogado,
    controller: Controller,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[OrdemServicoSchema]:
    return await controller.listar_do_cliente(cliente.cliente_id, limit=limit, offset=offset)


@router.get("/relatorios/tempo-medio-execucao", dependencies=[_apenas_admin])
async def relatorio_tempo_medio_execucao(
    controller: Controller,
) -> RelatorioTempoMedioExecucaoSchema:
    return await controller.relatorio_tempo_medio_execucao()


@router.get("/relatorios/tempo-medio-por-status", dependencies=[_apenas_admin])
async def relatorio_tempo_medio_por_status(
    controller: Controller,
) -> list[TempoMedioStatusSchema]:
    return await controller.relatorio_tempo_medio_por_status()


@router.get("/{ordem_id}", dependencies=[_qualquer_perfil])
async def buscar_ordem_servico(ordem_id: int, controller: Controller) -> OrdemServicoSchema:
    return await controller.buscar(ordem_id)


@router.get("/{ordem_id}/status", tags=["cliente"])
async def consultar_status_ordem_servico(
    ordem_id: int, cliente: ClienteLogado, controller: Controller
) -> OrdemServicoStatusSchema:
    return await controller.consultar_status(ordem_id, cliente.cliente_id)
