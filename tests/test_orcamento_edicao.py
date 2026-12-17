import threading
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.database import engine
from api.models import CategoriaItem, ItemOrcamento, Orcamento
from apoio import (
    APROVAR,
    RECUSAR,
    TOKENS_FORJADOS,
    cabecalho,
    esperar_bloqueio,
    oficina_sem_dono,
    tokens_forjados,
)

MSG_409 = "Não é possível alterar este orçamento."
HOJE = date.today()
ONTEM = HOJE - timedelta(days=1)


def url_orcamento(id_veiculo, id_orcamento):
    return f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}"


def url_item(id_veiculo, id_orcamento, id_item):
    return f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/itens/{id_item}"


def orcamento_no_banco(id_orcamento):
    with Session(engine) as s:
        o = s.get(Orcamento, id_orcamento)
        if o is None:
            return None
        return {
            "id_veiculo": o.id_veiculo,
            "id_oficina": o.id_oficina,
            "data_emissao": o.data_emissao,
            "km": o.km,
            "status": o.status.value,
        }


def item_no_banco(id_item):
    with Session(engine) as s:
        i = s.get(ItemOrcamento, id_item)
        if i is None:
            return None
        return {
            "id_orcamento": i.id_orcamento,
            "id_categoria": i.id_categoria,
            "descricao": i.descricao,
            "tipo": i.tipo.value,
            "quantidade": i.quantidade,
            "valor_unitario": i.valor_unitario,
        }


def itens_do_orcamento(id_orcamento):
    with Session(engine) as s:
        return s.scalars(
            select(ItemOrcamento.id)
            .where(ItemOrcamento.id_orcamento == id_orcamento)
            .order_by(ItemOrcamento.id)
        ).all()


@pytest.fixture(scope="module")
def outra_categoria(id_categoria):
    with Session(engine) as s:
        return s.scalars(
            select(CategoriaItem.id)
            .where(CategoriaItem.id != id_categoria)
            .order_by(CategoriaItem.id)
        ).first()


@pytest.fixture
def cenario(client, fabrica):
    dono = fabrica.usuario()
    intruso = fabrica.usuario()
    veic_dono = fabrica.veiculo(dono)
    veic_intruso = fabrica.veiculo(intruso)
    alvo = fabrica.orcamento(dono, veic_dono)
    vizinho = fabrica.orcamento(dono, veic_dono)
    orc_intruso = fabrica.orcamento(intruso, veic_intruso)
    return {
        "dono": dono,
        "intruso": intruso,
        "veic_dono": veic_dono,
        "veic_dono_2": fabrica.veiculo(dono),
        "veic_intruso": veic_intruso,
        "alvo": alvo,
        "vizinho": vizinho,
        "orc_intruso": orc_intruso,
        "item": itens_do_orcamento(alvo)[0],
        "item_vizinho": itens_do_orcamento(vizinho)[0],
        "item_intruso": itens_do_orcamento(orc_intruso)[0],
        "oficina_dono": fabrica.oficina_de(dono),
        "oficina_dono_2": fabrica.oficina(dono, nome="Segunda Oficina"),
        "oficina_intruso": fabrica.oficina_de(intruso),
    }


@pytest.fixture
def pedir(client, cenario):
    def fazer(metodo, caminho, corpo=None, headers=None):
        return client.request(
            metodo,
            caminho,
            json=corpo,
            headers=cenario["dono"] if headers is None else headers,
        )

    return fazer


@pytest.fixture
def decidir(pedir, cenario):
    def fazer(corpo, id_orcamento=None):
        id_orcamento = id_orcamento or cenario["alvo"]
        r = pedir("PATCH", url_orcamento(cenario["veic_dono"], id_orcamento), corpo)
        assert r.status_code == 200, r.text
        return r

    return fazer


