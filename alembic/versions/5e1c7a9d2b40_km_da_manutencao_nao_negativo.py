"""km da manutencao nao negativo

Revision ID: 5e1c7a9d2b40
Revises: 33cb4c40f5a3
Create Date: 2026-12-04 20:40:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = '5e1c7a9d2b40'
down_revision: Union[str, Sequence[str], None] = '33cb4c40f5a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_check_constraint('ck_manutencoes_km', 'manutencoes', 'km >= 0')


def downgrade() -> None:

    op.drop_constraint('ck_manutencoes_km', 'manutencoes', type_='check')
