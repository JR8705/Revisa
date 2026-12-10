import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, update
from sqlalchemy.orm import Session

from api.database import engine
from api.enums import FontePrecoEnum
from api.models import PrecoReferencia, Usuario
from api.regras import inicio_janela
from apoio import (
    APROVAR,
    RECUSAR,
    TOKENS_FORJADOS,
    cabecalho,
    contar_itens,
    id_do_token,
    status_no_banco,
    tokens_forjados,
)

INEXISTENTE = 2147483647
CAMPOS_ITEM = {
    "id",
    "id_categoria",
    "descricao",
    "tipo",
    "quantidade",
    "valor_unitario",
    "subtotal",
    "comunidade",
    "mercado",
}
CORREIA = {
    "id_categoria": 13,
    "descricao": "Kit correia dentada",
    "tipo": "PECA",
    "quantidade": "1.00",
    "valor_unitario": "690.00",
}
CINCO = ["400.00", "420.00", "430.00", "450.00", "500.00"]
QUATRO = CINCO[:4]
CONTA_ANTIGA = timedelta(days=31)


def url(id_veiculo, id_orcamento):
    return f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/comparacao"


def modelo_unico():
    return f"Gol {uuid.uuid4().hex[:8]}"


def lancar(client, fabrica, headers, id_veiculo, itens, decisao=APROVAR, **orcamento):
    id_orcamento = fabrica.orcamento(headers, id_veiculo, com_item=False, **orcamento)
    for item in itens:
        r = fabrica.item(headers, id_veiculo, id_orcamento, item)
        assert r.status_code == 201, r.text
    if decisao:
        r = client.patch(
            f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}",
            json=decisao,
            headers=headers,
        )
        assert r.status_code == 200, r.text
    return id_orcamento


def envelhecer(headers, idade=CONTA_ANTIGA):
    with Session(engine) as s:
        s.execute(
            update(Usuario)
            .where(Usuario.id == id_do_token(headers))
            .values(criado_em=func.now() - idade)
        )
        s.commit()


def contribuir(
    client, fabrica, modelo, valores, item=CORREIA, idade=CONTA_ANTIGA, **veiculo
):
    for valor in valores:
        headers = fabrica.usuario()
        id_veiculo = fabrica.veiculo(headers, modelo=modelo, **veiculo)
        lancar(
            client, fabrica, headers, id_veiculo, [{**item, "valor_unitario": valor}]
        )
        envelhecer(headers, idade)


@pytest.fixture
def cenario(client, fabrica):
    modelo = modelo_unico()
    dono = fabrica.usuario()
    intruso = fabrica.usuario()
    veic_dono = fabrica.veiculo(dono, modelo=modelo)
    alvo = lancar(client, fabrica, dono, veic_dono, [CORREIA], decisao=None)
    return {
        "modelo": modelo,
        "dono": dono,
        "intruso": intruso,
        "veic_dono": veic_dono,
        "veic_dono_2": fabrica.veiculo(dono, modelo=modelo),
        "veic_intruso": fabrica.veiculo(intruso, modelo=modelo),
        "alvo": alvo,
    }


@pytest.fixture
def faixa_historico():
    with Session(engine) as s:
        faixa = PrecoReferencia(
            id_categoria=13,
            descricao="Kit correia (preço dos usuários)",
            valor_min=Decimal("1.00"),
            valor_max=Decimal("9999.00"),
            fonte=FontePrecoEnum.HISTORICO,
        )
        s.add(faixa)
        s.commit()
        id_faixa = faixa.id
    yield
    with Session(engine) as s:
        s.execute(delete(PrecoReferencia).where(PrecoReferencia.id == id_faixa))
        s.commit()


def comparar(client, c):
    r = client.get(url(c["veic_dono"], c["alvo"]), headers=c["dono"])
    assert r.status_code == 200, r.text
    [item] = r.json()
    return item


