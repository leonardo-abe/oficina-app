from collections import defaultdict
from dataclasses import replace

from app.application.ordem_servico.dtos import TempoMedioStatusOutput
from app.domain.cliente.entities import Cliente
from app.domain.ordem_servico.entities import OrdemServico
from app.domain.peca.entities import Peca
from app.domain.peca.exceptions import PecaNaoEncontradaError
from app.domain.servico.entities import Servico
from app.domain.usuario.entities import Usuario
from app.domain.usuario.value_objects import Perfil
from app.domain.veiculo.entities import Veiculo


class FakeClienteRepository:
    def __init__(self) -> None:
        self._clientes: dict[int, Cliente] = {}
        self._proximo_id = 1

    async def criar(self, cliente: Cliente) -> Cliente:
        cliente.id = self._proximo_id
        self._clientes[cliente.id] = cliente
        self._proximo_id += 1
        return cliente

    async def buscar_por_id(self, cliente_id: int) -> Cliente | None:
        return self._clientes.get(cliente_id)

    async def buscar_por_documento(self, documento: str) -> Cliente | None:
        return next(
            (c for c in self._clientes.values() if c.documento.valor == documento), None
        )

    async def existe_com_documento(self, documento: str) -> bool:
        return any(cliente.documento.valor == documento for cliente in self._clientes.values())

    async def listar(self, limit: int = 50, offset: int = 0) -> list[Cliente]:
        return list(self._clientes.values())[offset : offset + limit]

    async def atualizar(self, cliente: Cliente) -> Cliente:
        self._clientes[cliente.id] = cliente
        return cliente

    async def remover(self, cliente_id: int) -> None:
        self._clientes.pop(cliente_id, None)


class FakeVeiculoRepository:
    def __init__(self) -> None:
        self._veiculos: dict[int, Veiculo] = {}
        self._proximo_id = 1

    async def criar(self, veiculo: Veiculo) -> Veiculo:
        veiculo.id = self._proximo_id
        self._veiculos[veiculo.id] = veiculo
        self._proximo_id += 1
        return veiculo

    async def buscar_por_id(self, veiculo_id: int) -> Veiculo | None:
        return self._veiculos.get(veiculo_id)

    async def buscar_por_placa(self, placa: str) -> Veiculo | None:
        return next((v for v in self._veiculos.values() if v.placa.valor == placa), None)

    async def existe_com_placa(self, placa: str) -> bool:
        return any(veiculo.placa.valor == placa for veiculo in self._veiculos.values())

    async def listar(
        self, cliente_id: int | None = None, limit: int = 50, offset: int = 0
    ) -> list[Veiculo]:
        veiculos = list(self._veiculos.values())
        if cliente_id is not None:
            veiculos = [v for v in veiculos if v.cliente_id == cliente_id]
        return veiculos[offset : offset + limit]

    async def atualizar(self, veiculo: Veiculo) -> Veiculo:
        self._veiculos[veiculo.id] = veiculo
        return veiculo

    async def remover(self, veiculo_id: int) -> None:
        self._veiculos.pop(veiculo_id, None)


