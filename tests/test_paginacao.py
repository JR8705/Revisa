from datetime import date, timedelta

import pytest

from apoio import APROVAR

HOJE = date.today()
TOTAL = 5
PAGINA_PADRAO = 50
PAGINA_MAXIMA = 100
DESLOCAMENTO_MAXIMO = 10_000


def criar_veiculos(client, fabrica, dono, intruso):
    for _ in range(TOTAL):
        fabrica.veiculo(dono)
        fabrica.veiculo(intruso)
    return "/veiculos"


def criar_oficinas(client, fabrica, dono, intruso):
    for nome in ("Zeta", "ábaco", "Beta", "Ômega", "alfa"):
        fabrica.oficina(dono, nome=f"{nome} Motores")
        fabrica.oficina(intruso, nome=f"{nome} Motores")
    return "/oficinas"


def criar_orcamentos(client, fabrica, dono, intruso):
    id_veiculo = fabrica.veiculo(dono)
    fabrica.orcamento(intruso, fabrica.veiculo(intruso))
    for dias in (3, 1, 4, 1, 2):
        data = (HOJE - timedelta(days=dias)).isoformat()
        id_orcamento = fabrica.orcamento(dono, id_veiculo, data_emissao=data)
        for _ in range(dias):
            r = fabrica.item(dono, id_veiculo, id_orcamento)
            assert r.status_code == 201, r.text
    return f"/veiculos/{id_veiculo}/orcamentos"


def criar_manutencoes(client, fabrica, dono, intruso):
    id_veiculo = fabrica.veiculo(dono)
    emissao = (HOJE - timedelta(days=30)).isoformat()
    for dias in (3, 1, 4, 1, 2):
        id_orcamento = fabrica.orcamento(dono, id_veiculo, data_emissao=emissao)
        url = f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}"
        r = client.patch(url, json=APROVAR, headers=dono)
        assert r.status_code == 200, r.text
        corpo = {
            "data": (HOJE - timedelta(days=dias)).isoformat(),
            "km": 31500,
            "tipo": "PREVENTIVA",
        }
        r = client.post(f"{url}/manutencao", json=corpo, headers=dono)
        assert r.status_code == 201, r.text
    return f"/veiculos/{id_veiculo}/manutencoes"


LISTAS = {
    "veiculos": criar_veiculos,
    "oficinas": criar_oficinas,
    "orcamentos": criar_orcamentos,
    "manutencoes": criar_manutencoes,
}


@pytest.fixture(params=LISTAS, ids=list(LISTAS))
def lista(request, client, fabrica):
    dono = fabrica.usuario()
    intruso = fabrica.usuario()
    url = LISTAS[request.param](client, fabrica, dono, intruso)
    return {"url": url, "dono": dono}


def pedir(client, lista, **parametros):
    return client.get(lista["url"], params=parametros, headers=lista["dono"])


def test_paginas_juntas_dao_a_lista_completa(client, lista):
    completa = pedir(client, lista, limite=PAGINA_MAXIMA).json()
    assert len(completa) == TOTAL
    paginas = [pedir(client, lista, limite=2, deslocamento=d) for d in (0, 2, 4)]
    assert [r.status_code for r in paginas] == [200, 200, 200]
    assert [len(r.json()) for r in paginas] == [2, 2, 1]
    assert [linha for r in paginas for linha in r.json()] == completa


def test_sem_parametros_devolve_a_lista_inteira_ate_o_padrao(client, lista):
    assert pedir(client, lista).json() == pedir(client, lista, limite=100).json()


def test_depois_do_fim_lista_vazia(client, lista):
    r = pedir(client, lista, deslocamento=TOTAL)
    assert (r.status_code, r.json()) == (200, [])


def test_limites_extremos_aceitos(client, lista):
    assert len(pedir(client, lista, limite=1).json()) == 1
    r = pedir(client, lista, limite=PAGINA_MAXIMA, deslocamento=DESLOCAMENTO_MAXIMO)
    assert (r.status_code, r.json()) == (200, [])


