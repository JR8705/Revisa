"""manutencao sem orcamento

Revision ID: c41f8a2d6e09
Revises: b7e3c1d9a5f2
Create Date: 2026-12-18 09:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'c41f8a2d6e09'
down_revision: Union[str, Sequence[str], None] = 'b7e3c1d9a5f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column('manutencoes', sa.Column('id_veiculo', sa.Integer(), nullable=True))
    op.execute(
        'UPDATE manutencoes AS m SET id_veiculo = o.id_veiculo '
        'FROM orcamentos AS o WHERE o.id = m.id_orcamento'
    )
    op.alter_column('manutencoes', 'id_veiculo', nullable=False)
    op.add_column(
        'manutencoes',
        sa.Column(
            'descricao',
            sa.String(255),
            nullable=True,
            comment='Só na manutenção sem orçamento, e obrigatória nela',
        ),
    )
    op.alter_column('manutencoes', 'id_orcamento', nullable=True)

    op.create_unique_constraint(
        'uq_orcamentos_id_id_veiculo', 'orcamentos', ['id', 'id_veiculo']
    )
    op.drop_constraint(
        'manutencoes_id_orcamento_fkey', 'manutencoes', type_='foreignkey'
    )
    op.create_foreign_key(
        'fk_manutencoes_orcamento_do_veiculo',
        'manutencoes',
        'orcamentos',
        ['id_orcamento', 'id_veiculo'],
        ['id', 'id_veiculo'],
        deferrable=True,
        initially='IMMEDIATE',
    )
    op.create_foreign_key(
        'fk_manutencoes_id_veiculo',
        'manutencoes',
        'veiculos',
        ['id_veiculo'],
        ['id'],
        deferrable=True,
        initially='IMMEDIATE',
    )
    op.create_check_constraint(
        'ck_manutencoes_descricao_sem_orcamento',
        'manutencoes',
        '(id_orcamento IS NULL) = (descricao IS NOT NULL)',
    )
    op.create_index(
        'ix_manutencoes_id_veiculo_data', 'manutencoes', ['id_veiculo', 'data']
    )

    op.create_table(
        'manutencoes_categorias',
        sa.Column('id_manutencao', sa.Integer(), nullable=False),
        sa.Column('id_categoria', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint(
            'id_manutencao', 'id_categoria', name='pk_manutencoes_categorias'
        ),
        sa.ForeignKeyConstraint(
            ['id_manutencao'],
            ['manutencoes.id'],
            name='fk_manutencoes_categorias_id_manutencao',
            ondelete='CASCADE',
            deferrable=True,
            initially='IMMEDIATE',
        ),
        sa.ForeignKeyConstraint(
            ['id_categoria'],
            ['categorias_item.id'],
            name='fk_manutencoes_categorias_id_categoria',
            deferrable=True,
            initially='IMMEDIATE',
        ),
        comment='Categorias trocadas numa manutenção sem orçamento (troca recente)',
    )
    op.execute('SET LOCAL lock_timeout TO DEFAULT')


def downgrade() -> None:

    op.execute("SET LOCAL lock_timeout = '5s'")
    sem_orcamento = op.get_bind().scalar(
        sa.text('SELECT count(*) FROM manutencoes WHERE id_orcamento IS NULL')
    )
    if sem_orcamento:
        raise RuntimeError(
            f'Há {sem_orcamento} manutenções sem orçamento; a volta não apaga dados. '
            'Apague essas manutenções pela API antes de descer a migração.'
        )

    op.drop_table('manutencoes_categorias')
    op.drop_index('ix_manutencoes_id_veiculo_data', table_name='manutencoes')
    op.drop_constraint(
        'ck_manutencoes_descricao_sem_orcamento', 'manutencoes', type_='check'
    )
    op.drop_constraint('fk_manutencoes_id_veiculo', 'manutencoes', type_='foreignkey')
    op.drop_constraint(
        'fk_manutencoes_orcamento_do_veiculo', 'manutencoes', type_='foreignkey'
    )
    op.create_foreign_key(
        'manutencoes_id_orcamento_fkey',
        'manutencoes',
        'orcamentos',
        ['id_orcamento'],
        ['id'],
        deferrable=True,
        initially='IMMEDIATE',
    )
    op.drop_constraint('uq_orcamentos_id_id_veiculo', 'orcamentos', type_='unique')
    op.alter_column('manutencoes', 'id_orcamento', nullable=False)
    op.drop_column('manutencoes', 'descricao')
    op.drop_column('manutencoes', 'id_veiculo')
    op.execute('SET LOCAL lock_timeout TO DEFAULT')
