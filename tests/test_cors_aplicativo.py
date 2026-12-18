import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.config
from api.config import ler_origens_cors
from api.main import CorsPorOrigem

DO_APP = "http://localhost:8081"
FORA_DA_LISTA = [
    "https://snack.expo.dev",
    "http://localhost:8082",
    "https://localhost:8081",
    "http://localhost:8081.atacante.example",
    "http://127.0.0.1:8081",
    "null",
]


def preflight(
    client, origem, metodo="GET", cabecalhos="authorization", rota="/usuarios/me"
):
    return client.options(
        rota,
        headers={
            "Origin": origem,
            "Access-Control-Request-Method": metodo,
            "Access-Control-Request-Headers": cabecalhos,
        },
    )


def libera_authorization(resposta):
    return (
        "authorization"
        in resposta.headers.get("access-control-allow-headers", "").lower()
    )


@pytest.mark.parametrize("metodo", ["GET", "POST", "PATCH", "DELETE"])
def test_origem_da_lista_pode_mandar_authorization(client, metodo):
    resposta = preflight(client, DO_APP, metodo, "authorization, content-type")
    assert resposta.status_code == 200
    assert resposta.headers["access-control-allow-origin"] == DO_APP
    assert libera_authorization(resposta)
    assert metodo in resposta.headers["access-control-allow-methods"]
    assert "access-control-allow-credentials" not in resposta.headers
    assert "origin" in resposta.headers.get("vary", "").lower()


def test_origem_da_lista_le_resposta_com_token(client, fabrica):
    headers = fabrica.usuario()
    resposta = client.get("/usuarios/me", headers={**headers, "Origin": DO_APP})
    assert resposta.status_code == 200
    assert resposta.headers["access-control-allow-origin"] == DO_APP
    assert resposta.headers["access-control-expose-headers"] == "Retry-After"
    assert "access-control-allow-credentials" not in resposta.headers


def test_origem_da_lista_le_as_respostas_de_erro(client, fabrica):
    headers = fabrica.usuario()
    respostas = [
        client.post(
            "/login",
            json={"email": "ninguem@exemplo.com", "senha": "senha-errada-123"},
            headers={"Origin": DO_APP},
        ),
        client.get("/veiculos/2147483647", headers={**headers, "Origin": DO_APP}),
        client.get(
            "/usuarios/me", headers={"Authorization": "Bearer x", "Origin": DO_APP}
        ),
    ]
    assert [r.status_code for r in respostas] == [401, 404, 401]
    for resposta in respostas:
        assert resposta.headers["access-control-allow-origin"] == DO_APP
        assert resposta.headers["access-control-expose-headers"] == "Retry-After"
        assert "access-control-allow-credentials" not in resposta.headers


@pytest.mark.parametrize("origem", FORA_DA_LISTA)
def test_origem_fora_da_lista_nao_manda_authorization(client, origem):
    resposta = preflight(client, origem)
    assert resposta.status_code == 400
    assert not libera_authorization(resposta)
    assert resposta.headers.get("access-control-allow-origin") != origem


@pytest.mark.parametrize("origem", FORA_DA_LISTA)
@pytest.mark.parametrize("metodo", ["PATCH", "DELETE"])
def test_origem_fora_da_lista_nao_usa_patch_nem_delete(client, origem, metodo):
    resposta = preflight(client, origem, metodo, "content-type")
    assert resposta.status_code == 400
    assert metodo not in resposta.headers.get("access-control-allow-methods", "")


@pytest.mark.parametrize("origem", FORA_DA_LISTA)
def test_origem_fora_da_lista_continua_com_o_cors_publico(client, origem):
    resposta = client.get("/categorias", headers={"Origin": origem})
    assert resposta.status_code == 200
    assert resposta.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in resposta.headers


def test_lista_vazia_bloqueia_authorization_para_todos():
    interno = FastAPI()

    @interno.get("/rota")
    def rota():
        return {}

    client = TestClient(CorsPorOrigem(interno, origens=()))
    resposta = preflight(client, DO_APP, rota="/rota")
    assert resposta.status_code == 400
    assert not libera_authorization(resposta)
    resposta = client.get("/rota", headers={"Origin": DO_APP})
    assert resposta.headers["access-control-allow-origin"] == "*"


def test_variavel_vazia_da_lista_vazia():
    assert ler_origens_cors("") == ()
    assert ler_origens_cors(" , ") == ()


def test_variavel_com_varias_origens():
    assert ler_origens_cors(" http://localhost:8081 , https://app.exemplo.com.br ") == (
        "http://localhost:8081",
        "https://app.exemplo.com.br",
    )


@pytest.mark.parametrize(
    "valor",
    [
        "*",
        "http://localhost:8081/",
        "http://localhost:8081/app",
        "localhost:8081",
        "null",
        "http://*.exemplo.com",
        "javascript:alert(1)",
        "http://LOCALHOST:8081",
        "ftp://localhost:8081",
        "http://localhost:8081,*",
        "http://usuario@localhost:8081",
    ],
)
def test_variavel_com_origem_invalida_para_a_api(valor):
    with pytest.raises(RuntimeError, match="CORS_ORIGENS"):
        ler_origens_cors(valor)


def test_sem_a_variavel_a_lista_fica_vazia(monkeypatch):
    with monkeypatch.context() as m:
        m.delenv("CORS_ORIGENS")
        m.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
        assert importlib.reload(api.config).CORS_ORIGENS == ()
    assert importlib.reload(api.config).CORS_ORIGENS == (DO_APP,)
