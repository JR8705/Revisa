from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from api.database import engine
from api.enums import StatusOrcamentoEnum, TipoItemEnum
from api.models import ItemOrcamento, Orcamento
from apoio import (
    TOKENS_FORJADOS,
    cabecalho,
    contar_consultas,
    contar_itens,
    oficina_sem_dono,
    tokens_forjados,
)

INEXISTENTE = 2147483647


def corpo_orcamento(oficina, **mudancas):
    return {
        "id_oficina": oficina,
        "data_emissao": date.today().isoformat(),
        "km": 31000,
        **mudancas,
    }


def contar_orcamentos(id_veiculo):
    with Session(engine) as s:
        return s.scalar(
            select(func.count())
            .select_from(Orcamento)
            .where(Orcamento.id_veiculo == id_veiculo)
        )


def inserir_itens(id_orcamento, id_categoria):
    with Session(engine) as s:
        for descricao, tipo, quantidade, valor in [
            ("Peça A", TipoItemEnum.PECA, "2.50", "10.10"),
            ("Mão de obra", TipoItemEnum.MAO_OBRA, "1.00", "100.00"),
            ("Fluido", TipoItemEnum.PECA, "3.00", "33.33"),
        ]:
            s.add(
                ItemOrcamento(
                    id_orcamento=id_orcamento,
                    id_categoria=id_categoria,
                    descricao=descricao,
                    tipo=tipo,
                    quantidade=Decimal(quantidade),
                    valor_unitario=Decimal(valor),
                )
            )
        s.commit()


def oficina_no_banco(id_orcamento):
    with Session(engine) as s:
        return s.get(Orcamento, id_orcamento).id_oficina


def recusar_no_banco(id_orcamento):
    with Session(engine) as s:
        s.get(Orcamento, id_orcamento).status = StatusOrcamentoEnum.RECUSADO
        s.commit()


@pytest.fixture
def cenario(fabrica):
    dono = fabrica.usuario()
    intruso = fabrica.usuario()
    veic_a = fabrica.veiculo(dono)
    veic_b = fabrica.veiculo(dono)
    veic_c = fabrica.veiculo(intruso)
    return {
        "dono": dono,
        "intruso": intruso,
        "veic_a": veic_a,
        "veic_b": veic_b,
        "veic_c": veic_c,
        "orc_a": fabrica.orcamento(dono, veic_a, com_item=False),
        "oficina": fabrica.oficina_de(dono),
        "oficina_intruso": fabrica.oficina_de(intruso),
    }


