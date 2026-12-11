from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.ordem_servico.value_objects import StatusOS
from app.infrastructure.db.session import Base

# reaproveita o tipo enum "status_os" já criado pela tabela ordens_servico - sem
# create_type=False o Alembic/create_all tentaria criá-lo de novo e falharia.
_status_os = Enum(StatusOS, name="status_os", create_type=False)


class HistoricoStatusModel(Base):
    __tablename__ = "ordens_servico_historico_status"
    __table_args__ = (
        # cobre as duas consultas que usam esta tabela: o histórico de uma OS em ordem
        # cronológica e a janela LEAD(...) OVER (PARTITION BY ordem ORDER BY ocorrida_em)
        # do relatório de tempo médio por status.
        Index("ix_historico_status_ordem_ocorrida", "ordem_servico_id", "ocorrida_em"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ordem_servico_id: Mapped[int] = mapped_column(
        ForeignKey("ordens_servico.id", ondelete="CASCADE"), nullable=False
    )
    status_anterior: Mapped[StatusOS | None] = mapped_column(_status_os, nullable=True)
    status_novo: Mapped[StatusOS] = mapped_column(_status_os, nullable=False)
    ocorrida_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    ordem_servico: Mapped["OrdemServicoModel"] = relationship(  # noqa: F821
        back_populates="historico_status"
    )
