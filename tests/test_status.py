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


ROTAS_COM_409 = {
    ("/usuarios", "post"),
    ("/usuarios/me", "delete"),
    ("/veiculos/{id_veiculo}", "delete"),
    ("/veiculos/{id_veiculo}/orcamentos/{id_orcamento}", "patch"),
    ("/veiculos/{id_veiculo}/orcamentos/{id_orcamento}", "delete"),
    ("/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/itens/{id_item}", "patch"),
    ("/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/itens/{id_item}", "delete"),
    ("/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/itens", "post"),
    ("/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/manutencao", "post"),
}
ERRO = {"$ref": "#/components/schemas/ErroResposta"}


def rotas(client):
    for caminho, metodos in client.get("/openapi.json").json()["paths"].items():
        for metodo, operacao in metodos.items():
            yield caminho, metodo, operacao


def esquema(operacao, codigo):
    return operacao["responses"][codigo]["content"]["application/json"]["schema"]


def test_openapi_documenta_401_404_e_409(client):
    vistos = set()
    for caminho, metodo, operacao in rotas(client):
        codigos = set(operacao["responses"])
        if "security" in operacao or caminho in ("/login", "/login/renovar"):
            assert esquema(operacao, "401") == ERRO, (caminho, metodo)
        else:
            assert "401" not in codigos, (caminho, metodo)
        if "{" in caminho:
            assert esquema(operacao, "404") == ERRO, (caminho, metodo)
        else:
            assert "404" not in codigos, (caminho, metodo)
        if (caminho, metodo) in ROTAS_COM_409:
            assert esquema(operacao, "409") == ERRO, (caminho, metodo)
            vistos.add((caminho, metodo))
        else:
            assert "409" not in codigos, (caminho, metodo)
    assert vistos == ROTAS_COM_409