class TestComunidade:
    def test_cinco_usuarios_dao_a_mediana(self, client, fabrica, cenario):
        contribuir(client, fabrica, cenario["modelo"], CINCO)
        item = comparar(client, cenario)
        assert item["comunidade"] == {
            "mediana": "430.00",
            "usuarios": 5,
            "diferenca_percentual": "60.5",
        }
        assert item["mercado"] == {"valor_min": "350.00", "valor_max": "500.00"}
        assert item["valor_unitario"] == "690.00"

    def test_quatro_usuarios_nao_bastam(self, client, fabrica, cenario):
        contribuir(client, fabrica, cenario["modelo"], QUATRO)
        item = comparar(client, cenario)
        assert item["comunidade"] is None
        assert item["mercado"] == {"valor_min": "350.00", "valor_max": "500.00"}

    def test_cinco_contas_novas_nao_formam_referencia(self, client, fabrica, cenario):
        contribuir(client, fabrica, cenario["modelo"], CINCO, idade=timedelta(0))
        assert comparar(client, cenario)["comunidade"] is None

    @pytest.mark.parametrize(
        ("idade", "conta"),
        [
            (timedelta(0), False),
            (timedelta(days=30) - timedelta(minutes=1), False),
            (timedelta(days=30) + timedelta(minutes=1), True),
        ],
        ids=["nova", "quase-30-dias", "mais-de-30-dias"],
    )
    def test_so_conta_com_mais_de_30_dias(self, client, fabrica, cenario, idade, conta):
        c = cenario
        contribuir(client, fabrica, c["modelo"], QUATRO)
        contribuir(client, fabrica, c["modelo"], ["430.00"], idade=idade)
        assert (comparar(client, c)["comunidade"] is not None) is conta

    def test_dono_nao_conta_como_comunidade(self, client, fabrica, cenario):
        c = cenario
        envelhecer(c["dono"])
        contribuir(client, fabrica, c["modelo"], QUATRO)
        item_dono = {**CORREIA, "valor_unitario": "500.00"}
        lancar(client, fabrica, c["dono"], c["veic_dono_2"], [item_dono])
        assert comparar(client, c)["comunidade"] is None

    @pytest.mark.parametrize("decisao", [None, RECUSAR], ids=["pendente", "recusado"])
    def test_so_aprovado_conta(self, client, fabrica, cenario, decisao):
        c = cenario
        contribuir(client, fabrica, c["modelo"], QUATRO)
        headers = fabrica.usuario()
        envelhecer(headers)
        id_veiculo = fabrica.veiculo(headers, modelo=c["modelo"])
        lancar(client, fabrica, headers, id_veiculo, [CORREIA], decisao=decisao)
        assert comparar(client, c)["comunidade"] is None

    @pytest.mark.parametrize(
        ("dias_antes", "conta"), [(0, True), (1, False)], ids=["no-limite", "antes"]
    )
    def test_janela_de_24_meses(self, client, fabrica, cenario, dias_antes, conta):
        c = cenario
        contribuir(client, fabrica, c["modelo"], QUATRO)
        data = inicio_janela(date.today(), 24) - timedelta(days=dias_antes)
        headers = fabrica.usuario()
        envelhecer(headers)
        id_veiculo = fabrica.veiculo(headers, modelo=c["modelo"])
        lancar(
            client,
            fabrica,
            headers,
            id_veiculo,
            [CORREIA],
            data_emissao=data.isoformat(),
        )
        assert (comparar(client, c)["comunidade"] is not None) is conta

    @pytest.mark.parametrize(
        "diferente",
        [
            {"modelo": "Outro modelo"},
            {"marca": "Volkswagen"},
            {"combustivel": "GASOLINA"},
        ],
        ids=["modelo", "marca", "combustivel"],
    )
    def test_outro_carro_nao_conta(self, client, fabrica, cenario, diferente):
        c = cenario
        contribuir(client, fabrica, c["modelo"], QUATRO)
        dados = {"modelo": c["modelo"], **diferente}
        contribuir(client, fabrica, dados.pop("modelo"), ["430.00"], **dados)
        assert comparar(client, c)["comunidade"] is None

    def test_marca_e_modelo_normalizados(self, client, fabrica, cenario):
        c = cenario
        base = c["modelo"]
        variantes = [
            ("FIAT", base.upper()),
            ("fiat ", "  " + base.replace(" ", "   ") + " "),
            ("Fíat", base.replace("Gol", "Gól")),
            ("Fiat", base.replace("Gol", "GÓL")),
            ("FÍAT", base.replace("Gol", "gol")),
        ]
        for marca, modelo in variantes:
            contribuir(client, fabrica, modelo, ["430.00"], marca=marca)
        assert comparar(client, c)["comunidade"]["usuarios"] == 5

    def test_valor_zerado_nao_conta(self, client, fabrica, cenario):
        c = cenario
        contribuir(client, fabrica, c["modelo"], [*QUATRO, "0.00"])
        assert comparar(client, c)["comunidade"] is None

    def test_um_valor_por_usuario(self, client, fabrica, cenario):
        c = cenario
        contribuir(client, fabrica, c["modelo"], CINCO[:3])
        headers = fabrica.usuario()
        envelhecer(headers)
        id_veiculo = fabrica.veiculo(headers, modelo=c["modelo"])
        for valor in ["9000.00", "9000.00", "9000.00"]:
            item = {**CORREIA, "valor_unitario": valor}
            lancar(client, fabrica, headers, id_veiculo, [item])
        lancar(
            client,
            fabrica,
            headers,
            fabrica.veiculo(headers, modelo=c["modelo"]),
            [CORREIA],
        )
        assert comparar(client, c)["comunidade"] is None

    @pytest.mark.parametrize(
        ("id_categoria", "tipo"),
        [(28, "MAO_OBRA"), (29, "PECA")],
        ids=["mao-de-obra", "material-diverso"],
    )
    def test_categoria_generica_sem_referencia(
        self, client, fabrica, cenario, id_categoria, tipo
    ):
        c = cenario
        generico = {**CORREIA, "id_categoria": id_categoria, "tipo": tipo}
        contribuir(client, fabrica, c["modelo"], CINCO, item=generico)
        id_orcamento = lancar(
            client, fabrica, c["dono"], c["veic_dono"], [generico], decisao=None
        )
        r = client.get(url(c["veic_dono"], id_orcamento), headers=c["dono"])
        assert r.status_code == 200
        [item] = r.json()
        assert item["comunidade"] is None
        assert item["mercado"] is None

    def test_categoria_de_servico_tem_referencia(self, client, fabrica, cenario):
        c = cenario
        servico = {
            **CORREIA,
            "id_categoria": 33,
            "descricao": "Mão de obra freios",
            "tipo": "MAO_OBRA",
        }
        contribuir(client, fabrica, c["modelo"], CINCO, item=servico)
        id_orcamento = lancar(
            client, fabrica, c["dono"], c["veic_dono"], [servico], decisao=None
        )
        r = client.get(url(c["veic_dono"], id_orcamento), headers=c["dono"])
        assert r.status_code == 200
        [item] = r.json()
        assert item["comunidade"] == {
            "mediana": "430.00",
            "usuarios": 5,
            "diferenca_percentual": "60.5",
        }
        assert item["mercado"] is None

    def test_mercado_so_da_fonte_manual(self, client, cenario, faixa_historico):
        item = comparar(client, cenario)
        assert item["mercado"] == {"valor_min": "350.00", "valor_max": "500.00"}

    def test_resposta_sem_dado_dos_outros(self, client, fabrica, cenario):
        c = cenario
        segredo = f"SEGREDO-{uuid.uuid4().hex[:6]}"
        item = {**CORREIA, "descricao": segredo}
        contribuir(client, fabrica, c["modelo"], CINCO, item=item)
        r = client.get(url(c["veic_dono"], c["alvo"]), headers=c["dono"])
        [resposta] = r.json()
        assert set(resposta) == CAMPOS_ITEM
        assert set(resposta["comunidade"]) == {
            "mediana",
            "usuarios",
            "diferenca_percentual",
        }
        assert set(resposta["mercado"]) == {"valor_min", "valor_max"}
        assert segredo not in r.text
        for valor in ("400.00", "420.00", "450.00"):
            assert valor not in r.text

    def test_orcamento_vazio_lista_vazia(self, client, fabrica, cenario):
        c = cenario
        vazio = fabrica.orcamento(c["dono"], c["veic_dono"], com_item=False)
        r = client.get(url(c["veic_dono"], vazio), headers=c["dono"])
        assert r.status_code == 200
        assert r.json() == []

    def test_itens_na_ordem_do_orcamento(self, client, fabrica, cenario):
        c = cenario
        itens = [
            {**CORREIA, "id_categoria": 17, "descricao": "Bomba d'água"},
            CORREIA,
            {**CORREIA, "id_categoria": 28, "tipo": "MAO_OBRA"},
        ]
        id_orcamento = lancar(
            client, fabrica, c["dono"], c["veic_dono"], itens, decisao=None
        )
        r = client.get(url(c["veic_dono"], id_orcamento), headers=c["dono"])
        assert [i["id_categoria"] for i in r.json()] == [17, 13, 28]
        detalhe = client.get(
            f"/veiculos/{c['veic_dono']}/orcamentos/{id_orcamento}",
            headers=c["dono"],
        ).json()
        assert [i["id"] for i in r.json()] == [i["id"] for i in detalhe["itens"]]
        assert [i["subtotal"] for i in r.json()] == [
            i["subtotal"] for i in detalhe["itens"]
        ]

    def test_get_nao_muda_nada(self, client, cenario):
        c = cenario
        antes = (status_no_banco(c["alvo"]), contar_itens(c["alvo"]))
        for _ in range(3):
            client.get(url(c["veic_dono"], c["alvo"]), headers=c["dono"])
        assert (status_no_banco(c["alvo"]), contar_itens(c["alvo"])) == antes

    @pytest.mark.parametrize("metodo", ["PUT", "POST", "PATCH", "DELETE"])
    def test_outros_metodos_405(self, client, cenario, metodo):
        c = cenario
        r = client.request(metodo, url(c["veic_dono"], c["alvo"]), headers=c["dono"])
        assert r.status_code == 405
        assert contar_itens(c["alvo"]) == 1