class TestEditarOrcamento:
    def test_dono_corrige_oficina_data_e_km(self, pedir, cenario):
        c = cenario
        corpo = {
            "id_oficina": c["oficina_dono_2"],
            "data_emissao": ONTEM.isoformat(),
            "km": 32000,
        }
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), corpo)
        assert r.status_code == 200, r.text
        assert r.json() == {
            "id": c["alvo"],
            "id_veiculo": c["veic_dono"],
            "id_oficina": c["oficina_dono_2"],
            "data_emissao": ONTEM.isoformat(),
            "km": 32000,
            "status": "PENDENTE",
        }
        assert orcamento_no_banco(c["alvo"]) == {
            "id_veiculo": c["veic_dono"],
            "id_oficina": c["oficina_dono_2"],
            "data_emissao": ONTEM,
            "km": 32000,
            "status": "PENDENTE",
        }
        assert itens_do_orcamento(c["alvo"]) == [c["item"]]

    def test_so_o_campo_enviado_muda(self, pedir, cenario):
        c = cenario
        antes = orcamento_no_banco(c["alvo"])
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), {"km": 40000})
        assert r.status_code == 200, r.text
        assert orcamento_no_banco(c["alvo"]) == {**antes, "km": 40000}

    def test_mesma_oficina_e_aceita(self, pedir, cenario):
        c = cenario
        corpo = {"id_oficina": c["oficina_dono"]}
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), corpo)
        assert r.status_code == 200, r.text

    def test_corrige_e_aprova_na_mesma_requisicao(self, pedir, cenario):
        c = cenario
        corpo = {"km": 33000, **APROVAR}
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), corpo)
        assert r.status_code == 200, r.text
        banco = orcamento_no_banco(c["alvo"])
        assert (banco["km"], banco["status"]) == (33000, "APROVADO")

    def test_corrige_e_recusa_na_mesma_requisicao(self, pedir, cenario):
        c = cenario
        corpo = {"data_emissao": ONTEM.isoformat(), **RECUSAR}
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), corpo)
        assert r.status_code == 200, r.text
        banco = orcamento_no_banco(c["alvo"])
        assert (banco["data_emissao"], banco["status"]) == (ONTEM, "RECUSADO")

    def test_aprovar_sem_item_nao_grava_a_correcao(self, fabrica, pedir, cenario):
        c = cenario
        vazio = fabrica.orcamento(c["dono"], c["veic_dono"], com_item=False)
        antes = orcamento_no_banco(vazio)
        corpo = {"km": 1, "id_oficina": c["oficina_dono_2"], **APROVAR}
        r = pedir("PATCH", url_orcamento(c["veic_dono"], vazio), corpo)
        assert (r.status_code, r.json()["detail"]) == (409, MSG_409)
        assert orcamento_no_banco(vazio) == antes

    @pytest.mark.parametrize(
        "decisao", [APROVAR, RECUSAR], ids=["aprovado", "recusado"]
    )
    @pytest.mark.parametrize(
        "campo", ["km", "data_emissao", "id_oficina"], ids=lambda c: c
    )
    def test_orcamento_decidido_nao_muda(self, pedir, cenario, decidir, decisao, campo):
        c = cenario
        decidir(decisao)
        antes = orcamento_no_banco(c["alvo"])
        valores = {
            "km": 1,
            "data_emissao": ONTEM.isoformat(),
            "id_oficina": c["oficina_dono_2"],
        }
        corpo = {campo: valores[campo]}
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), corpo)
        assert (r.status_code, r.json()["detail"]) == (409, MSG_409)
        assert orcamento_no_banco(c["alvo"]) == antes

    def test_oficina_invalida_422(self, pedir, cenario):
        c = cenario
        antes = orcamento_no_banco(c["alvo"])
        caminho = url_orcamento(c["veic_dono"], c["alvo"])
        with oficina_sem_dono() as sem_dono:
            respostas = [
                pedir("PATCH", caminho, {"id_oficina": id_oficina})
                for id_oficina in (c["oficina_intruso"], sem_dono, 2147483647)
            ]
        assert {r.status_code for r in respostas} == {422}
        assert len({r.text for r in respostas}) == 1
        erro = respostas[0].json()["detail"][0]
        assert (erro["msg"], erro["loc"]) == (
            "Oficina inválida.",
            ["body", "id_oficina"],
        )
        assert orcamento_no_banco(c["alvo"]) == antes

    def test_409_antes_do_422(self, pedir, cenario, decidir):
        c = cenario
        decidir(APROVAR)
        antes = orcamento_no_banco(c["alvo"])
        corpo = {"id_oficina": c["oficina_intruso"]}
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), corpo)
        assert (r.status_code, r.json()["detail"]) == (409, MSG_409)
        assert orcamento_no_banco(c["alvo"]) == antes

    def test_aprovar_sem_item_da_409_antes_da_oficina_invalida(
        self, fabrica, pedir, cenario
    ):
        c = cenario
        vazio = fabrica.orcamento(c["dono"], c["veic_dono"], com_item=False)
        antes = orcamento_no_banco(vazio)
        corpo = {"id_oficina": c["oficina_intruso"], **APROVAR}
        r = pedir("PATCH", url_orcamento(c["veic_dono"], vazio), corpo)
        assert (r.status_code, r.json()["detail"]) == (409, MSG_409)
        assert orcamento_no_banco(vazio) == antes


