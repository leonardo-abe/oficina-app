import logging
import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.infrastructure.observabilidade.contexto_requisicao import request_id_atual
from app.infrastructure.observabilidade.metricas import get_metricas_ordem_servico

try:
    from ddtrace.trace import tracer as _tracer
except ImportError:  # pragma: no cover
    _tracer = None

logger = logging.getLogger("oficina.requisicao")

HEADER_REQUEST_ID = "X-Request-ID"
# aceita o id que vier do API Gateway (ou de outro cliente) só se for "bem-comportado":
# evita log injection (quebra de linha, JSON) e ids gigantes vindos de fora.
_REQUEST_ID_VALIDO = re.compile(r"^[A-Za-z0-9._=-]{1,128}$")
_PREFIXO_ROTAS_OS = "/api/v1/ordens-servico"
_ROTAS_SILENCIOSAS = frozenset({"/health"})


def _classificar_falha(status_code: int) -> str | None:
    if status_code >= 500:
        return "erro_interno"
    if status_code in (409, 422):
        return "regra_negocio"
    return None


class CorrelacaoMiddleware(BaseHTTPMiddleware):
    """Correlação entre requisições + log de acesso estruturado + falhas de OS.

    - request_id: reaproveita o X-Request-ID recebido (o API Gateway envia o requestId
      dele) ou gera um; devolve no header da resposta e marca no span do APM, então o
      mesmo id liga log do gateway -> log da API -> trace no Datadog.
    - um log "requisicao" por chamada, com rota, status e duração (latência).
    - falhas nas rotas de OS viram a métrica oficina.os.falhas (base do alerta de
      "falha no processamento de ordens de serviço").
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        recebido = request.headers.get(HEADER_REQUEST_ID, "")
        request_id = recebido if _REQUEST_ID_VALIDO.match(recebido) else uuid.uuid4().hex
        token = request_id_atual.set(request_id)
        self._marcar_span(request_id)

        inicio = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers[HEADER_REQUEST_ID] = request_id
            return response
        finally:
            self._registrar(request, status_code, (time.perf_counter() - inicio) * 1000)
            request_id_atual.reset(token)

    @staticmethod
    def _marcar_span(request_id: str) -> None:
        if _tracer is None:
            return
        span = _tracer.current_root_span()
        if span is not None:
            span.set_tag("request_id", request_id)

    @staticmethod
    def _registrar(request: Request, status_code: int, duracao_ms: float) -> None:
        rota = request.scope.get("route")
        # template da rota (/api/v1/ordens-servico/{ordem_id}) e não o path concreto:
        # agrupa as chamadas no dashboard sem explodir a cardinalidade das tags.
        rota_template = getattr(rota, "path", request.url.path)
        path = request.url.path

        nivel = logging.DEBUG if path in _ROTAS_SILENCIOSAS else logging.INFO
        if status_code >= 500:
            nivel = logging.ERROR
        logger.log(
            nivel,
            "requisicao",
            extra={
                "http.method": request.method,
                "http.route": rota_template,
                "http.url_path": path,
                "http.status_code": status_code,
                "duration_ms": round(duracao_ms, 2),
            },
        )

        tipo_falha = _classificar_falha(status_code)
        if tipo_falha and path.startswith(_PREFIXO_ROTAS_OS):
            get_metricas_ordem_servico().registrar_falha_processamento(
                operacao=f"{request.method} {rota_template}", tipo=tipo_falha
            )