class TestSeed:
    def test_seed_3_faixa_de_mercado(self, client, login_seed):
        r = client.get(url(1, 3), headers=login_seed("carlos.mendes@email.com"))
        assert r.status_code == 200
        por_item = {i["id"]: i for i in r.json()}
        assert por_item[10]["mercado"] == {"valor_min": "350.00", "valor_max": "500.00"}
        assert por_item[13]["mercado"] is None
        assert all(i["comunidade"] is None for i in r.json())


class TestIds:
    @pytest.mark.parametrize(
        ("valor", "esperado"),
        [
            ("0", 422),
            ("-1", 422),
            ("1.0", 404),
            ("1e3", 422),
            ("1 OR 1=1", 422),
            ("abc", 422),
            (str(2**31), 422),
            ("9" * 30, 422),
        ],
    )
    def test_id_adulterado_no_caminho(self, client, cenario, valor, esperado):
        c = cenario
        no_orcamento = client.get(url(c["veic_dono"], valor), headers=c["dono"])
        no_veiculo = client.get(url(valor, c["alvo"]), headers=c["dono"])
        assert no_orcamento.status_code == esperado
        assert no_veiculo.status_code == esperado


class TestPosse:
    def test_sem_token_401(self, client, cenario):
        assert client.get(url(cenario["veic_dono"], cenario["alvo"])).status_code == 401

    def test_404_identicos(self, client, cenario):
        c = cenario
        respostas = [
            client.get(url(c["veic_intruso"], INEXISTENTE), headers=c["intruso"]),
            client.get(url(c["veic_dono"], c["alvo"]), headers=c["intruso"]),
            client.get(url(c["veic_intruso"], c["alvo"]), headers=c["intruso"]),
            client.get(url(c["veic_dono_2"], c["alvo"]), headers=c["dono"]),
            client.get(url(INEXISTENTE, INEXISTENTE), headers=c["dono"]),
        ]
        assert {r.status_code for r in respostas} == {404}
        assert len({r.text for r in respostas}) == 1

    def test_intruso_nao_ve_orcamento_do_seed(self, client, cenario):
        r = client.get(url(1, 3), headers=cenario["intruso"])
        assert r.status_code == 404
        assert "correia" not in r.text.lower()

    @pytest.mark.parametrize("nome", TOKENS_FORJADOS)
    def test_token_forjado_401(self, client, cenario, nome):
        c = cenario
        valor = tokens_forjados(c["dono"])[nome]
        r = client.get(url(c["veic_dono"], c["alvo"]), headers=cabecalho(valor))
        assert r.status_code == 401