class TestCorpoOrcamento:
    @pytest.mark.parametrize(
        "corpo",
        [
            {},
            {"km": None},
            {"data_emissao": None},
            {"id_oficina": None},
            {"status": None},
            {"status": "PENDENTE"},
            {"km": -1},
            {"km": 6000001},
            {"km": 1.5},
            {"km": "abc"},
            {"id_oficina": 0},
            {"id_oficina": 2**31},
            {"data_emissao": (HOJE + timedelta(days=1)).isoformat()},
            {"data_emissao": "2026-02-30"},
            {"km": 1, "id": 1},
            {"km": 1, "id_veiculo": 1},
            {"km": 1, "total": "0.00"},
            {"km": 1, "criado_em": "2026-01-01T00:00:00Z"},
            {"km": 1, "texto_extraido": "x"},
            [{"km": 1}],
        ],
        ids=lambda c: repr(c)[:40],
    )
    def test_corpo_invalido_422(self, pedir, cenario, corpo):
        c = cenario
        antes = orcamento_no_banco(c["alvo"])
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), corpo)
        assert r.status_code == 422
        assert orcamento_no_banco(c["alvo"]) == antes

    @pytest.mark.parametrize("valor", ["Infinity", "NaN"])
    def test_km_infinity_cru_422(self, client, cenario, valor):
        c = cenario
        r = client.patch(
            url_orcamento(c["veic_dono"], c["alvo"]),
            content=f'{{"km": {valor}}}',
            headers={**c["dono"], "Content-Type": "application/json"},
        )
        assert r.status_code == 422


