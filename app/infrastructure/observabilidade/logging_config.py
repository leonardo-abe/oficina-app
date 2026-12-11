import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from app.infrastructure.observabilidade.contexto_requisicao import request_id_atual

try:
    from ddtrace.trace import tracer as _tracer
except ImportError:  # pragma: no cover - ddtrace é dependência; guarda só para scripts
    _tracer = None

# atributos que todo LogRecord tem - o que sobrar em record.__dict__ veio de
# logger.info(..., extra={...}) e vai para o JSON como campo próprio.
_ATRIBUTOS_PADRAO_LOGRECORD = frozenset(
    logging.LogRecord("", 0, "", 0, "", None, None).__dict__.keys()
) | {"message", "asctime", "taskName"}

_LOGGERS_DO_SERVIDOR = ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi")


class JsonFormatter(logging.Formatter):
    """Uma linha JSON por evento, no formato que o Datadog Logs indexa sem pipeline extra.

    Correlação: request_id (mesmo valor do header X-Request-ID / requestId do API
    Gateway) liga as linhas de uma mesma requisição; dd.trace_id/dd.span_id ligam o log
    ao trace do APM (botão "View Trace" no Datadog).
    """

    def format(self, record: logging.LogRecord) -> str:
        evento: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        request_id = request_id_atual.get()
        if request_id:
            evento["request_id"] = request_id

        if _tracer is not None:
            correlacao = _tracer.get_log_correlation_context()
            if correlacao.get("dd.trace_id", "0") != "0":
                evento.update(correlacao)

        for chave, valor in record.__dict__.items():
            if chave not in _ATRIBUTOS_PADRAO_LOGRECORD and not chave.startswith("_"):
                evento[chave] = valor

        if record.exc_info:
            evento["error.kind"] = record.exc_info[0].__name__ if record.exc_info[0] else None
            evento["error.message"] = str(record.exc_info[1])
            evento["error.stack"] = self.formatException(record.exc_info)

        return json.dumps(evento, ensure_ascii=False, default=str)


def configurar_logging(nivel: str, formato: str) -> None:
    """Configura o logging do processo inteiro (app + uvicorn) num único handler.

    formato "json" em qualquer ambiente com coleta de logs (cluster); "texto" só para
    leitura humana em desenvolvimento local.
    """
    handler = logging.StreamHandler(sys.stdout)
    if formato == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )

    raiz = logging.getLogger()
    raiz.handlers = [handler]
    raiz.setLevel(nivel.upper())

    # o uvicorn configura handlers próprios (texto) antes de importar a app; aqui eles
    # passam a propagar para o handler raiz (JSON). O access log do uvicorn é desligado
    # porque o middleware de correlação já registra cada requisição com mais contexto
    # (request_id, duração, status).
    for nome in _LOGGERS_DO_SERVIDOR:
        logger = logging.getLogger(nome)
        logger.handlers = []
        logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
