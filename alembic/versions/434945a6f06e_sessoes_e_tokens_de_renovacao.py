"""sessoes e tokens de renovacao

Revision ID: 434945a6f06e
Revises: 8cc678661fb5
Create Date: 2026-12-16 21:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = '434945a6f06e'
down_revision: Union[str, Sequence[str], None] = '8cc678661fb5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_table(
        'sessoes',
        sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column('id_usuario', sa.Integer(), nullable=False),
        sa.Column(
            'criada_em',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('expira_em', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expira_maximo_em', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revogada_em', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id', name='sessoes_pkey'),
        sa.ForeignKeyConstraint(
            ['id_usuario'],
            ['usuarios.id'],
            name='fk_sessoes_id_usuario',
            ondelete='CASCADE',
            deferrable=True,
            initially='IMMEDIATE',
        ),
        sa.CheckConstraint(
            'expira_em <= expira_maximo_em', name='ck_sessoes_prazos'
        ),
    )
    op.create_index('ix_sessoes_id_usuario', 'sessoes', ['id_usuario'])

    op.create_table(
        'tokens_renovacao',
        sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column('id_sessao', sa.Integer(), nullable=False),
        sa.Column('hash', sa.String(64), nullable=False),
        sa.Column(
            'criado_em',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('usado_em', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id', name='tokens_renovacao_pkey'),
        sa.ForeignKeyConstraint(
            ['id_sessao'],
            ['sessoes.id'],
            name='fk_tokens_renovacao_id_sessao',
            ondelete='CASCADE',
            deferrable=True,
            initially='IMMEDIATE',
        ),
        sa.UniqueConstraint('hash', name='uq_tokens_renovacao_hash'),
    )
    op.create_index(
        'ix_tokens_renovacao_id_sessao', 'tokens_renovacao', ['id_sessao']
    )


def downgrade() -> None:

    op.drop_index('ix_tokens_renovacao_id_sessao', table_name='tokens_renovacao')
    op.drop_table('tokens_renovacao')
    op.drop_index('ix_sessoes_id_usuario', table_name='sessoes')
    op.drop_table('sessoes')
