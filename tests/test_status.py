from api.config import NOME_API, VERSAO_API


def test_raiz_devolve_nome_e_versao(client):
    resposta = client.get("/")
    assert resposta.status_code == 200
    assert resposta.json() == {"nome": NOME_API, "versao": VERSAO_API}


def test_raiz_nao_exige_token(client):
    resposta = client.get("/", headers={"Authorization": "Bearer invalido"})
    assert resposta.status_code == 200


def test_openapi_usa_nome_e_versao(client):
    info = client.get("/openapi.json").json()["info"]
    assert info["title"] == NOME_API
    assert info["version"] == VERSAO_API
