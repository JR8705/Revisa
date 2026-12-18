import threading
from datetime import date, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.database import engine
from api.models import Manutencao, ManutencaoCategoria
from apoio import (
    APROVAR,
    TOKENS_FORJADOS,
    apagar_usuario,
    cabecalho,
    esperar_bloqueio,
    tokens_forjados,
)

HOJE = date.today()
INEXISTENTE = 2147483647
OLEO_CATEGORIA = 2
PASTILHA_CATEGORIA = 10
CORPO = {
    "data": (HOJE - timedelta(days=30)).isoformat(),
    "km": 30000,
    "tipo": "PREVENTIVA",
    "descricao": "Troca de óleo e pastilhas",
    "categorias": [PASTILHA_CATEGORIA, OLEO_CATEGORIA],
}
CAMPOS_RESPOSTA = {
    "id",
    "id_veiculo",
    "id_orcamento",
    "data",
    "km",
    "tipo",
    "status",
    "descricao",
    "categorias",
}
OLEO = {
    "id_categoria": OLEO_CATEGORIA,
    "descricao": "Óleo sintético (litro)",
    "tipo": "PECA",
    "quantidade": "4.00",
    "valor_unitario": "60.00",
}
MSG_VEICULO = "Veículo não encontrado."
MSG_MANUTENCAO = "Manutenção não encontrada."
MSG_VEICULO_EM_USO = (
    "Veículo possui orçamentos ou manutenções vinculados. "
    "Não é possível apagar o veículo."
)


def url_lista(id_veiculo):
    return f"/veiculos/{id_veiculo}/manutencoes"


def url_manutencao(id_veiculo, id_manutencao):
    return f"/veiculos/{id_veiculo}/manutencoes/{id_manutencao}"


def manutencao_no_banco(id_manutencao):
    with Session(engine) as s:
        m = s.get(Manutencao, id_manutencao)
        if m is None:
            return None
        categorias = s.scalars(
            select(ManutencaoCategoria.id_categoria)
            .where(ManutencaoCategoria.id_manutencao == id_manutencao)
            .order_by(ManutencaoCategoria.id_categoria)
        ).all()
        return {
            "id_veiculo": m.id_veiculo,
            "id_orcamento": m.id_orcamento,
            "data": m.data,
            "km": m.km,
            "tipo": m.tipo.value,
            "descricao": m.descricao,
            "categorias": list(categorias),
        }


def manutencoes_do_veiculo(id_veiculo):
    with Session(engine) as s:
        return s.scalars(
            select(Manutencao.id).where(Manutencao.id_veiculo == id_veiculo)
        ).all()


def categorias_soltas(ids_manutencao):
    with Session(engine) as s:
        return s.scalars(
            select(ManutencaoCategoria.id_categoria).where(
                ManutencaoCategoria.id_manutencao.in_(ids_manutencao)
            )
        ).all()


def orcamento_em(client, fabrica, headers, id_veiculo, data, km, itens, decisao=None):
    id_orcamento = fabrica.orcamento(
        headers, id_veiculo, com_item=False, data_emissao=data, km=km
    )
    ids_itens = []
    for item in itens:
        r = fabrica.item(headers, id_veiculo, id_orcamento, item)
        assert r.status_code == 201, r.text
        ids_itens.append(r.json()["id"])
    if decisao:
        r = client.patch(
            f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}",
            json=decisao,
            headers=headers,
        )
        assert r.status_code == 200, r.text
    return id_orcamento, ids_itens


def alertas(client, headers, id_veiculo, id_orcamento):
    r = client.get(
        f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/alertas", headers=headers
    )
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def cenario(fabrica):
    dono = fabrica.usuario()
    intruso = fabrica.usuario()
    return {
        "dono": dono,
        "intruso": intruso,
        "veic_dono": fabrica.veiculo(dono),
        "veic_dono_2": fabrica.veiculo(dono, placa="TST2B22"),
        "veic_intruso": fabrica.veiculo(intruso),
    }


@pytest.fixture
def lancar(client, cenario):
    def post(corpo=None, id_veiculo=None, headers=None):
        return client.post(
            url_lista(id_veiculo or cenario["veic_dono"]),
            json=CORPO if corpo is None else corpo,
            headers=cenario["dono"] if headers is None else headers,
        )

    return post


