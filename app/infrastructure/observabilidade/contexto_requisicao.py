from contextvars import ContextVar

# id de correlação da requisição em andamento. É definido pelo middleware de correlação
# (a partir do header X-Request-ID, que o API Gateway preenche com o seu próprio
# requestId) e lido pelo formatter de log - assim toda linha de log emitida durante a
# requisição, em qualquer camada, sai com o mesmo request_id sem precisar passá-lo
# como parâmetro.
request_id_atual: ContextVar[str | None] = ContextVar("request_id_atual", default=None)