class TestApagarOrcamento:
    def test_dono_apaga_pendente_com_itens(self, client, fabrica, pedir, cenario):
        c = cenario
        fabrica.item(c["dono"], c["veic_dono"], c["alvo"])
        assert len(itens_do_orcamento(c["alvo"])) == 2
        vizinho_antes = orcamento_no_banco(c["vizinho"])

        r = pedir("DELETE", url_orcamento(c["veic_dono"], c["alvo"]))
        assert (r.status_code, r.content) == (204, b"")
        assert orcamento_no_banco(c["alvo"]) is None
        assert itens_do_orcamento(c["alvo"]) == []
        assert orcamento_no_banco(c["vizinho"]) == vizinho_antes
        assert itens_do_orcamento(c["vizinho"]) == [c["item_vizinho"]]
        assert orcamento_no_banco(c["orc_intruso"]) is not None

        r = client.get(url_orcamento(c["veic_dono"], c["alvo"]), headers=c["dono"])
        assert r.status_code == 404
        lista = client.get(f"/veiculos/{c['veic_dono']}/orcamentos", headers=c["dono"])
        assert [o["id"] for o in lista.json()] == [c["vizinho"]]

    def test_dono_apaga_pendente_sem_itens(self, fabrica, pedir, cenario):
        c = cenario
        vazio = fabrica.orcamento(c["dono"], c["veic_dono"], com_item=False)
        r = pedir("DELETE", url_orcamento(c["veic_dono"], vazio))
        assert r.status_code == 204
        assert orcamento_no_banco(vazio) is None

    def test_apagar_de_novo_404(self, pedir, cenario):
        c = cenario
        caminho = url_orcamento(c["veic_dono"], c["alvo"])
        assert pedir("DELETE", caminho).status_code == 204
        r = pedir("DELETE", caminho)
        assert (r.status_code, r.json()["detail"]) == (404, "Orçamento não encontrado.")

    @pytest.mark.parametrize(
        "decisao", [APROVAR, RECUSAR], ids=["aprovado", "recusado"]
    )
    def test_decidido_nao_apaga(self, pedir, cenario, decidir, decisao):
        c = cenario
        decidir(decisao)
        antes = orcamento_no_banco(c["alvo"])
        r = pedir("DELETE", url_orcamento(c["veic_dono"], c["alvo"]))
        assert (r.status_code, r.json()["detail"]) == (409, MSG_409)
        assert orcamento_no_banco(c["alvo"]) == antes
        assert itens_do_orcamento(c["alvo"]) == [c["item"]]

    def test_aprovado_com_manutencao_nao_apaga(self, client, pedir, cenario, decidir):
        c = cenario
        decidir(APROVAR)
        r = client.post(
            url_orcamento(c["veic_dono"], c["alvo"]) + "/manutencao",
            json={"data": HOJE.isoformat(), "km": 31000, "tipo": "PREVENTIVA"},
            headers=c["dono"],
        )
        assert r.status_code == 201, r.text
        r = pedir("DELETE", url_orcamento(c["veic_dono"], c["alvo"]))
        assert r.status_code == 409
        assert orcamento_no_banco(c["alvo"]) is not None

    def test_veiculo_sem_orcamentos_pode_ser_apagado(self, fabrica, pedir, cenario):
        c = cenario
        veiculo = fabrica.veiculo(c["dono"], placa="TST2B34")
        orcamento = fabrica.orcamento(c["dono"], veiculo)
        assert pedir("DELETE", f"/veiculos/{veiculo}").status_code == 409
        assert pedir("DELETE", url_orcamento(veiculo, orcamento)).status_code == 204
        assert pedir("DELETE", f"/veiculos/{veiculo}").status_code == 204


class TestPosseOrcamento:
    @pytest.mark.parametrize(
        ("metodo", "corpo"),
        [("PATCH", {"km": 1}), ("PATCH", APROVAR), ("DELETE", None)],
        ids=["patch-km", "patch-status", "delete"],
    )
    def test_404_identicos(
        self, client, fabrica, pedir, cenario, decidir, metodo, corpo
    ):
        c = cenario
        aprovado = fabrica.orcamento(c["dono"], c["veic_dono"])
        decidir(APROVAR, aprovado)
        intruso = c["intruso"]
        alvos = (c["alvo"], c["vizinho"], aprovado)
        antes = {o: orcamento_no_banco(o) for o in alvos}

        respostas = [
            pedir(metodo, url_orcamento(c["veic_intruso"], 2147483647), corpo, intruso)
        ]
        for id_orcamento in alvos:
            for id_veiculo in (c["veic_dono"], c["veic_intruso"]):
                respostas.append(
                    pedir(
                        metodo, url_orcamento(id_veiculo, id_orcamento), corpo, intruso
                    )
                )
        respostas.append(
            pedir(metodo, url_orcamento(c["veic_dono_2"], c["alvo"]), corpo)
        )
        respostas.append(
            pedir(metodo, url_orcamento(c["veic_dono"], c["orc_intruso"]), corpo)
        )
        respostas.append(pedir(metodo, url_orcamento(2147483647, 2147483647), corpo))

        assert {r.status_code for r in respostas} == {404}
        assert len({r.text for r in respostas}) == 1
        assert respostas[0].json()["detail"] == "Orçamento não encontrado."
        assert {o: orcamento_no_banco(o) for o in alvos} == antes
        assert orcamento_no_banco(c["orc_intruso"]) is not None

    @pytest.mark.parametrize("metodo", ["PATCH", "DELETE"])
    def test_sem_token_401(self, client, cenario, metodo):
        c = cenario
        r = client.request(
            metodo, url_orcamento(c["veic_dono"], c["alvo"]), json={"km": 1}
        )
        assert r.status_code == 401
        assert orcamento_no_banco(c["alvo"])["km"] == 31000

    @pytest.mark.parametrize("nome", TOKENS_FORJADOS)
    def test_token_forjado_401(self, pedir, cenario, nome):
        c = cenario
        headers = cabecalho(tokens_forjados(c["dono"])[nome])
        caminho = url_orcamento(c["veic_dono"], c["alvo"])
        assert pedir("PATCH", caminho, {"km": 1}, headers).status_code == 401
        assert pedir("DELETE", caminho, None, headers).status_code == 401
        assert orcamento_no_banco(c["alvo"])["km"] == 31000