@pytest.fixture
def lancada(lancar):
    r = lancar()
    assert r.status_code == 201, r.text
    return r.json()["id"]


def manutencao_de_orcamento(client, fabrica, headers, id_veiculo):
    id_orcamento, _ = orcamento_em(
        client,
        fabrica,
        headers,
        id_veiculo,
        (HOJE - timedelta(days=10)).isoformat(),
        31000,
        [OLEO],
        APROVAR,
    )
    r = client.post(
        f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/manutencao",
        json={"data": HOJE.isoformat(), "km": 31500, "tipo": "CORRETIVA"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return id_orcamento, r.json()


class TestLancar:
    def test_dono_lanca(self, cenario, lancar):
        r = lancar()
        assert r.status_code == 201, r.text
        dados = r.json()
        assert set(dados) == CAMPOS_RESPOSTA
        assert dados == {
            "id": dados["id"],
            "id_veiculo": cenario["veic_dono"],
            "id_orcamento": None,
            "data": CORPO["data"],
            "km": 30000,
            "tipo": "PREVENTIVA",
            "status": "CONCLUIDA",
            "descricao": "Troca de óleo e pastilhas",
            "categorias": [OLEO_CATEGORIA, PASTILHA_CATEGORIA],
        }
        assert manutencao_no_banco(dados["id"]) == {
            "id_veiculo": cenario["veic_dono"],
            "id_orcamento": None,
            "data": HOJE - timedelta(days=30),
            "km": 30000,
            "tipo": "PREVENTIVA",
            "descricao": "Troca de óleo e pastilhas",
            "categorias": [OLEO_CATEGORIA, PASTILHA_CATEGORIA],
        }

    def test_descricao_aparada(self, lancar):
        r = lancar({**CORPO, "descricao": "  Troca de óleo  "})
        assert r.status_code == 201, r.text
        assert manutencao_no_banco(r.json()["id"])["descricao"] == "Troca de óleo"

    def test_limites_aceitos(self, lancar):
        corpo = {
            **CORPO,
            "data": HOJE.isoformat(),
            "km": 6000000,
            "descricao": "x" * 255,
            "categorias": list(range(1, 21)),
        }
        r = lancar(corpo)
        assert r.status_code == 201, r.text
        banco = manutencao_no_banco(r.json()["id"])
        assert banco["categorias"] == list(range(1, 21))
        assert (banco["km"], len(banco["descricao"])) == (6000000, 255)

    def test_lista_traz_os_dois_tipos(self, client, fabrica, cenario, lancada):
        c = cenario
        id_orcamento, de_orcamento = manutencao_de_orcamento(
            client, fabrica, c["dono"], c["veic_dono"]
        )
        r = client.get(url_lista(c["veic_dono"]), headers=c["dono"])
        assert r.status_code == 200, r.text
        lista = r.json()
        assert [m["id"] for m in lista] == [de_orcamento["id"], lancada]
        assert lista[0] == {
            **de_orcamento,
            "id_veiculo": c["veic_dono"],
            "id_orcamento": id_orcamento,
            "descricao": None,
            "categorias": [],
        }
        assert lista[1]["categorias"] == [OLEO_CATEGORIA, PASTILHA_CATEGORIA]

    def test_lista_de_outro_veiculo_nao_traz(self, client, cenario, lancada):
        c = cenario
        r = client.get(url_lista(c["veic_dono_2"]), headers=c["dono"])
        assert (r.status_code, r.json()) == (200, [])


class TestCorpo:
    @pytest.mark.parametrize(
        "corpo",
        [
            {},
            {k: v for k, v in CORPO.items() if k != "categorias"},
            {k: v for k, v in CORPO.items() if k != "descricao"},
            {k: v for k, v in CORPO.items() if k != "data"},
            {k: v for k, v in CORPO.items() if k != "km"},
            {k: v for k, v in CORPO.items() if k != "tipo"},
            {**CORPO, "categorias": []},
            {**CORPO, "categorias": list(range(1, 22))},
            {**CORPO, "categorias": [OLEO_CATEGORIA, OLEO_CATEGORIA]},
            {**CORPO, "categorias": [0]},
            {**CORPO, "categorias": [-1]},
            {**CORPO, "categorias": [2147483648]},
            {**CORPO, "categorias": ["óleo"]},
            {**CORPO, "categorias": [None]},
            {**CORPO, "categorias": None},
            {**CORPO, "categorias": OLEO_CATEGORIA},
            {**CORPO, "descricao": ""},
            {**CORPO, "descricao": "   "},
            {**CORPO, "descricao": "x" * 256},
            {**CORPO, "descricao": "a\x00b"},
            {**CORPO, "descricao": None},
            {**CORPO, "data": (HOJE + timedelta(days=1)).isoformat()},
            {**CORPO, "data": None},
            {**CORPO, "km": -1},
            {**CORPO, "km": 6000001},
            {**CORPO, "km": None},
            {**CORPO, "tipo": "TROCA"},
            {**CORPO, "id_orcamento": 1},
            {**CORPO, "id_veiculo": 1},
            {**CORPO, "id_oficina": 1},
            {**CORPO, "valor": "100.00"},
            {**CORPO, "status": "EM_ANDAMENTO"},
        ],
    )
    def test_corpo_invalido_422(self, cenario, lancar, corpo):
        r = lancar(corpo)
        assert r.status_code == 422, r.text
        assert manutencoes_do_veiculo(cenario["veic_dono"]) == []

    @pytest.mark.parametrize(
        "categorias",
        [[INEXISTENTE], [OLEO_CATEGORIA, INEXISTENTE]],
        ids=["so-inexistente", "uma-inexistente"],
    )
    def test_categoria_inexistente_422(self, caplog, cenario, lancar, categorias):
        with caplog.at_level("WARNING", logger="revisa"):
            r = lancar({**CORPO, "categorias": categorias})
        assert r.status_code == 422, r.text
        assert "POST /manutencoes" not in caplog.text
        assert r.json()["detail"][0]["msg"] == "Categoria inválida."
        assert r.json()["detail"][0]["loc"] == ["body", "categorias"]
        assert manutencoes_do_veiculo(cenario["veic_dono"]) == []

    def test_categoria_repetida_422(self, cenario, lancar):
        r = lancar({**CORPO, "categorias": [OLEO_CATEGORIA, OLEO_CATEGORIA]})
        assert r.status_code == 422, r.text
        assert "Categoria repetida." in r.json()["detail"][0]["msg"]
        assert manutencoes_do_veiculo(cenario["veic_dono"]) == []

    def test_json_com_infinity_cru_422(self, client, cenario):
        r = client.post(
            url_lista(cenario["veic_dono"]),
            content=b'{"data": "2026-01-10", "km": Infinity, "tipo": "PREVENTIVA", '
            b'"descricao": "x", "categorias": [2]}',
            headers={**cenario["dono"], "Content-Type": "application/json"},
        )
        assert r.status_code == 422
        assert manutencoes_do_veiculo(cenario["veic_dono"]) == []


def test_erro_do_banco_nao_vira_500(monkeypatch, caplog, cenario, lancar):
    def recusar(self):
        raise IntegrityError("COMMIT", {}, Exception("recusado pelo banco"))

    with monkeypatch.context() as m, caplog.at_level("WARNING", logger="revisa"):
        m.setattr(Session, "commit", recusar)
        r = lancar()

    assert r.status_code == 422, r.text
    assert r.json()["detail"][0]["msg"] == "Categoria inválida."
    assert "POST /manutencoes" in caplog.text
    assert manutencoes_do_veiculo(cenario["veic_dono"]) == []


class TestPosse:
    def test_sem_token_401(self, client, cenario):
        r = client.post(url_lista(cenario["veic_dono"]), json=CORPO)
        assert r.status_code == 401
        assert manutencoes_do_veiculo(cenario["veic_dono"]) == []

    @pytest.mark.parametrize("nome", TOKENS_FORJADOS)
    def test_token_forjado_401(self, client, cenario, nome):
        valor = tokens_forjados(cenario["dono"])[nome]
        r = client.post(
            url_lista(cenario["veic_dono"]), json=CORPO, headers=cabecalho(valor)
        )
        assert r.status_code == 401
        assert manutencoes_do_veiculo(cenario["veic_dono"]) == []

    def test_intruso_nao_lanca_no_veiculo_alheio(self, cenario, lancar):
        c = cenario
        alheio = lancar(headers=c["intruso"])
        inexistente = lancar(id_veiculo=INEXISTENTE, headers=c["intruso"])
        assert (alheio.status_code, alheio.json()) == (404, {"detail": MSG_VEICULO})
        assert (inexistente.status_code, inexistente.json()) == (
            404,
            {"detail": MSG_VEICULO},
        )
        assert manutencoes_do_veiculo(c["veic_dono"]) == []

    def test_token_de_usuario_apagado_401(self, fabrica, cenario, lancar):
        apagado = fabrica.usuario()
        apagar_usuario(apagado)
        r = lancar(headers=apagado)
        assert r.status_code == 401
        assert manutencoes_do_veiculo(cenario["veic_dono"]) == []

    @pytest.mark.parametrize(
        ("valor", "esperado"),
        [("0", 422), ("-1", 422), ("2147483648", 422), ("abc", 422), ("1.5", 422)],
    )
    def test_id_do_veiculo_adulterado(self, client, cenario, valor, esperado):
        r = client.post(
            f"/veiculos/{valor}/manutencoes", json=CORPO, headers=cenario["dono"]
        )
        assert r.status_code == esperado


class TestApagar:
    def test_dono_apaga_a_lancada(self, client, cenario, lancada):
        c = cenario
        r = client.delete(url_manutencao(c["veic_dono"], lancada), headers=c["dono"])
        assert (r.status_code, r.content) == (204, b"")
        assert manutencao_no_banco(lancada) is None
        assert categorias_soltas([lancada]) == []

    def test_dono_apaga_a_de_orcamento_e_registra_de_novo(
        self, client, fabrica, cenario
    ):
        c = cenario
        id_orcamento, de_orcamento = manutencao_de_orcamento(
            client, fabrica, c["dono"], c["veic_dono"]
        )
        r = client.delete(
            url_manutencao(c["veic_dono"], de_orcamento["id"]), headers=c["dono"]
        )
        assert r.status_code == 204, r.text
        assert manutencao_no_banco(de_orcamento["id"]) is None
        r = client.post(
            f"/veiculos/{c['veic_dono']}/orcamentos/{id_orcamento}/manutencao",
            json={"data": HOJE.isoformat(), "km": 31600, "tipo": "PREVENTIVA"},
            headers=c["dono"],
        )
        assert r.status_code == 201, r.text

    def test_apagar_duas_vezes_404(self, client, cenario, lancada):
        c = cenario
        url = url_manutencao(c["veic_dono"], lancada)
        assert client.delete(url, headers=c["dono"]).status_code == 204
        r = client.delete(url, headers=c["dono"])
        assert (r.status_code, r.json()) == (404, {"detail": MSG_MANUTENCAO})

    def test_so_apaga_a_do_caminho(self, client, cenario, lancar, lancada):
        c = cenario
        outra = lancar()
        assert outra.status_code == 201, outra.text
        r = client.delete(url_manutencao(c["veic_dono"], lancada), headers=c["dono"])
        assert r.status_code == 204
        assert manutencao_no_banco(outra.json()["id"]) is not None

    def test_404_identicos(self, client, fabrica, cenario, lancada):
        c = cenario
        do_intruso = client.post(
            url_lista(c["veic_intruso"]), json=CORPO, headers=c["intruso"]
        ).json()["id"]
        tentativas = [
            (c["intruso"], url_manutencao(c["veic_dono"], lancada)),
            (c["intruso"], url_manutencao(c["veic_intruso"], lancada)),
            (c["dono"], url_manutencao(c["veic_dono_2"], lancada)),
            (c["dono"], url_manutencao(c["veic_dono"], do_intruso)),
            (c["dono"], url_manutencao(c["veic_intruso"], do_intruso)),
            (c["dono"], url_manutencao(c["veic_dono"], INEXISTENTE)),
            (c["dono"], url_manutencao(INEXISTENTE, lancada)),
        ]
        for headers, url in tentativas:
            r = client.delete(url, headers=headers)
            assert (r.status_code, r.json()) == (404, {"detail": MSG_MANUTENCAO}), url
        assert manutencao_no_banco(lancada) is not None
        assert manutencao_no_banco(do_intruso) is not None
        assert (
            client.delete(
                url_manutencao(c["veic_intruso"], do_intruso), headers=c["intruso"]
            ).status_code
            == 204
        )

    def test_sem_token_e_forjado_401(self, client, cenario, lancada):
        c = cenario
        url = url_manutencao(c["veic_dono"], lancada)
        for nome in TOKENS_FORJADOS:
            valor = tokens_forjados(c["dono"])[nome]
            assert client.delete(url, headers=cabecalho(valor)).status_code == 401
        assert manutencao_no_banco(lancada) is not None

    @pytest.mark.parametrize("valor", ["0", "-1", "2147483648", "abc"])
    def test_id_da_manutencao_adulterado_422(self, client, cenario, valor):
        r = client.delete(
            f"/veiculos/{cenario['veic_dono']}/manutencoes/{valor}",
            headers=cenario["dono"],
        )
        assert r.status_code == 422

    def test_veiculo_com_manutencao_nao_e_apagado(self, client, cenario, lancada):
        c = cenario
        r = client.delete(f"/veiculos/{c['veic_dono']}", headers=c["dono"])
        assert (r.status_code, r.json()) == (409, {"detail": MSG_VEICULO_EM_USO})
        assert manutencao_no_banco(lancada) is not None
        assert (
            client.delete(
                url_manutencao(c["veic_dono"], lancada), headers=c["dono"]
            ).status_code
            == 204
        )
        r = client.delete(f"/veiculos/{c['veic_dono']}", headers=c["dono"])
        assert r.status_code == 204


class TestTrocaRecente:
    def lancar_em(self, lancar, data, km, categorias, **kwargs):
        corpo = {**CORPO, "data": data, "km": km, "categorias": categorias}
        r = lancar(corpo, **kwargs)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def test_lancada_conta_no_mesmo_veiculo(self, client, fabrica, cenario, lancar):
        c = cenario
        self.lancar_em(lancar, "2026-01-10", 30000, [OLEO_CATEGORIA])
        atual, ids = orcamento_em(
            client, fabrica, c["dono"], c["veic_dono"], "2026-03-10", 32000, [OLEO]
        )
        resposta = alertas(client, c["dono"], c["veic_dono"], atual)
        assert [(a["tipo"], a["id_item"]) for a in resposta] == [
            ("TROCA_RECENTE", ids[0])
        ]
        assert "2000 km e 2 meses" in resposta[0]["mensagem"]

    def test_vale_a_mais_recente_entre_lancada_e_orcamento(
        self, client, fabrica, cenario, lancar
    ):
        c = cenario
        orcamento_em(
            client,
            fabrica,
            c["dono"],
            c["veic_dono"],
            "2025-12-10",
            29000,
            [OLEO],
            APROVAR,
        )
        self.lancar_em(lancar, "2026-02-10", 31000, [OLEO_CATEGORIA])
        atual, _ = orcamento_em(
            client, fabrica, c["dono"], c["veic_dono"], "2026-03-10", 32000, [OLEO]
        )
        resposta = alertas(client, c["dono"], c["veic_dono"], atual)
        assert "1000 km e 1 meses" in resposta[0]["mensagem"]

    def test_outra_categoria_nao_conta(self, client, fabrica, cenario, lancar):
        c = cenario
        self.lancar_em(lancar, "2026-01-10", 30000, [PASTILHA_CATEGORIA])
        atual, _ = orcamento_em(
            client, fabrica, c["dono"], c["veic_dono"], "2026-03-10", 32000, [OLEO]
        )
        assert alertas(client, c["dono"], c["veic_dono"], atual) == []

    def test_lancada_depois_do_orcamento_nao_conta(
        self, client, fabrica, cenario, lancar
    ):
        c = cenario
        self.lancar_em(lancar, "2026-05-10", 30000, [OLEO_CATEGORIA])
        atual, _ = orcamento_em(
            client, fabrica, c["dono"], c["veic_dono"], "2026-03-10", 32000, [OLEO]
        )
        assert alertas(client, c["dono"], c["veic_dono"], atual) == []

    def test_outro_veiculo_do_mesmo_dono_nao_conta(
        self, client, fabrica, cenario, lancar
    ):
        c = cenario
        self.lancar_em(
            lancar, "2026-01-10", 30000, [OLEO_CATEGORIA], id_veiculo=c["veic_dono_2"]
        )
        atual, _ = orcamento_em(
            client, fabrica, c["dono"], c["veic_dono"], "2026-03-10", 32000, [OLEO]
        )
        assert alertas(client, c["dono"], c["veic_dono"], atual) == []

    def test_lancada_de_outro_usuario_nao_vaza(self, client, fabrica, cenario, lancar):
        c = cenario
        self.lancar_em(
            lancar,
            "2026-01-10",
            30000,
            [OLEO_CATEGORIA],
            id_veiculo=c["veic_intruso"],
            headers=c["intruso"],
        )
        atual, _ = orcamento_em(
            client, fabrica, c["dono"], c["veic_dono"], "2026-03-10", 32000, [OLEO]
        )
        r = client.get(
            f"/veiculos/{c['veic_dono']}/orcamentos/{atual}/alertas", headers=c["dono"]
        )
        assert r.json() == []
        assert "trocado" not in r.text

    def test_lancada_apagada_deixa_de_contar(self, client, fabrica, cenario, lancar):
        c = cenario
        id_lancada = self.lancar_em(lancar, "2026-01-10", 30000, [OLEO_CATEGORIA])
        atual, _ = orcamento_em(
            client, fabrica, c["dono"], c["veic_dono"], "2026-03-10", 32000, [OLEO]
        )
        assert len(alertas(client, c["dono"], c["veic_dono"], atual)) == 1
        r = client.delete(url_manutencao(c["veic_dono"], id_lancada), headers=c["dono"])
        assert r.status_code == 204
        assert alertas(client, c["dono"], c["veic_dono"], atual) == []


class TestBanco:
    def inserir(self, **valores):
        with Session(engine) as s:
            manutencao = Manutencao(tipo="PREVENTIVA", data=HOJE, km=1, **valores)
            s.add(manutencao)
            try:
                s.commit()
            except IntegrityError:
                return
            s.delete(manutencao)
            s.commit()
        pytest.fail("O banco aceitou a manutenção.")

    def test_recusa_orcamento_de_outro_veiculo(self, client, fabrica, cenario):
        c = cenario
        id_orcamento, _ = orcamento_em(
            client,
            fabrica,
            c["dono"],
            c["veic_dono"],
            HOJE.isoformat(),
            31000,
            [OLEO],
            APROVAR,
        )
        self.inserir(id_veiculo=c["veic_dono_2"], id_orcamento=id_orcamento)

    def test_recusa_lancada_sem_descricao(self, cenario):
        self.inserir(id_veiculo=cenario["veic_dono"], id_orcamento=None)

    def test_recusa_descricao_em_manutencao_de_orcamento(
        self, client, fabrica, cenario
    ):
        c = cenario
        id_orcamento, _ = orcamento_em(
            client,
            fabrica,
            c["dono"],
            c["veic_dono"],
            HOJE.isoformat(),
            31000,
            [OLEO],
            APROVAR,
        )
        self.inserir(
            id_veiculo=c["veic_dono"], id_orcamento=id_orcamento, descricao="x"
        )

    def test_recusa_veiculo_inexistente(self):
        self.inserir(id_veiculo=INEXISTENTE, id_orcamento=None, descricao="x")


@pytest.mark.lento
def test_lancar_trava_o_veiculo(client, cenario):
    c = cenario
    resultado = {}

    def disparar():
        try:
            resultado["status"] = client.post(
                url_lista(c["veic_dono"]), json=CORPO, headers=c["dono"]
            ).status_code
        except Exception as erro:  # noqa: BLE001
            resultado["erro"] = type(erro).__name__

    with engine.connect() as conexao:
        conexao.execute(
            text("SELECT id FROM veiculos WHERE id = :id FOR UPDATE"),
            {"id": c["veic_dono"]},
        )
        fio = threading.Thread(target=disparar)
        fio.start()
        assert esperar_bloqueio()
        conexao.execute(
            text("DELETE FROM veiculos WHERE id = :id"), {"id": c["veic_dono"]}
        )
        conexao.commit()
    fio.join(timeout=30)

    assert resultado == {"status": 404}
    assert manutencoes_do_veiculo(c["veic_dono"]) == []