@pytest.mark.parametrize("nome", ["veiculos", "oficinas"])
def test_paginas_nao_trazem_dados_de_outro_usuario(client, fabrica, nome):
    dono, intruso = fabrica.usuario(), fabrica.usuario()
    url = LISTAS[nome](client, fabrica, dono, intruso)
    do_intruso = {
        linha["id"]
        for linha in client.get(url, params={"limite": 100}, headers=intruso).json()
    }
    assert len(do_intruso) == TOTAL
    for deslocamento in range(TOTAL):
        pagina = client.get(
            url, params={"limite": 1, "deslocamento": deslocamento}, headers=dono
        ).json()
        assert len(pagina) == 1
        assert not {linha["id"] for linha in pagina} & do_intruso


def test_total_do_orcamento_igual_ao_do_detalhe(client, fabrica):
    dono = fabrica.usuario()
    url = criar_orcamentos(client, fabrica, dono, fabrica.usuario())
    for deslocamento in range(TOTAL):
        (resumo,) = client.get(
            url, params={"limite": 1, "deslocamento": deslocamento}, headers=dono
        ).json()
        detalhe = client.get(f"{url}/{resumo['id']}", headers=dono).json()
        assert resumo["total"] == detalhe["total"] != "0.00"


def test_oficinas_de_mesmo_nome_desempatam_pelo_id(client, fabrica):
    dono = fabrica.usuario()
    ids = [fabrica.oficina(dono, nome="Mesma Oficina") for _ in range(TOTAL)]
    paginas = [
        client.get(
            "/oficinas", params={"limite": 2, "deslocamento": d}, headers=dono
        ).json()
        for d in (0, 2, 4)
    ]
    assert [o["id"] for pagina in paginas for o in pagina] == ids


def test_parametro_repetido_vale_o_ultimo_e_nao_passa_do_teto(client, lista):
    url = lista["url"]
    r = client.get(f"{url}?limite=500&limite=1", headers=lista["dono"])
    assert (r.status_code, len(r.json())) == (200, 1)
    r = client.get(f"{url}?limite=1&limite=500", headers=lista["dono"])
    assert r.status_code == 422


@pytest.mark.parametrize("rota", ["veiculos", "oficinas"])
def test_padrao_de_50(client, fabrica, rota):
    dono = fabrica.usuario()
    for _ in range(PAGINA_PADRAO + 1):
        if rota == "veiculos":
            fabrica.veiculo(dono)
        else:
            fabrica.oficina(dono)
    assert len(client.get(f"/{rota}", headers=dono).json()) == PAGINA_PADRAO
    resto = client.get(
        f"/{rota}", params={"deslocamento": PAGINA_PADRAO}, headers=dono
    ).json()
    assert len(resto) == 1


INVALIDOS = [
    {"limite": 0},
    {"limite": -1},
    {"limite": PAGINA_MAXIMA + 1},
    {"limite": 2**31},
    {"limite": 10**30},
    {"limite": "abc"},
    {"limite": "1.5"},
    {"limite": ""},
    {"limite": "Infinity"},
    {"limite": "1\x00"},
    {"limite": "true"},
    {"deslocamento": -1},
    {"deslocamento": DESLOCAMENTO_MAXIMO + 1},
    {"deslocamento": "x"},
    {"deslocamento": "1.5"},
    {"deslocamento": "Infinity"},
]


@pytest.mark.parametrize("nome", list(LISTAS))
@pytest.mark.parametrize(
    "parametros", INVALIDOS, ids=lambda p: ",".join(f"{k}={v!r}" for k, v in p.items())
)
def test_parametros_invalidos_422(client, fabrica, nome, parametros):
    dono = fabrica.usuario()
    id_veiculo = fabrica.veiculo(dono)
    url = {
        "veiculos": "/veiculos",
        "oficinas": "/oficinas",
        "orcamentos": f"/veiculos/{id_veiculo}/orcamentos",
        "manutencoes": f"/veiculos/{id_veiculo}/manutencoes",
    }[nome]
    r = client.get(url, params=parametros, headers=dono)
    assert r.status_code == 422
    assert "input" not in str(r.json())
