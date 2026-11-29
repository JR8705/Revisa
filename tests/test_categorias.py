from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.database import engine
from api.models import CategoriaItem

CAMPOS = {"id", "nome", "grupo", "intervalo_km", "intervalo_meses"}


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


def test_cors_nao_libera_metodos_que_escrevem(client):
    resposta = client.options(
        "/veiculos",
        headers={
            "Origin": "https://snack.expo.dev",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert resposta.status_code == 400