class TestEditarItem:
    def test_dono_altera_o_item(self, client, pedir, cenario, outra_categoria):
        c = cenario
        corpo = {
            "id_categoria": outra_categoria,
            "descricao": "  Pastilha dianteira  ",
            "tipo": "MAO_OBRA",
            "quantidade": "3.00",
            "valor_unitario": "12.25",
        }
        r = pedir("PATCH", url_item(c["veic_dono"], c["alvo"], c["item"]), corpo)
        assert r.status_code == 200, r.text
        assert r.json() == {
            "id": c["item"],
            "id_categoria": outra_categoria,
            "descricao": "Pastilha dianteira",
            "tipo": "MAO_OBRA",
            "quantidade": "3.00",
            "valor_unitario": "12.25",
            "subtotal": "36.75",
        }
        assert item_no_banco(c["item"]) == {
            "id_orcamento": c["alvo"],
            "id_categoria": outra_categoria,
            "descricao": "Pastilha dianteira",
            "tipo": "MAO_OBRA",
            "quantidade": Decimal("3.00"),
            "valor_unitario": Decimal("12.25"),
        }
        detalhe = client.get(
            url_orcamento(c["veic_dono"], c["alvo"]), headers=c["dono"]
        )
        assert detalhe.json()["total"] == "36.75"

    def test_so_o_campo_enviado_muda(self, pedir, cenario):
        c = cenario
        antes = item_no_banco(c["item"])
        corpo = {"valor_unitario": "0.00"}
        r = pedir("PATCH", url_item(c["veic_dono"], c["alvo"], c["item"]), corpo)
        assert r.status_code == 200, r.text
        assert r.json()["subtotal"] == "0.00"
        assert item_no_banco(c["item"]) == {**antes, "valor_unitario": Decimal("0.00")}

    def test_categoria_inexistente_422(self, pedir, cenario):
        c = cenario
        antes = item_no_banco(c["item"])
        corpo = {"id_categoria": 2147483647}
        r = pedir("PATCH", url_item(c["veic_dono"], c["alvo"], c["item"]), corpo)
        assert r.status_code == 422
        erro = r.json()["detail"][0]
        assert (erro["msg"], erro["loc"]) == (
            "Categoria inválida.",
            ["body", "id_categoria"],
        )
        assert item_no_banco(c["item"]) == antes

    @pytest.mark.parametrize(
        "decisao", [APROVAR, RECUSAR], ids=["aprovado", "recusado"]
    )
    def test_orcamento_decidido_409(self, pedir, cenario, decidir, decisao):
        c = cenario
        decidir(decisao)
        antes = item_no_banco(c["item"])
        corpo = {"valor_unitario": "1.00"}
        r = pedir("PATCH", url_item(c["veic_dono"], c["alvo"], c["item"]), corpo)
        assert (r.status_code, r.json()["detail"]) == (409, MSG_409)
        assert item_no_banco(c["item"]) == antes

    @pytest.mark.parametrize(
        "corpo",
        [
            {},
            {"descricao": None},
            {"quantidade": None},
            {"valor_unitario": None},
            {"tipo": None},
            {"id_categoria": None},
            {"descricao": ""},
            {"descricao": "   "},
            {"descricao": "a" * 256},
            {"descricao": "a\u0000b"},
            {"quantidade": "0"},
            {"quantidade": "-1"},
            {"quantidade": "1.001"},
            {"quantidade": "123456789.00"},
            {"valor_unitario": "-0.01"},
            {"valor_unitario": "Infinity"},
            {"valor_unitario": "NaN"},
            {"tipo": "SERVICO"},
            {"id_categoria": 0},
            {"id_categoria": 2**31},
            {"quantidade": "1.00", "id": 1},
            {"quantidade": "1.00", "id_orcamento": 1},
            {"quantidade": "1.00", "subtotal": "1.00"},
        ],
        ids=lambda c: repr(c)[:40],
    )
    def test_corpo_invalido_422(self, pedir, cenario, corpo):
        c = cenario
        antes = item_no_banco(c["item"])
        r = pedir("PATCH", url_item(c["veic_dono"], c["alvo"], c["item"]), corpo)
        assert r.status_code == 422
        assert item_no_banco(c["item"]) == antes


