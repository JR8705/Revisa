import re
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from api.database import engine

RAIZ = Path(__file__).resolve().parent.parent


def test_schema_sql_registra_a_ultima_migracao():
    schema = (RAIZ / "database" / "schema.sql").read_text(encoding="utf-8")
    versoes = re.findall(
        r"^INSERT INTO \"alembic_version\" \(\"version_num\"\) VALUES \('([^']+)'\);",
        schema,
        re.MULTILINE,
    )
    ultima = ScriptDirectory.from_config(Config(RAIZ / "alembic.ini")).get_heads()
    assert versoes == ultima


def test_banco_e_migracao_usam_os_mesmos_nomes_na_oficina():
    migracao = (
        RAIZ / "alembic" / "versions" / "8cc678661fb5_oficina_com_dono.py"
    ).read_text(encoding="utf-8")
    for nome in ("fk_oficinas_id_usuario", "ix_oficinas_id_usuario"):
        assert migracao.count(f"'{nome}'") == 2, nome
    with engine.connect() as conexao:
        fks = conexao.scalars(
            text(
                "SELECT conname FROM pg_constraint "
                "WHERE conrelid = 'oficinas'::regclass AND contype = 'f'"
            )
        ).all()
        indices = conexao.scalars(
            text("SELECT indexname FROM pg_indexes WHERE tablename = 'oficinas'")
        ).all()
    assert fks == ["fk_oficinas_id_usuario"]
    assert "ix_oficinas_id_usuario" in indices
