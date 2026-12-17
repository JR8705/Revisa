"""remove tabela alertas

Revision ID: b7e3c1d9a5f2
Revises: 434945a6f06e
Create Date: 2026-12-17 18:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = 'b7e3c1d9a5f2'
down_revision: Union[str, Sequence[str], None] = '434945a6f06e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIPO_ALERTA = postgresql.ENUM(
    'TROCA_RECENTE',
    'PRECO_ACIMA_MEDIA',
    'MAO_OBRA_ALTA',
    'ITEM_DUPLICADO',
    'ITEM_GENERICO',
    'CONSUMIVEL_CARO',
    'VALOR_ZERADO',
    name='tipo_alerta',
    create_type=False,
)
SEVERIDADE_ALERTA = postgresql.ENUM(
    'ALTA', 'MEDIA', 'BAIXA', name='severidade_alerta', create_type=False
)


def upgrade() -> None:

    op.drop_table('alertas')
    SEVERIDADE_ALERTA.drop(op.get_bind())
    TIPO_ALERTA.drop(op.get_bind())


def downgrade() -> None:

    TIPO_ALERTA.create(op.get_bind())
    SEVERIDADE_ALERTA.create(op.get_bind())
    op.create_table(
        'alertas',
        sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column('id_orcamento', sa.Integer(), nullable=False),
        sa.Column(
            'id_item',
            sa.Integer(),
            nullable=True,
            comment='Nulo = alerta do orçamento inteiro (ex.: mão de obra alta)',
        ),
        sa.Column('tipo', TIPO_ALERTA, nullable=False),
        sa.Column('severidade', SEVERIDADE_ALERTA, nullable=False),
        sa.Column('mensagem', sa.String(255), nullable=False),
        sa.Column(
            'criado_em',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint('id', name='alertas_pkey'),
        sa.ForeignKeyConstraint(
            ['id_orcamento'],
            ['orcamentos.id'],
            name='alertas_id_orcamento_fkey',
            deferrable=True,
            initially='IMMEDIATE',
        ),
        sa.ForeignKeyConstraint(
            ['id_item'],
            ['itens_orcamento.id'],
            name='alertas_id_item_fkey',
            deferrable=True,
            initially='IMMEDIATE',
        ),
    )
    op.create_index('alertas_id_orcamento_idx', 'alertas', ['id_orcamento'])