class TestApagarItem:
    def test_dono_apaga_o_item(self, client, fabrica, pedir, cenario):
        c = cenario
        r = fabrica.item(c["dono"], c["veic_dono"], c["alvo"])
        outro = r.json()["id"]
        r = pedir("DELETE", url_item(c["veic_dono"], c["alvo"], c["item"]))
        assert (r.status_code, r.content) == (204, b"")
        assert item_no_banco(c["item"]) is None
        assert itens_do_orcamento(c["alvo"]) == [outro]
        assert itens_do_orcamento(c["vizinho"]) == [c["item_vizinho"]]
        detalhe = client.get(
            url_orcamento(c["veic_dono"], c["alvo"]), headers=c["dono"]
        )
        assert [i["id"] for i in detalhe.json()["itens"]] == [outro]

    def test_apagar_de_novo_404(self, pedir, cenario):
        c = cenario
        caminho = url_item(c["veic_dono"], c["alvo"], c["item"])
        assert pedir("DELETE", caminho).status_code == 204
        r = pedir("DELETE", caminho)
        assert (r.status_code, r.json()["detail"]) == (404, "Item não encontrado.")

    @pytest.mark.parametrize(
        "decisao", [APROVAR, RECUSAR], ids=["aprovado", "recusado"]
    )
    def test_orcamento_decidido_409(self, pedir, cenario, decidir, decisao):
        c = cenario
        decidir(decisao)
        r = pedir("DELETE", url_item(c["veic_dono"], c["alvo"], c["item"]))
        assert (r.status_code, r.json()["detail"]) == (409, MSG_409)
        assert item_no_banco(c["item"]) is not None

    def test_sem_itens_o_orcamento_nao_aprova(self, pedir, cenario):
        c = cenario
        assert (
            pedir("DELETE", url_item(c["veic_dono"], c["alvo"], c["item"])).status_code
            == 204
        )
        r = pedir("PATCH", url_orcamento(c["veic_dono"], c["alvo"]), APROVAR)
        assert r.status_code == 409
        assert orcamento_no_banco(c["alvo"])["status"] == "PENDENTE"


