FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# instala as dependências antes de copiar o código da aplicação - camada de cache
# separada, que só é invalidada quando pyproject.toml/uv.lock mudam (não a cada alteração
# de código-fonte). --no-install-project instala só as dependências aqui; o projeto em
# si é instalado pelo uv sync de baixo, depois que o código-fonte chega - por isso essa
# linha sozinha é só a primeira metade do setup, não o resultado final.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev --no-build

COPY . .
RUN uv sync --frozen --no-dev --no-build


FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH"

# roda como usuário não-root - o container nunca precisa de privilégio de root em runtime
RUN useradd --create-home --shell /usr/sbin/nologin appuser

# só o que é necessário em runtime vem do builder - código de teste, documentação e
# ferramentas de relatório (que entravam via COPY . . de um build single-stage) não
# fazem parte da imagem final.
COPY --from=builder --chown=appuser:appuser /app/.venv ./.venv
COPY --from=builder --chown=appuser:appuser /app/app ./app
COPY --from=builder --chown=appuser:appuser /app/scripts ./scripts
COPY --from=builder --chown=appuser:appuser /app/migrations ./migrations
COPY --from=builder --chown=appuser:appuser /app/alembic.ini ./
COPY --from=builder --chown=appuser:appuser /app/pyproject.toml /app/uv.lock ./

USER appuser

EXPOSE 8000

# usado pelo Docker/compose; no Kubernetes as probes do Deployment (k8s/deployment.yaml)
# fazem o mesmo papel e são o que efetivamente controla religamento/tráfego dos pods.
# chama o python do venv diretamente (já está no PATH) em vez de "uv run" - "uv run"
# pode dar sync/instalar pacotes se o lockfile/venv não baterem, o que não deveria
# acontecer num healthcheck (nem builda nada em runtime, nem depende de rede externa).
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# uso local (docker compose): migration + API num container só. No Kubernetes o
# Deployment sobrescreve este comando (a migration roda num Job separado) - ver
# k8s/base/deployment.yaml. ddtrace-run liga o APM do Datadog; sem Agent por perto
# (local), basta DD_TRACE_ENABLED=false, que o docker-compose.yml já define.
CMD ["sh", "-c", "alembic upgrade head && ddtrace-run uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
