import re
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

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