class TestPosseItem:
    @pytest.mark.parametrize(
        ("metodo", "corpo"),
        [("PATCH", {"valor_unitario": "1.00"}), ("DELETE", None)],
        ids=["patch", "delete"],
    )
    def test_item_de_outro_orcamento_404(self, pedir, cenario, metodo, corpo):
        c = cenario
        antes = {i: item_no_banco(i) for i in (c["item_vizinho"], c["item_intruso"])}
        respostas = [
            pedir(
                metodo, url_item(c["veic_dono"], c["alvo"], c["item_vizinho"]), corpo
            ),
            pedir(
                metodo, url_item(c["veic_dono"], c["alvo"], c["item_intruso"]), corpo
            ),
            pedir(metodo, url_item(c["veic_dono"], c["alvo"], 2147483647), corpo),
        ]
        assert {r.status_code for r in respostas} == {404}
        assert len({r.text for r in respostas}) == 1
        assert respostas[0].json()["detail"] == "Item não encontrado."
        assert {i: item_no_banco(i) for i in antes} == antes

    @pytest.mark.parametrize(
        ("metodo", "corpo"),
        [("PATCH", {"valor_unitario": "1.00"}), ("DELETE", None)],
        ids=["patch", "delete"],
    )
    def test_intruso_recebe_o_404_do_orcamento(self, pedir, cenario, metodo, corpo):
        c = cenario
        intruso = c["intruso"]
        antes = item_no_banco(c["item"])
        respostas = [
            pedir(
                metodo, url_item(c["veic_dono"], c["alvo"], c["item"]), corpo, intruso
            ),
            pedir(
                metodo,
                url_item(c["veic_intruso"], c["alvo"], c["item"]),
                corpo,
                intruso,
            ),
            pedir(
                metodo,
                url_item(c["veic_intruso"], c["orc_intruso"], c["item"]),
                corpo,
                intruso,
            ),
            pedir(metodo, url_item(c["veic_dono_2"], c["alvo"], c["item"]), corpo),
        ]
        assert [r.status_code for r in respostas[:3]] == [404, 404, 404]
        assert respostas[0].json()["detail"] == "Orçamento não encontrado."
        assert len({r.text for r in respostas[:2] + respostas[3:]}) == 1
        assert respostas[2].json()["detail"] == "Item não encontrado."
        assert item_no_banco(c["item"]) == antes

    @pytest.mark.parametrize("metodo", ["PATCH", "DELETE"])
    def test_sem_token_401(self, client, cenario, metodo):
        c = cenario
        r = client.request(
            metodo,
            url_item(c["veic_dono"], c["alvo"], c["item"]),
            json={"valor_unitario": "1.00"},
        )
        assert r.status_code == 401
        assert item_no_banco(c["item"]) is not None

    @pytest.mark.parametrize("nome", TOKENS_FORJADOS)
    def test_token_forjado_401(self, pedir, cenario, nome):
        c = cenario
        headers = cabecalho(tokens_forjados(c["dono"])[nome])
        caminho = url_item(c["veic_dono"], c["alvo"], c["item"])
        assert (
            pedir("PATCH", caminho, {"valor_unitario": "1"}, headers).status_code == 401
        )
        assert pedir("DELETE", caminho, None, headers).status_code == 401
        assert item_no_banco(c["item"])["valor_unitario"] == Decimal("10.50")


@pytest.mark.parametrize(
    ("metodo", "rota", "corpo", "esperado", "contexto"),
    [
        ("PATCH", "orcamento", {"km": 1}, 422, "PATCH /orcamentos"),
        ("DELETE", "orcamento", None, 409, "DELETE /orcamentos"),
        ("PATCH", "item", {"valor_unitario": "1.00"}, 422, "PATCH /itens"),
        ("DELETE", "item", None, 409, "DELETE /itens"),
    ],
    ids=["patch-orcamento", "delete-orcamento", "patch-item", "delete-item"],
)
def test_erro_do_banco_nao_vira_500(
    monkeypatch, caplog, pedir, cenario, metodo, rota, corpo, esperado, contexto
):
    c = cenario
    caminhos = {
        "orcamento": url_orcamento(c["veic_dono"], c["alvo"]),
        "item": url_item(c["veic_dono"], c["alvo"], c["item"]),
    }
    orcamento_antes = orcamento_no_banco(c["alvo"])
    item_antes = item_no_banco(c["item"])

    def recusar(self):
        raise IntegrityError("COMMIT", {}, Exception("recusado pelo banco"))

    with monkeypatch.context() as m, caplog.at_level("WARNING", logger="revisa"):
        m.setattr(Session, "commit", recusar)
        r = pedir(metodo, caminhos[rota], corpo)

    assert r.status_code == esperado, r.text
    assert contexto in caplog.text
    assert orcamento_no_banco(c["alvo"]) == orcamento_antes
    assert item_no_banco(c["item"]) == item_antes


