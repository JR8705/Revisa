import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.database import engine
from api.models import Oficina
from apoio import (
    OFICINA_VALIDA,
    TOKENS_FORJADOS,
    cabecalho,
    id_do_token,
    oficina_sem_dono,
    tokens_forjados,
)

NULO = "A\x00B"


def oficinas_no_banco(headers):
    with Session(engine) as s:
        return s.scalar(
            select(func.count())
            .select_from(Oficina)
            .where(Oficina.id_usuario == id_do_token(headers))
        )


def dono_no_banco(id_oficina):
    with Session(engine) as s:
        return s.get(Oficina, id_oficina).id_usuario


def nomes(client, headers):
    r = client.get("/oficinas", headers=headers)
    assert r.status_code == 200, r.text
    return [o["nome"] for o in r.json()]


@pytest.fixture
def dois(fabrica):
    return fabrica.usuario(), fabrica.usuario()


def test_criar_grava_o_dono_do_token(fabrica, dois):
    a, b = dois
    assert dono_no_banco(fabrica.oficina(a)) == id_do_token(a)
    assert dono_no_banco(fabrica.oficina(b)) == id_do_token(b)


def test_resposta_so_com_os_campos_publicos(fabrica, dois):
    r = fabrica.criar_oficina(dois[0], OFICINA_VALIDA)
    assert r.status_code == 201
    assert set(r.json()) == {"id", "nome", "cidade", "telefone"}
    assert {k: r.json()[k] for k in OFICINA_VALIDA} == OFICINA_VALIDA


def test_so_o_nome_e_obrigatorio_e_espacos_sao_aparados(fabrica, dois):
    r = fabrica.criar_oficina(dois[0], {"nome": "  Oficina X  "})
    assert r.status_code == 201
    assert (r.json()["nome"], r.json()["cidade"], r.json()["telefone"]) == (
        "Oficina X",
        None,
        None,
    )


@pytest.mark.parametrize(
    "mudancas",
    [
        {"id": 999},
        {"id_usuario": 1},
        {"criado_em": "2001-01-01T00:00:00"},
        {"nome": ""},
        {"nome": "   "},
        {"nome": "a"},
        {"nome": "a" * 121},
        {"nome": NULO},
        {"nome": None},
        {"cidade": "a" * 81},
        {"cidade": NULO},
        {"telefone": "abc12345"},
        {"telefone": "1234"},
        {"telefone": "1" * 21},
        {"telefone": "<script>1</script>"},
    ],
    ids=lambda m: ",".join(f"{k}={str(v)[:10]!r}" for k, v in m.items()),
)
def test_corpo_invalido_422(fabrica, dois, mudancas):
    a = dois[0]
    r = fabrica.criar_oficina(a, {**OFICINA_VALIDA, **mudancas})
    assert r.status_code == 422
    assert oficinas_no_banco(a) == 0


def test_lista_so_as_do_dono_em_ordem_alfabetica(client, fabrica, dois):
    a, b = dois
    for nome in ("Oficina Zeta", "auto Center", "Ábaco Motores"):
        fabrica.oficina(a, nome=nome)
    fabrica.oficina(b, nome="Oficina do B")
    assert nomes(client, a) == ["Ábaco Motores", "auto Center", "Oficina Zeta"]
    assert nomes(client, b) == ["Oficina do B"]


def test_usuario_novo_lista_vazia(client, dois):
    assert nomes(client, dois[0]) == []


def test_oficina_sem_dono_fica_fora_da_lista(client, fabrica, dois):
    a = dois[0]
    fabrica.oficina(a)
    with oficina_sem_dono() as id_sem_dono:
        ids = [o["id"] for o in client.get("/oficinas", headers=a).json()]
    assert id_sem_dono not in ids
    assert len(ids) == 1


@pytest.mark.parametrize("nome", TOKENS_FORJADOS)
def test_token_forjado_401(client, fabrica, dois, nome):
    a = dois[0]
    fabrica.oficina(a)
    valor = tokens_forjados(a)[nome]
    r = fabrica.criar_oficina(cabecalho(valor), OFICINA_VALIDA)
    assert r.status_code == 401
    assert client.get("/oficinas", headers=cabecalho(valor)).status_code == 401
    assert oficinas_no_banco(a) == 1
