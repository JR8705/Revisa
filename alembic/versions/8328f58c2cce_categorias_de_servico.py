"""categorias de servico

Revision ID: 8328f58c2cce
Revises: 5e1c7a9d2b40
Create Date: 2026-12-06 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = '8328f58c2cce'
down_revision: Union[str, Sequence[str], None] = '5e1c7a9d2b40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CATEGORIAS_SERVICO = [
    (31, 'Serviço: troca de óleo e filtros'),
    (32, 'Serviço: revisão periódica'),
    (33, 'Serviço: freios'),
    (34, "Serviço: correia dentada e bomba d'água"),
    (35, 'Serviço: embreagem'),
    (36, 'Serviço: suspensão'),
    (37, 'Serviço: injeção eletrônica'),
    (38, 'Serviço: ignição'),
    (39, 'Serviço: arrefecimento'),
    (40, 'Serviço: elétrica'),
]

ACERTAR_SEQUENCIA = sa.text(
    "SELECT setval(pg_get_serial_sequence('categorias_item', 'id'), "
    "(SELECT MAX(id) FROM categorias_item))"
)


def upgrade() -> None:

    conexao = op.get_bind()
    for id_categoria, nome in CATEGORIAS_SERVICO:
        conexao.execute(
            sa.text(
                "INSERT INTO categorias_item (id, nome, grupo) "
                "VALUES (:id, :nome, 'SERVICOS')"
            ),
            {'id': id_categoria, 'nome': nome},
        )
    conexao.execute(ACERTAR_SEQUENCIA)


def downgrade() -> None:

    conexao = op.get_bind()
    conexao.execute(
        sa.text("DELETE FROM categorias_item WHERE id = ANY(:ids)"),
        {'ids': [id_categoria for id_categoria, _ in CATEGORIAS_SERVICO]},
    )
    conexao.execute(ACERTAR_SEQUENCIA)