def em_paralelo(pedir, metodo, caminho, corpo=None):
    resultado = {}

    def disparar():
        try:
            r = pedir(metodo, caminho, corpo)
            resultado["status"] = r.status_code
        except Exception as erro:  # noqa: BLE001
            resultado["erro"] = type(erro).__name__

    return threading.Thread(target=disparar), resultado


@pytest.mark.lento
class TestCorridas:
    def test_exclusao_do_orcamento_espera_item_sendo_cadastrado(
        self, pedir, cenario, id_categoria
    ):
        c = cenario
        fio, resultado = em_paralelo(
            pedir, "DELETE", url_orcamento(c["veic_dono"], c["alvo"])
        )
        with engine.connect() as conexao:
            conexao.execute(
                text(
                    "INSERT INTO itens_orcamento (id_orcamento, id_categoria, descricao, "
                    "tipo, quantidade, valor_unitario) "
                    "VALUES (:o, :c, 'Item concorrente', 'PECA', 1, 1)"
                ),
                {"o": c["alvo"], "c": id_categoria},
            )
            fio.start()
            assert esperar_bloqueio()
            conexao.commit()
        fio.join(timeout=30)

        assert resultado == {"status": 204}
        assert orcamento_no_banco(c["alvo"]) is None
        assert itens_do_orcamento(c["alvo"]) == []

    def test_item_novo_espera_a_exclusao_e_recebe_404(
        self, client, cenario, id_categoria
    ):
        c = cenario
        caminho = url_orcamento(c["veic_dono"], c["alvo"]) + "/itens"
        corpo = {
            "id_categoria": id_categoria,
            "descricao": "Item atrasado",
            "tipo": "PECA",
            "quantidade": "1.00",
            "valor_unitario": "1.00",
        }

        def pedir_item(metodo, caminho, corpo):
            return client.request(metodo, caminho, json=corpo, headers=c["dono"])

        fio, resultado = em_paralelo(pedir_item, "POST", caminho, corpo)
        with engine.connect() as conexao:
            conexao.execute(
                text("SELECT id FROM orcamentos WHERE id = :o FOR UPDATE"),
                {"o": c["alvo"]},
            )
            conexao.execute(
                text("DELETE FROM itens_orcamento WHERE id_orcamento = :o"),
                {"o": c["alvo"]},
            )
            conexao.execute(
                text("DELETE FROM orcamentos WHERE id = :o"), {"o": c["alvo"]}
            )
            fio.start()
            assert esperar_bloqueio()
            conexao.commit()
        fio.join(timeout=30)

        assert resultado == {"status": 404}
        assert itens_do_orcamento(c["alvo"]) == []

    @pytest.mark.parametrize(
        ("metodo", "rota", "corpo"),
        [
            ("PATCH", "orcamento", {"km": 1}),
            ("DELETE", "orcamento", None),
            ("PATCH", "item", {"valor_unitario": "1.00"}),
            ("DELETE", "item", None),
        ],
        ids=["patch-orcamento", "delete-orcamento", "patch-item", "delete-item"],
    )
    def test_mudanca_espera_a_aprovacao_e_recebe_409(
        self, pedir, cenario, metodo, rota, corpo
    ):
        c = cenario
        caminhos = {
            "orcamento": url_orcamento(c["veic_dono"], c["alvo"]),
            "item": url_item(c["veic_dono"], c["alvo"], c["item"]),
        }
        orcamento_antes = orcamento_no_banco(c["alvo"])
        item_antes = item_no_banco(c["item"])
        fio, resultado = em_paralelo(pedir, metodo, caminhos[rota], corpo)
        with engine.connect() as conexao:
            conexao.execute(
                text("UPDATE orcamentos SET status = 'APROVADO' WHERE id = :o"),
                {"o": c["alvo"]},
            )
            fio.start()
            assert esperar_bloqueio()
            conexao.commit()
        fio.join(timeout=30)

        assert resultado == {"status": 409}
        assert orcamento_no_banco(c["alvo"]) == {
            **orcamento_antes,
            "status": "APROVADO",
        }
        assert item_no_banco(c["item"]) == item_antes
