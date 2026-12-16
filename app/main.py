from datetime import UTC, datetime

from fastapi import Depends, FastAPI, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.session import get_session
from app.infrastructure.observabilidade.logging_config import configurar_logging
from app.presentation.api.v1.clientes.router import router as clientes_router
from app.presentation.api.v1.ordens_servico.router import router as ordens_servico_router
from app.presentation.api.v1.pecas.router import router as pecas_router
from app.presentation.api.v1.servicos.router import router as servicos_router
from app.presentation.api.v1.usuarios.router import router as usuarios_router
from app.presentation.api.v1.veiculos.router import router as veiculos_router
from app.presentation.exception_handlers import registrar_exception_handlers
from app.presentation.middlewares.correlacao import CorrelacaoMiddleware
from app.presentation.openapi import configurar_openapi
from app.shared.settings import settings

configurar_logging(nivel=settings.log_level, formato=settings.log_format)

app = FastAPI(title=settings.app_name)

# middleware mais externo: o request_id já existe quando qualquer outra camada registra
# log, e a duração medida cobre a requisição inteira.
app.add_middleware(CorrelacaoMiddleware)

registrar_exception_handlers(app)
configurar_openapi(app)

app.include_router(usuarios_router)
app.include_router(clientes_router)
app.include_router(veiculos_router)
app.include_router(servicos_router)
app.include_router(pecas_router)
app.include_router(ordens_servico_router)


class HealthCheckSchema(BaseModel):
    status: str
    app_name: str
    environment: str
    versao: str
    database: str
    verificado_em: datetime


@app.get("/health", tags=["health"])
async def health(
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> HealthCheckSchema:
    try:
        await session.execute(text("SELECT 1"))
        database_status = "ok"
    except Exception:
        # o health check precisa detectar qualquer falha de conectividade com o banco
        # (timeout, conexão recusada, credencial inválida etc.), não um tipo específico
        # de erro - por isso o except amplo aqui é intencional, não um anti-pattern.
        database_status = "indisponivel"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthCheckSchema(
        status="ok" if database_status == "ok" else "degradado",
        app_name=settings.app_name,
        environment=settings.environment,
        versao=settings.dd_version,
        database=database_status,
        verificado_em=datetime.now(UTC),
    )
