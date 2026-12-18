import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from api.database import engine
from api.models import Oficina, Orcamento, Veiculo

EMAILS_SEED = [
    "carlos.mendes@email.com",
    "ana.ribeiro@email.com",
    "marcos.teixeira@email.com",
]
DONO_DO_VEICULO_1 = "carlos.mendes@email.com"


def test_so_o_dono_enxerga_o_veiculo_1(client, login_seed):
    donos = [
        email
        for email in EMAILS_SEED
        if client.get("/veiculos/1", headers=login_seed(email)).status_code == 200
    ]
    assert donos == [DONO_DO_VEICULO_1]


def test_orcamento_3_do_seed(client, login_seed):
    r = client.get("/veiculos/1/orcamentos/3", headers=login_seed(DONO_DO_VEICULO_1))
    assert r.status_code == 200
    dados = r.json()
    assert dados["status"] == "RECUSADO"
    assert len(dados["itens"]) == 6
    assert dados["total"] == "2146.00"


def test_dono_nao_apaga_veiculo_com_orcamentos(client, login_seed):
    headers = login_seed(DONO_DO_VEICULO_1)
    assert client.delete("/veiculos/1", headers=headers).status_code == 409
    assert client.get("/veiculos/1", headers=headers).status_code == 200


@pytest.mark.parametrize("email", [e for e in EMAILS_SEED if e != DONO_DO_VEICULO_1])
def test_outros_nao_apagam_veiculo_1(client, login_seed, email):
    assert client.delete("/veiculos/1", headers=login_seed(email)).status_code == 404
    dono = login_seed(DONO_DO_VEICULO_1)
    assert client.get("/veiculos/1", headers=dono).status_code == 200


def test_manutencoes_do_veiculo_1(client, login_seed):
    r = client.get("/veiculos/1/manutencoes", headers=login_seed(DONO_DO_VEICULO_1))
    assert r.status_code == 200
    assert r.json() == [
        {
            "id": 1,
            "id_veiculo": 1,
            "id_orcamento": 1,
            "data": "2025-11-10",
            "km": 90000,
            "tipo": "PREVENTIVA",
            "status": "CONCLUIDA",
            "descricao": None,
            "categorias": [],
        }
    ]


def test_orcamento_1_ja_tem_manutencao(client, login_seed):
    corpo = {"data": "2025-11-11", "km": 90100, "tipo": "CORRETIVA"}
    headers = login_seed(DONO_DO_VEICULO_1)
    r = client.post("/veiculos/1/orcamentos/1/manutencao", json=corpo, headers=headers)
    assert r.status_code == 409
    assert len(client.get("/veiculos/1/manutencoes", headers=headers).json()) == 1


@pytest.mark.parametrize("email", [e for e in EMAILS_SEED if e != DONO_DO_VEICULO_1])
def test_outros_nao_listam_manutencoes_do_veiculo_1(client, login_seed, email):
    r = client.get("/veiculos/1/manutencoes", headers=login_seed(email))
    assert r.status_code == 404


def test_cada_usuario_do_seed_tem_as_proprias_oficinas(client, login_seed):
    listas = [
        client.get("/oficinas", headers=login_seed(email)).json()
        for email in EMAILS_SEED
    ]
    ids = [{o["id"] for o in lista} for lista in listas]
    assert [len(i) for i in ids] == [5, 5, 5]
    assert not (ids[0] & ids[1] or ids[0] & ids[2] or ids[1] & ids[2])
    assert [o["nome"] for o in listas[0]] == [o["nome"] for o in listas[1]]


def test_orcamentos_do_seed_usam_oficina_do_dono_do_veiculo():
    with Session(engine) as s:
        misturados = s.scalar(
            select(func.count())
            .select_from(Orcamento)
            .join(Veiculo, Orcamento.id_veiculo == Veiculo.id)
            .join(Oficina, Orcamento.id_oficina == Oficina.id)
            .where(Oficina.id_usuario.is_distinct_from(Veiculo.id_usuario))
        )
    assert misturados == 0


def test_dono_nao_usa_oficina_de_outro_usuario_do_seed(client, login_seed):
    oficina_da_ana = client.get(
        "/oficinas", headers=login_seed("ana.ribeiro@email.com")
    ).json()[0]["id"]
    corpo = {"id_oficina": oficina_da_ana, "data_emissao": "2026-10-01", "km": 99000}
    headers = login_seed(DONO_DO_VEICULO_1)
    r = client.post("/veiculos/1/orcamentos", json=corpo, headers=headers)
    if r.status_code == 201:
        with Session(engine) as s:
            s.execute(delete(Orcamento).where(Orcamento.id == r.json()["id"]))
            s.commit()
    assert r.status_code == 422
