"""fase 3: historico de status da OS, cliente ativo e indices de consulta

- ordens_servico_historico_status: uma linha por entrada da OS em um status, base do
  "tempo médio por status" (Diagnóstico, Execução, Finalização). Backfill a partir dos
  timestamps que já existiam em ordens_servico (recebida/execução/finalização) - para
  as OS antigas, as etapas intermediárias sem timestamp não têm como ser reconstruídas.
- clientes.ativo: status do cliente consultado pela Function de autenticação por CPF.
- índices em ordens_servico.status e recebida_em: filtro/ordenação da listagem e
  agregação do volume diário de OS.

Revision ID: b7e4a1c2d9f0
Revises: 591afe03e128
Create Date: 2026-12-11 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b7e4a1c2d9f0'
down_revision: Union[str, Sequence[str], None] = '591afe03e128'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# o tipo enum status_os já existe (criado com ordens_servico) - só é referenciado aqui.
_status_os = postgresql.ENUM(name='status_os', create_type=False)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'clientes',
        sa.Column('ativo', sa.Boolean(), server_default=sa.true(), nullable=False),
    )

    op.create_table(
        'ordens_servico_historico_status',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('ordem_servico_id', sa.Integer(), nullable=False),
        sa.Column('status_anterior', _status_os, nullable=True),
        sa.Column('status_novo', _status_os, nullable=False),
        sa.Column('ocorrida_em', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['ordem_servico_id'], ['ordens_servico.id'], ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_historico_status_ordem_ocorrida',
        'ordens_servico_historico_status',
        ['ordem_servico_id', 'ocorrida_em'],
        unique=False,
    )

    op.create_index(op.f('ix_ordens_servico_status'), 'ordens_servico', ['status'], unique=False)
    op.create_index(
        op.f('ix_ordens_servico_recebida_em'), 'ordens_servico', ['recebida_em'], unique=False
    )

    # backfill das OS já existentes com o que dá para reconstruir dos timestamps.
    op.execute(
        """
        INSERT INTO ordens_servico_historico_status
            (ordem_servico_id, status_anterior, status_novo, ocorrida_em)
        SELECT id, NULL::status_os, 'RECEBIDA'::status_os, recebida_em FROM ordens_servico
        UNION ALL
        SELECT id, 'AGUARDANDO_APROVACAO'::status_os, 'EM_EXECUCAO'::status_os,
               execucao_iniciada_em
          FROM ordens_servico WHERE execucao_iniciada_em IS NOT NULL
        UNION ALL
        SELECT id, 'EM_EXECUCAO'::status_os, 'FINALIZADA'::status_os, finalizada_em
          FROM ordens_servico WHERE finalizada_em IS NOT NULL
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_ordens_servico_recebida_em'), table_name='ordens_servico')
    op.drop_index(op.f('ix_ordens_servico_status'), table_name='ordens_servico')
    op.drop_index(
        'ix_historico_status_ordem_ocorrida', table_name='ordens_servico_historico_status'
    )
    op.drop_table('ordens_servico_historico_status')
    op.drop_column('clientes', 'ativo')
