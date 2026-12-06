import importlib.util
import re
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.config import CATEGORIAS_SEM_COMPARACAO
from api.database import engine
from api.enums import GrupoItemEnum
from api.models import CategoriaItem, PrecoReferencia

CAMPOS = {"id", "nome", "grupo", "intervalo_km", "intervalo_meses"}
RAIZ = Path(__file__).resolve().parent.parent
MIGRACAO = RAIZ / "alembic" / "versions" / "8328f58c2cce_categorias_de_servico.py"


def categorias_de_servico():
    spec = importlib.util.spec_from_file_location("migracao_servico", MIGRACAO)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.CATEGORIAS_SERVICO


def test_categorias_de_servico_no_banco_iguais_a_migracao():
    esperadas = categorias_de_servico()
    ids = [id_categoria for id_categoria, _ in esperadas]
    with Session(engine) as s:
        linhas = s.execute(
            select(
                CategoriaItem.id,
                CategoriaItem.nome,
                CategoriaItem.grupo,
                CategoriaItem.intervalo_km,
                CategoriaItem.intervalo_meses,
            )
            .where(CategoriaItem.id.in_(ids))
            .order_by(CategoriaItem.id)
        ).all()
        faixas = s.scalar(
            select(func.count())
            .select_from(PrecoReferencia)
            .where(PrecoReferencia.id_categoria.in_(ids))
        )
    assert [(linha.id, linha.nome) for linha in linhas] == esperadas
    for linha in linhas:
        assert linha.grupo == GrupoItemEnum.SERVICOS
        assert linha.intervalo_km is None
        assert linha.intervalo_meses is None
    assert faixas == 0


def test_categorias_de_servico_iguais_no_seed():
    seed = (RAIZ / "database" / "seed.sql").read_text(encoding="utf-8")
    for id_categoria, nome in categorias_de_servico():
        nome_sql = re.escape(nome.replace("'", "''"))
        linha = rf"\({id_categoria}, '{nome_sql}',\s+'SERVICOS', NULL, NULL\)"
        assert re.search(linha, seed)


def test_categorias_de_servico_entram_na_comparacao():
    for id_categoria, _ in categorias_de_servico():
        assert id_categoria not in CATEGORIAS_SEM_COMPARACAO


def test_sequencia_do_seed_nao_colide_com_as_fixas():
    maior = max(id_categoria for id_categoria, _ in categorias_de_servico())
    with Session(engine) as s:
        nova = CategoriaItem(nome="pytest sequencia", grupo=GrupoItemEnum.SERVICOS)
        s.add(nova)
        s.flush()
        assert nova.id > maior
        s.rollback()


def test_categorias_publico_e_sem_token(client):
    resposta = client.get("/categorias")
    assert resposta.status_code == 200
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(CategoriaItem))
    assert len(resposta.json()) == total > 0


def test_categorias_so_devolve_campos_da_lista_branca(client):
    for item in client.get("/categorias").json():
        assert set(item) == CAMPOS


def test_categorias_em_ordem_alfabetica_com_acentos(client):
    nomes = [item["nome"] for item in client.get("/categorias").json()]
    assert nomes.index("Lâmpada") < nomes.index("Lona de freio traseira")
    assert nomes.index("Mão de obra") < nomes.index("Material de consumo/diversos")
    assert nomes.index("Óleo de câmbio") < nomes.index("Pastilha de freio")


def test_categorias_aceita_so_get(client):
    for metodo in ("post", "put", "patch", "delete"):
        assert getattr(client, metodo)("/categorias").status_code == 405


def test_cors_libera_get_de_qualquer_origem(client):
    resposta = client.get("/categorias", headers={"Origin": "https://snack.expo.dev"})
    assert resposta.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in resposta.headers


def test_cors_nao_libera_cabecalho_authorization(client):
    resposta = client.options(
        "/veiculos/1",
        headers={
            "Origin": "https://snack.expo.dev",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert resposta.status_code == 400
    assert (
        "authorization"
        not in resposta.headers.get("access-control-allow-headers", "").lower()
    )


def test_cors_nao_libera_patch_nem_delete(client):
    for metodo in ("PATCH", "DELETE", "PUT"):
        resposta = client.options(
            "/veiculos/1",
            headers={
                "Origin": "https://snack.expo.dev",
                "Access-Control-Request-Method": metodo,
            },
        )
        assert resposta.status_code == 400


def test_cors_libera_post_json_no_login_e_no_cadastro(client):
    for rota in ("/login", "/usuarios"):
        resposta = client.options(
            rota,
            headers={
                "Origin": "https://snack.expo.dev",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert resposta.status_code == 200
        assert (
            "content-type" in resposta.headers["access-control-allow-headers"].lower()
        )
        assert "access-control-allow-credentials" not in resposta.headers


def test_cors_expoe_retry_after(client):
    resposta = client.get("/categorias", headers={"Origin": "https://snack.expo.dev"})
    assert resposta.headers["access-control-expose-headers"] == "Retry-After"


def test_cors_vale_tambem_nas_respostas_de_erro_do_login(client):
    resposta = client.post(
        "/login",
        json={"email": "ninguem@exemplo.com", "senha": "senha-errada-123"},
        headers={"Origin": "https://snack.expo.dev"},
    )
    assert resposta.status_code == 401
    assert resposta.headers["access-control-allow-origin"] == "*"