class FakeServicoRepository:
    def __init__(self) -> None:
        self._servicos: dict[int, Servico] = {}
        self._proximo_id = 1

    async def criar(self, servico: Servico) -> Servico:
        servico.id = self._proximo_id
        self._servicos[servico.id] = servico
        self._proximo_id += 1
        return servico

    async def buscar_por_id(self, servico_id: int) -> Servico | None:
        return self._servicos.get(servico_id)

    async def listar(
        self, nome: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[Servico]:
        servicos = list(self._servicos.values())
        if nome is not None:
            servicos = [s for s in servicos if nome.lower() in s.nome.lower()]
        return servicos[offset : offset + limit]

    async def atualizar(self, servico: Servico) -> Servico:
        self._servicos[servico.id] = servico
        return servico

    async def remover(self, servico_id: int) -> None:
        self._servicos.pop(servico_id, None)


class FakePecaRepository:
    def __init__(self) -> None:
        self._pecas: dict[int, Peca] = {}
        self._proximo_id = 1

    async def criar(self, peca: Peca) -> Peca:
        peca.id = self._proximo_id
        self._pecas[peca.id] = peca
        self._proximo_id += 1
        return peca

    async def buscar_por_id(self, peca_id: int) -> Peca | None:
        # cópia, não a referência viva do dict - decrementar_estoque/incrementar_estoque
        # simulam um UPDATE atômico direto no "banco", independente de qualquer mutação
        # em memória que o chamador tenha feito na entidade lida (mesma semântica do
        # repositório real, onde ler não afeta o que está persistido até uma escrita).
        peca = self._pecas.get(peca_id)
        return replace(peca) if peca is not None else None

    async def listar(
        self, nome: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[Peca]:
        pecas = list(self._pecas.values())
        if nome is not None:
            pecas = [p for p in pecas if nome.lower() in p.nome.lower()]
        return pecas[offset : offset + limit]

    async def atualizar(self, peca: Peca) -> Peca:
        self._pecas[peca.id] = peca
        return peca

    async def decrementar_estoque(self, peca_id: int, quantidade: int) -> Peca:
        peca = self._pecas.get(peca_id)
        if peca is None:
            raise PecaNaoEncontradaError(peca_id)
        peca.baixar_estoque(quantidade)
        return peca

    async def incrementar_estoque(self, peca_id: int, quantidade: int) -> Peca:
        peca = self._pecas.get(peca_id)
        if peca is None:
            raise PecaNaoEncontradaError(peca_id)
        peca.repor_estoque(quantidade)
        return peca

    async def remover(self, peca_id: int) -> None:
        self._pecas.pop(peca_id, None)


class FakeOrdemServicoRepository:
    def __init__(self) -> None:
        self._ordens: dict[int, OrdemServico] = {}
        self._proximo_id = 1

    async def criar(self, ordem: OrdemServico) -> OrdemServico:
        ordem.id = self._proximo_id
        self._ordens[ordem.id] = ordem
        self._proximo_id += 1
        return ordem

    async def buscar_por_id(self, ordem_id: int) -> OrdemServico | None:
        return self._ordens.get(ordem_id)

    async def listar(self, limit: int = 50, offset: int = 0) -> list[OrdemServico]:
        return list(self._ordens.values())[offset : offset + limit]

    async def listar_por_cliente(
        self, cliente_id: int, limit: int = 50, offset: int = 0
    ) -> list[OrdemServico]:
        do_cliente = [o for o in self._ordens.values() if o.cliente_id == cliente_id]
        do_cliente.sort(key=lambda ordem: ordem.recebida_em, reverse=True)
        return do_cliente[offset : offset + limit]

    async def atualizar(self, ordem: OrdemServico) -> OrdemServico:
        self._ordens[ordem.id] = ordem
        return ordem

    async def tempo_medio_por_status(self) -> list[TempoMedioStatusOutput]:
        duracoes: dict[str, list[float]] = defaultdict(list)
        for ordem in self._ordens.values():
            historico = ordem.historico_status
            for entrada, saida in zip(historico, historico[1:], strict=False):
                duracoes[entrada.status_novo.value].append(
                    (saida.ocorrida_em - entrada.ocorrida_em).total_seconds()
                )
        return [
            TempoMedioStatusOutput(
                status=status,
                quantidade_passagens=len(valores),
                tempo_medio_horas=sum(valores) / len(valores) / 3600,
            )
            for status, valores in sorted(duracoes.items())
        ]


class FakeMetricasOrdemServico:
    def __init__(self) -> None:
        self.criacoes = 0
        self.transicoes: list[tuple[str, str, float]] = []
        self.falhas_integracao: list[tuple[str, str]] = []
        self.falhas_processamento: list[tuple[str, str]] = []

    def registrar_criacao(self) -> None:
        self.criacoes += 1

    def registrar_transicao(self, status_anterior, status_novo, segundos_no_status_anterior):
        self.transicoes.append(
            (status_anterior.value, status_novo.value, segundos_no_status_anterior)
        )

    def registrar_falha_integracao(self, integracao: str, operacao: str) -> None:
        self.falhas_integracao.append((integracao, operacao))

    def registrar_falha_processamento(self, operacao: str, tipo: str) -> None:
        self.falhas_processamento.append((operacao, tipo))


class FakeUsuarioRepository:
    def __init__(self) -> None:
        self._usuarios: dict[int, Usuario] = {}
        self._proximo_id = 1

    async def criar(self, usuario: Usuario) -> Usuario:
        usuario.id = self._proximo_id
        self._usuarios[usuario.id] = usuario
        self._proximo_id += 1
        return usuario

    async def buscar_por_id(self, usuario_id: int) -> Usuario | None:
        return self._usuarios.get(usuario_id)

    async def buscar_por_email(self, email: str) -> Usuario | None:
        return next((u for u in self._usuarios.values() if u.email == email), None)

    async def existe_com_email(self, email: str) -> bool:
        return any(usuario.email == email for usuario in self._usuarios.values())


class FakePasswordHasher:
    def hash(self, senha: str) -> str:
        return f"hash({senha})"

    def verify(self, senha: str, senha_hash: str) -> bool:
        return senha_hash == self.hash(senha)


class FakeTokenProvider:
    def __init__(self) -> None:
        self.tokens_gerados: list[tuple[int, Perfil]] = []

    def gerar_token(self, usuario_id: int, perfil: Perfil) -> str:
        self.tokens_gerados.append((usuario_id, perfil))
        return f"token-{usuario_id}-{perfil.value}"


class FakeNotificadorOrcamento:
    def __init__(self) -> None:
        self.notificacoes_enviadas: list[tuple[str, str, int]] = []
        self.notificacoes_de_status: list[tuple[str, str, int, str]] = []

    async def notificar_orcamento_gerado(self, destinatario_nome, destinatario_email, ordem):
        self.notificacoes_enviadas.append((destinatario_nome, destinatario_email, ordem.id))

    async def notificar_mudanca_status(self, destinatario_nome, destinatario_email, ordem):
        self.notificacoes_de_status.append(
            (destinatario_nome, destinatario_email, ordem.id, ordem.status)
        )


class FakeNotificadorQueFalha:
    """Simula o canal de notificação (SNS/SMTP) fora do ar."""

    async def notificar_orcamento_gerado(self, destinatario_nome, destinatario_email, ordem):
        raise ConnectionError("canal de notificação indisponível")

    async def notificar_mudanca_status(self, destinatario_nome, destinatario_email, ordem):
        raise ConnectionError("canal de notificação indisponível")
