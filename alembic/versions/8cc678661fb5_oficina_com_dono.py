"""oficina com dono

Revision ID: 8cc678661fb5
Revises: 8328f58c2cce
Create Date: 2026-12-16 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = '8cc678661fb5'
down_revision: Union[str, Sequence[str], None] = '8328f58c2cce'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.add_column('oficinas', sa.Column('id_usuario', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_oficinas_id_usuario',
        'oficinas',
        'usuarios',
        ['id_usuario'],
        ['id'],
        deferrable=True,
        initially='IMMEDIATE',
    )
    op.create_index('ix_oficinas_id_usuario', 'oficinas', ['id_usuario'])


def downgrade() -> None:

    op.drop_index('ix_oficinas_id_usuario', table_name='oficinas')
    op.drop_constraint('fk_oficinas_id_usuario', 'oficinas', type_='foreignkey')
    op.drop_column('oficinas', 'id_usuario')