class TestCriarOrcamento:
    def test_dono_cria(self, client, cenario):
        c = cenario
        r = client.post(
            f"/veiculos/{c['veic_a']}/orcamentos",
            json=corpo_orcamento(c["oficina"]),
            headers=c["dono"],
        )
        assert r.status_code == 201
        dados = r.json()
        assert dados["status"] == "PENDENTE"
        assert dados["id_veiculo"] == c["veic_a"]
        assert dados["id_oficina"] == c["oficina"]
        assert oficina_no_banco(dados["id"]) == c["oficina"]
        assert "criado_em" not in dados

    def test_sem_token(self, client, cenario):
        r = client.post(
            f"/veiculos/{cenario['veic_a']}/orcamentos",
            json=corpo_orcamento(cenario["oficina"]),
        )
        assert r.status_code == 401

    def test_intruso_no_veiculo_alheio(self, client, cenario):
        c = cenario
        antes = contar_orcamentos(c["veic_a"])
        alheio = client.post(
            f"/veiculos/{c['veic_a']}/orcamentos",
            json=corpo_orcamento(c["oficina_intruso"]),
            headers=c["intruso"],
        )
        inexistente = client.post(
            f"/veiculos/{INEXISTENTE}/orcamentos",
            json=corpo_orcamento(c["oficina_intruso"]),
            headers=c["intruso"],
        )
        assert alheio.status_code == inexistente.status_code == 404
        assert alheio.json() == inexistente.json()
        assert contar_orcamentos(c["veic_a"]) == antes

    def test_oficina_alheia_sem_dono_ou_inexistente_dao_o_mesmo_422(
        self, client, cenario
    ):
        c = cenario
        antes = contar_orcamentos(c["veic_a"])
        with oficina_sem_dono() as id_sem_dono:
            respostas = [
                client.post(
                    f"/veiculos/{c['veic_a']}/orcamentos",
                    json=corpo_orcamento(id_oficina),
                    headers=c["dono"],
                )
                for id_oficina in (c["oficina_intruso"], id_sem_dono, INEXISTENTE)
            ]
        assert {r.status_code for r in respostas} == {422}
        assert len({r.text for r in respostas}) == 1
        assert respostas[0].json()["detail"][0]["msg"] == "Oficina inválida."
        assert contar_orcamentos(c["veic_a"]) == antes

    def test_veiculo_alheio_vem_antes_da_oficina(self, client, cenario):
        c = cenario
        r = client.post(
            f"/veiculos/{c['veic_a']}/orcamentos",
            json=corpo_orcamento(INEXISTENTE),
            headers=c["intruso"],
        )
        assert r.status_code == 404

    @pytest.mark.parametrize(
        "mudancas",
        [
            {"id": 999},
            {"id_veiculo": 1},
            {"status": "APROVADO"},
            {"criado_em": "2020-01-01T00:00:00"},
            {"id_oficina": INEXISTENTE},
            {"id_oficina": 2**31},
            {"km": -1},
            {"km": 99999999999},
            {"data_emissao": (date.today() + timedelta(days=1)).isoformat()},
            {"data_emissao": "abc"},
        ],
        ids=lambda m: ",".join(f"{k}={v}" for k, v in m.items()),
    )
    def test_corpo_invalido_422(self, client, cenario, mudancas):
        c = cenario
        antes = contar_orcamentos(c["veic_a"])
        r = client.post(
            f"/veiculos/{c['veic_a']}/orcamentos",
            json=corpo_orcamento(c["oficina"], **mudancas),
            headers=c["dono"],
        )
        assert r.status_code == 422
        assert contar_orcamentos(c["veic_a"]) == antes

    def test_km_menor_que_km_atual_e_aceito(self, client, cenario):
        r = client.post(
            f"/veiculos/{cenario['veic_a']}/orcamentos",
            json=corpo_orcamento(cenario["oficina"], km=100),
            headers=cenario["dono"],
        )
        assert r.status_code == 201


