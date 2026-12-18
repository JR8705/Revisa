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


def test_tabela_alertas_e_seus_tipos_nao_existem():
    with engine.connect() as conexao:
        tabela = conexao.scalar(text("SELECT to_regclass('alertas')"))
        tipos = conexao.scalars(
            text(
                "SELECT typname FROM pg_type "
                "WHERE typname IN ('tipo_alerta', 'severidade_alerta')"
            )
        ).all()
    assert tabela is None
    assert tipos == []


def test_migracao_dos_alertas_recria_os_nomes_do_banco_antigo():
    migracao = (
        RAIZ / "alembic" / "versions" / "b7e3c1d9a5f2_remove_tabela_alertas.py"
    ).read_text(encoding="utf-8")
    nomes = (
        "alertas_pkey",
        "alertas_id_orcamento_fkey",
        "alertas_id_item_fkey",
        "alertas_id_orcamento_idx",
        "tipo_alerta",
        "severidade_alerta",
    )
    for nome in nomes:
        assert f"'{nome}'" in migracao, nome


def test_sessoes_com_nomes_da_migracao_e_cascata():
    migracao = (
        RAIZ / "alembic" / "versions" / "434945a6f06e_sessoes_e_tokens_de_renovacao.py"
    ).read_text(encoding="utf-8")
    nomes = (
        "fk_sessoes_id_usuario",
        "fk_tokens_renovacao_id_sessao",
        "ck_sessoes_prazos",
        "uq_tokens_renovacao_hash",
        "ix_sessoes_id_usuario",
        "ix_tokens_renovacao_id_sessao",
    )
    for nome in nomes:
        assert f"'{nome}'" in migracao, nome
    with engine.connect() as conexao:
        restricoes = dict(
            conexao.execute(
                text(
                    "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conrelid IN ('sessoes'::regclass, 'tokens_renovacao'::regclass) "
                    "AND contype IN ('f', 'c', 'u')"
                )
            ).all()
        )
        indices = conexao.scalars(
            text(
                "SELECT indexname FROM pg_indexes "
                "WHERE tablename IN ('sessoes', 'tokens_renovacao')"
            )
        ).all()
    assert set(restricoes) == set(nomes[:4])
    for nome in nomes[:2]:
        assert "ON DELETE CASCADE" in restricoes[nome], nome
        assert "DEFERRABLE" in restricoes[nome], nome
    assert set(nomes[4:]) <= set(indices)


def test_manutencao_sem_orcamento_com_nomes_da_migracao():
    migracao = (
        RAIZ / "alembic" / "versions" / "c41f8a2d6e09_manutencao_sem_orcamento.py"
    ).read_text(encoding="utf-8")
    nomes = (
        "fk_manutencoes_orcamento_do_veiculo",
        "fk_manutencoes_id_veiculo",
        "ck_manutencoes_descricao_sem_orcamento",
        "uq_orcamentos_id_id_veiculo",
        "fk_manutencoes_categorias_id_manutencao",
        "fk_manutencoes_categorias_id_categoria",
        "pk_manutencoes_categorias",
        "ix_manutencoes_id_veiculo_data",
        "manutencoes_id_orcamento_fkey",
    )
    for nome in nomes:
        assert f"'{nome}'" in migracao, nome
    with engine.connect() as conexao:
        restricoes = dict(
            conexao.execute(
                text(
                    "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conrelid IN ('manutencoes'::regclass, "
                    "'manutencoes_categorias'::regclass, 'orcamentos'::regclass) "
                    "AND contype IN ('f', 'c', 'u', 'p')"
                )
            ).all()
        )
        indices = conexao.scalars(
            text("SELECT indexname FROM pg_indexes WHERE tablename = 'manutencoes'")
        ).all()
    assert set(nomes[:7]) <= set(restricoes)
    assert "manutencoes_id_orcamento_fkey" not in restricoes
    assert restricoes["fk_manutencoes_orcamento_do_veiculo"].startswith(
        "FOREIGN KEY (id_orcamento, id_veiculo) REFERENCES orcamentos(id, id_veiculo)"
    )
    assert "ON DELETE CASCADE" in restricoes["fk_manutencoes_categorias_id_manutencao"]
    for nome in nomes[:2] + nomes[4:6]:
        assert "DEFERRABLE" in restricoes[nome], nome
    assert "ix_manutencoes_id_veiculo_data" in indices