class TestListarOrcamentos:
    def url(self, id_veiculo):
        return f"/veiculos/{id_veiculo}/orcamentos"

    def test_dono_lista_do_mais_recente_com_total(
        self, client, fabrica, cenario, id_categoria
    ):
        c = cenario
        ontem = (date.today() - timedelta(days=1)).isoformat()
        antigo = fabrica.orcamento(c["dono"], c["veic_a"], data_emissao=ontem)
        inserir_itens(antigo, id_categoria)
        novo = fabrica.orcamento(c["dono"], c["veic_a"])
        fabrica.orcamento(c["dono"], c["veic_b"])
        r = client.get(self.url(c["veic_a"]), headers=c["dono"])
        assert r.status_code == 200
        dados = r.json()
        assert [(o["id"], o["total"]) for o in dados] == [
            (novo, "21.00"),
            (c["orc_a"], "0.00"),
            (antigo, "246.24"),
        ]
        assert set(dados[0]) == {
            "id",
            "id_veiculo",
            "id_oficina",
            "data_emissao",
            "km",
            "status",
            "total",
        }

    def test_total_igual_ao_do_detalhe(self, client, fabrica, cenario, id_categoria):
        c = cenario
        inserir_itens(c["orc_a"], id_categoria)
        detalhe = client.get(
            f"/veiculos/{c['veic_a']}/orcamentos/{c['orc_a']}", headers=c["dono"]
        ).json()
        lista = client.get(self.url(c["veic_a"]), headers=c["dono"]).json()
        assert [o["total"] for o in lista] == [detalhe["total"]] == ["225.24"]

    def test_veiculo_sem_orcamento_lista_vazia(self, client, cenario):
        r = client.get(self.url(cenario["veic_b"]), headers=cenario["dono"])
        assert (r.status_code, r.json()) == (200, [])

    def test_consultas_nao_crescem_com_os_orcamentos(self, client, fabrica, cenario):
        c = cenario
        with contar_consultas() as com_um:
            client.get(self.url(c["veic_a"]), headers=c["dono"])
        for _ in range(3):
            fabrica.orcamento(c["dono"], c["veic_a"])
        with contar_consultas() as com_quatro:
            r = client.get(self.url(c["veic_a"]), headers=c["dono"])
        assert len(r.json()) == 4
        assert len(com_quatro) == len(com_um)

    def test_404_identicos(self, client, cenario):
        c = cenario
        alheio = client.get(self.url(c["veic_a"]), headers=c["intruso"])
        inexistente = client.get(self.url(INEXISTENTE), headers=c["intruso"])
        assert alheio.status_code == inexistente.status_code == 404
        assert alheio.json() == inexistente.json()

    @pytest.mark.parametrize("nome", TOKENS_FORJADOS)
    def test_token_forjado_401(self, client, cenario, nome):
        valor = tokens_forjados(cenario["dono"])[nome]
        r = client.get(self.url(cenario["veic_a"]), headers=cabecalho(valor))
        assert r.status_code == 401

    @pytest.mark.parametrize("id_veiculo", ["0", "-1", "abc", str(2**31)])
    def test_id_invalido_422(self, client, cenario, id_veiculo):
        r = client.get(self.url(id_veiculo), headers=cenario["dono"])
        assert r.status_code == 422


class TestOrcamentoComOficinaSemDono:
    def test_continua_listado_lido_e_editavel(self, client, fabrica, cenario):
        c = cenario
        with oficina_sem_dono() as id_sem_dono:
            with Session(engine) as s:
                antigo = Orcamento(
                    id_veiculo=c["veic_b"],
                    id_oficina=id_sem_dono,
                    data_emissao=date.today(),
                    km=31000,
                )
                s.add(antigo)
                s.commit()
                id_antigo = antigo.id
            try:
                base = f"/veiculos/{c['veic_b']}/orcamentos"
                lista = client.get(base, headers=c["dono"])
                detalhe = client.get(f"{base}/{id_antigo}", headers=c["dono"])
                item = fabrica.item(c["dono"], c["veic_b"], id_antigo)
                aprovado = client.patch(
                    f"{base}/{id_antigo}",
                    json={"status": "APROVADO"},
                    headers=c["dono"],
                )
            finally:
                with Session(engine) as s:
                    s.execute(
                        delete(ItemOrcamento).where(
                            ItemOrcamento.id_orcamento == id_antigo
                        )
                    )
                    s.execute(delete(Orcamento).where(Orcamento.id == id_antigo))
                    s.commit()
        assert [o["id_oficina"] for o in lista.json()] == [id_sem_dono]
        assert detalhe.status_code == 200
        assert item.status_code == 201
        assert aprovado.json()["status"] == "APROVADO"


class TestConsultarOrcamento:
    def test_dono_le_com_subtotais_e_total(self, client, cenario, id_categoria):
        c = cenario
        inserir_itens(c["orc_a"], id_categoria)
        r = client.get(
            f"/veiculos/{c['veic_a']}/orcamentos/{c['orc_a']}", headers=c["dono"]
        )
        assert r.status_code == 200
        dados = r.json()
        assert [i["subtotal"] for i in dados["itens"]] == ["25.25", "100.00", "99.99"]
        assert dados["total"] == "225.24"
        for campo in ("criado_em", "arquivo_url", "texto_extraido"):
            assert campo not in dados

    def test_sem_token(self, client, cenario):
        r = client.get(f"/veiculos/{cenario['veic_a']}/orcamentos/{cenario['orc_a']}")
        assert r.status_code == 401

    def test_404_identicos(self, client, cenario):
        c = cenario
        respostas = [
            client.get(
                f"/veiculos/{c['veic_a']}/orcamentos/{c['orc_a']}", headers=c["intruso"]
            ),
            client.get(
                f"/veiculos/{c['veic_c']}/orcamentos/{c['orc_a']}", headers=c["intruso"]
            ),
            client.get(
                f"/veiculos/{c['veic_b']}/orcamentos/{c['orc_a']}", headers=c["dono"]
            ),
            client.get(
                f"/veiculos/{INEXISTENTE}/orcamentos/{INEXISTENTE}", headers=c["dono"]
            ),
        ]
        assert {r.status_code for r in respostas} == {404}
        assert len({r.text for r in respostas}) == 1

    def test_id_invalido_422(self, client, cenario):
        r = client.get(
            f"/veiculos/{cenario['veic_a']}/orcamentos/abc", headers=cenario["dono"]
        )
        assert r.status_code == 422


class TestAdicionarItem:
    def url(self, id_veiculo, id_orcamento):
        return f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/itens"

    def test_dono_adiciona(self, fabrica, cenario):
        c = cenario
        r = fabrica.item(c["dono"], c["veic_a"], c["orc_a"])
        assert r.status_code == 201
        assert r.json()["subtotal"] == "21.00"
        assert "id_orcamento" not in r.json()

    def test_sem_token(self, client, fabrica, cenario):
        r = client.post(
            self.url(cenario["veic_a"], cenario["orc_a"]), json=fabrica.corpo_item()
        )
        assert r.status_code == 401

    def test_404_identicos_e_nada_gravado(self, fabrica, cenario):
        c = cenario
        antes = contar_itens(c["orc_a"])
        respostas = [
            fabrica.item(c["intruso"], c["veic_a"], c["orc_a"]),
            fabrica.item(c["intruso"], c["veic_c"], c["orc_a"]),
            fabrica.item(c["dono"], c["veic_b"], c["orc_a"]),
        ]
        assert {r.status_code for r in respostas} == {404}
        assert len({r.text for r in respostas}) == 1
        assert contar_itens(c["orc_a"]) == antes

    @pytest.mark.parametrize(
        "mudancas",
        [
            {"id": 999},
            {"id_orcamento": 1},
            {"subtotal": "1.00"},
            {"id_categoria": INEXISTENTE},
            {"id_categoria": 2**31},
            {"descricao": ""},
            {"descricao": "   "},
            {"descricao": "a" * 256},
            {"quantidade": "0"},
            {"quantidade": "-1"},
            {"quantidade": "inf"},
            {"quantidade": "NaN"},
            {"valor_unitario": "-1"},
            {"valor_unitario": "99999999999"},
        ],
        ids=lambda m: ",".join(f"{k}={str(v)[:10]}" for k, v in m.items()),
    )
    def test_corpo_invalido_422(self, fabrica, cenario, mudancas):
        c = cenario
        antes = contar_itens(c["orc_a"])
        corpo = fabrica.corpo_item(**mudancas)
        r = fabrica.item(c["dono"], c["veic_a"], c["orc_a"], corpo)
        assert r.status_code == 422
        assert contar_itens(c["orc_a"]) == antes

    def test_valor_zero_e_total_recalculado(self, client, fabrica, cenario):
        c = cenario
        assert fabrica.item(c["dono"], c["veic_a"], c["orc_a"]).status_code == 201
        corpo = fabrica.corpo_item(valor_unitario="0.00")
        r = fabrica.item(c["dono"], c["veic_a"], c["orc_a"], corpo)
        assert r.status_code == 201
        r = client.get(
            f"/veiculos/{c['veic_a']}/orcamentos/{c['orc_a']}", headers=c["dono"]
        )
        assert len(r.json()["itens"]) == 2
        assert r.json()["total"] == "21.00"

    def test_orcamento_recusado_409(self, fabrica, cenario):
        c = cenario
        recusar_no_banco(c["orc_a"])
        r = fabrica.item(c["dono"], c["veic_a"], c["orc_a"])
        assert r.status_code == 409
        assert contar_itens(c["orc_a"]) == 0
