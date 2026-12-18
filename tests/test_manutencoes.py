import threading
from datetime import date, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.database import engine
from api.enums import TipoManutencaoEnum
from api.models import Manutencao
from apoio import (
    APROVAR,
    RECUSAR,
    TOKENS_FORJADOS,
    apagar_usuario,
    cabecalho,
    esperar_bloqueio,
    status_no_banco,
    tokens_forjados,
)

HOJE = date.today()
EMISSAO = HOJE - timedelta(days=10)
KM_ORCAMENTO = 31000
CORPO = {"data": HOJE.isoformat(), "km": 31500, "tipo": "PREVENTIVA"}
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
MSG_NAO_APROVADO = "Só orçamento aprovado gera manutenção."
MSG_REPETIDA = "Este orçamento já tem manutenção registrada."


def url_criar(id_veiculo, id_orcamento):
    return f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/manutencao"


def url_listar(id_veiculo):
    return f"/veiculos/{id_veiculo}/manutencoes"


def manutencoes_no_banco(id_orcamento):
    with Session(engine) as s:
        return [
            (m.data, m.km, m.tipo.value, m.status.value)
            for m in s.scalars(
                select(Manutencao).where(Manutencao.id_orcamento == id_orcamento)
            )
        ]


def orcamento_aprovado(client, fabrica, headers, id_veiculo, **mudancas):
    id_orcamento = fabrica.orcamento(
        headers, id_veiculo, data_emissao=EMISSAO.isoformat(), **mudancas
    )
    r = client.patch(
        f"/veiculos/{id_veiculo}/orcamentos/{id_orcamento}",
        json=APROVAR,
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return id_orcamento


@pytest.fixture
def cenario(client, fabrica):
    dono = fabrica.usuario()
    intruso = fabrica.usuario()
    veic_dono = fabrica.veiculo(dono)
    veic_intruso = fabrica.veiculo(intruso)
    return {
        "dono": dono,
        "intruso": intruso,
        "veic_dono": veic_dono,
        "veic_dono_2": fabrica.veiculo(dono),
        "veic_intruso": veic_intruso,
        "alvo": orcamento_aprovado(client, fabrica, dono, veic_dono),
        "alvo_intruso": orcamento_aprovado(client, fabrica, intruso, veic_intruso),
    }


@pytest.fixture
def registrar(client, cenario):
    def post(corpo=None, id_orcamento=None, headers=None, id_veiculo=None):
        return client.post(
            url_criar(
                id_veiculo or cenario["veic_dono"], id_orcamento or cenario["alvo"]
            ),
            json=CORPO if corpo is None else corpo,
            headers=cenario["dono"] if headers is None else headers,
        )

    return post


class TestCriar:
    def test_dono_registra(self, cenario, registrar):
        r = registrar()
        assert r.status_code == 201, r.text
        dados = r.json()
        assert set(dados) == CAMPOS_RESPOSTA
        assert dados["id_orcamento"] == cenario["alvo"]
        assert (dados["data"], dados["km"], dados["tipo"], dados["status"]) == (
            CORPO["data"],
            CORPO["km"],
            "PREVENTIVA",
            "CONCLUIDA",
        )
        assert manutencoes_no_banco(cenario["alvo"]) == [
            (HOJE, 31500, "PREVENTIVA", "CONCLUIDA")
        ]

    def test_data_e_km_iguais_aos_do_orcamento(self, cenario, registrar):
        corpo = {"data": EMISSAO.isoformat(), "km": KM_ORCAMENTO, "tipo": "CORRETIVA"}
        assert registrar(corpo).status_code == 201
        assert manutencoes_no_banco(cenario["alvo"]) == [
            (EMISSAO, KM_ORCAMENTO, "CORRETIVA", "CONCLUIDA")
        ]

    def test_segunda_vez_409(self, cenario, registrar):
        assert registrar().status_code == 201
        outro = {"data": EMISSAO.isoformat(), "km": 40000, "tipo": "PREDITIVA"}
        r = registrar(outro)
        assert (r.status_code, r.json()["detail"]) == (409, MSG_REPETIDA)
        assert manutencoes_no_banco(cenario["alvo"]) == [
            (HOJE, 31500, "PREVENTIVA", "CONCLUIDA")
        ]

    @pytest.mark.parametrize("decisao", [None, RECUSAR], ids=["pendente", "recusado"])
    def test_orcamento_nao_aprovado_409(
        self, client, fabrica, cenario, registrar, decisao
    ):
        c = cenario
        id_orcamento = fabrica.orcamento(
            c["dono"], c["veic_dono"], data_emissao=EMISSAO.isoformat()
        )
        if decisao:
            r = client.patch(
                f"/veiculos/{c['veic_dono']}/orcamentos/{id_orcamento}",
                json=decisao,
                headers=c["dono"],
            )
            assert r.status_code == 200, r.text
        antes = status_no_banco(id_orcamento)
        r = registrar(id_orcamento=id_orcamento)
        assert (r.status_code, r.json()["detail"]) == (409, MSG_NAO_APROVADO)
        assert manutencoes_no_banco(id_orcamento) == []
        assert status_no_banco(id_orcamento) == antes


class TestCorpo:
    @pytest.mark.parametrize(
        "corpo",
        [
            {},
            {"km": 31500, "tipo": "PREVENTIVA"},
            {"data": HOJE.isoformat(), "tipo": "PREVENTIVA"},
            {"data": HOJE.isoformat(), "km": 31500},
            {**CORPO, "tipo": "preventiva"},
            {**CORPO, "tipo": "OUTRA"},
            {**CORPO, "tipo": None},
            {**CORPO, "tipo": "PREVENTIVA\u0000"},
            {**CORPO, "tipo": "A" * 100_000},
            {**CORPO, "km": -1},
            {**CORPO, "km": 6_000_001},
            {**CORPO, "km": 2**31},
            {**CORPO, "km": 31500.5},
            {**CORPO, "km": "abc"},
            {**CORPO, "km": None},
            {**CORPO, "data": (HOJE + timedelta(days=1)).isoformat()},
            {**CORPO, "data": "2026-13-01"},
            {**CORPO, "data": "ontem"},
            {**CORPO, "data": None},
            {**CORPO, "status": "EM_ANDAMENTO"},
            {**CORPO, "id_orcamento": 1},
            {**CORPO, "id": 999},
            {**CORPO, "km_atual": 99999},
            "PREVENTIVA",
            [CORPO],
        ],
        ids=lambda c: repr(c)[:50],
    )
    def test_corpo_invalido_422(self, cenario, registrar, corpo):
        assert registrar(corpo).status_code == 422
        assert manutencoes_no_banco(cenario["alvo"]) == []

    def test_data_anterior_a_emissao_422(self, cenario, registrar):
        corpo = {**CORPO, "data": (EMISSAO - timedelta(days=1)).isoformat()}
        r = registrar(corpo)
        assert r.status_code == 422
        assert r.json()["detail"][0]["loc"] == ["body", "data"]
        assert manutencoes_no_banco(cenario["alvo"]) == []

    def test_km_menor_que_o_do_orcamento_422(self, cenario, registrar):
        r = registrar({**CORPO, "km": KM_ORCAMENTO - 1})
        assert r.status_code == 422
        assert r.json()["detail"][0]["loc"] == ["body", "km"]
        assert manutencoes_no_banco(cenario["alvo"]) == []

    @pytest.mark.parametrize("valor", ["Infinity", "NaN", "-Infinity"])
    def test_json_com_infinity_cru_422(self, client, cenario, valor):
        c = cenario
        r = client.post(
            url_criar(c["veic_dono"], c["alvo"]),
            content=f'{{"data": "{HOJE.isoformat()}", "km": {valor}, "tipo": "PREVENTIVA"}}',
            headers={**c["dono"], "Content-Type": "application/json"},
        )
        assert r.status_code == 422
        assert manutencoes_no_banco(c["alvo"]) == []

    def test_formulario_422(self, client, cenario):
        c = cenario
        r = client.post(
            url_criar(c["veic_dono"], c["alvo"]), data=CORPO, headers=c["dono"]
        )
        assert r.status_code == 422
        assert manutencoes_no_banco(c["alvo"]) == []

    @pytest.mark.parametrize("metodo", ["GET", "PUT", "PATCH", "DELETE"])
    def test_outros_metodos_405(self, client, cenario, metodo):
        c = cenario
        r = client.request(
            metodo, url_criar(c["veic_dono"], c["alvo"]), json=CORPO, headers=c["dono"]
        )
        assert r.status_code == 405
        assert manutencoes_no_banco(c["alvo"]) == []


class TestIds:
    @pytest.mark.parametrize(
        ("valor", "esperado"),
        [
            ("0", 422),
            ("-1", 422),
            ("1.0", 404),
            ("1e3", 422),
            ("0x1", 422),
            ("1 OR 1=1", 422),
            ("abc", 422),
            (str(2**31), 422),
            (str(2**63), 422),
            ("9" * 30, 422),
        ],
    )
    def test_id_adulterado_no_caminho(self, client, cenario, valor, esperado):
        c = cenario
        respostas = [
            client.post(
                url_criar(c["veic_dono"], valor), json=CORPO, headers=c["dono"]
            ),
            client.post(url_criar(valor, c["alvo"]), json=CORPO, headers=c["dono"]),
            client.get(url_listar(valor), headers=c["dono"]),
        ]
        assert [r.status_code for r in respostas] == [esperado] * 3
        assert manutencoes_no_banco(c["alvo"]) == []


class TestPosse:
    def test_sem_token_401(self, client, cenario):
        c = cenario
        assert (
            client.post(url_criar(c["veic_dono"], c["alvo"]), json=CORPO).status_code
            == 401
        )
        assert client.get(url_listar(c["veic_dono"])).status_code == 401
        assert manutencoes_no_banco(c["alvo"]) == []

    def test_404_identicos_na_criacao(self, fabrica, cenario, registrar):
        c = cenario
        pendente = fabrica.orcamento(c["dono"], c["veic_dono"])
        intruso = c["intruso"]
        respostas = []
        for id_orcamento in (c["alvo"], pendente):
            respostas.append(registrar(None, id_orcamento, intruso))
            respostas.append(registrar(None, id_orcamento, intruso, c["veic_intruso"]))
        respostas.append(registrar(None, c["alvo"], c["dono"], c["veic_dono_2"]))
        respostas.append(registrar(None, c["alvo_intruso"], c["dono"]))
        respostas.append(
            registrar(None, c["alvo_intruso"], c["dono"], c["veic_intruso"])
        )
        respostas.append(registrar(None, 2147483647, intruso, c["veic_intruso"]))
        respostas.append(registrar(None, 2147483647, c["dono"], 2147483647))

        assert {r.status_code for r in respostas} == {404}
        assert len({r.text for r in respostas}) == 1
        for id_orcamento in (c["alvo"], pendente, c["alvo_intruso"]):
            assert manutencoes_no_banco(id_orcamento) == []

    def test_intruso_nao_registra_depois_do_dono(self, cenario, registrar):
        c = cenario
        assert registrar().status_code == 201
        r = registrar({**CORPO, "km": 99999}, headers=c["intruso"])
        assert r.status_code == 404
        assert manutencoes_no_banco(c["alvo"]) == [
            (HOJE, 31500, "PREVENTIVA", "CONCLUIDA")
        ]

    @pytest.mark.parametrize("nome", TOKENS_FORJADOS)
    def test_token_forjado_401(self, client, cenario, registrar, nome):
        valor = tokens_forjados(cenario["dono"])[nome]
        assert registrar(headers=cabecalho(valor)).status_code == 401
        r = client.get(url_listar(cenario["veic_dono"]), headers=cabecalho(valor))
        assert r.status_code == 401
        assert manutencoes_no_banco(cenario["alvo"]) == []

    def test_token_de_usuario_apagado_401(self, client, fabrica, cenario, registrar):
        apagado = fabrica.usuario()
        apagar_usuario(apagado)
        assert registrar(headers=apagado).status_code == 401
        assert (
            client.get(url_listar(cenario["veic_dono"]), headers=apagado).status_code
            == 401
        )


class TestListar:
    def test_lista_do_mais_recente_ao_mais_antigo(
        self, client, fabrica, cenario, registrar
    ):
        c = cenario
        segundo = orcamento_aprovado(client, fabrica, c["dono"], c["veic_dono"])
        terceiro = orcamento_aprovado(client, fabrica, c["dono"], c["veic_dono"])
        datas = {
            c["alvo"]: EMISSAO + timedelta(days=2),
            segundo: EMISSAO + timedelta(days=5),
            terceiro: EMISSAO + timedelta(days=2),
        }
        ids = {}
        for id_orcamento, data in datas.items():
            r = registrar({**CORPO, "data": data.isoformat()}, id_orcamento)
            assert r.status_code == 201, r.text
            ids[id_orcamento] = r.json()["id"]

        r = client.get(url_listar(c["veic_dono"]), headers=c["dono"])
        assert r.status_code == 200
        assert [m["id"] for m in r.json()] == [
            ids[segundo],
            ids[terceiro],
            ids[c["alvo"]],
        ]
        assert all(set(m) == CAMPOS_RESPOSTA for m in r.json())

    def test_cada_veiculo_so_ve_as_suas(self, client, cenario, registrar):
        c = cenario
        assert registrar().status_code == 201
        assert (
            registrar(
                None, c["alvo_intruso"], c["intruso"], c["veic_intruso"]
            ).status_code
            == 201
        )

        do_dono = client.get(url_listar(c["veic_dono"]), headers=c["dono"]).json()
        do_intruso = client.get(
            url_listar(c["veic_intruso"]), headers=c["intruso"]
        ).json()
        assert [m["id_orcamento"] for m in do_dono] == [c["alvo"]]
        assert [m["id_orcamento"] for m in do_intruso] == [c["alvo_intruso"]]

        r = client.get(url_listar(c["veic_dono_2"]), headers=c["dono"])
        assert (r.status_code, r.json()) == (200, [])

    def test_404_identicos_na_listagem(self, client, cenario, registrar):
        c = cenario
        assert registrar().status_code == 201
        respostas = [
            client.get(url_listar(c["veic_dono"]), headers=c["intruso"]),
            client.get(url_listar(c["veic_dono_2"]), headers=c["intruso"]),
            client.get(url_listar(c["veic_intruso"]), headers=c["dono"]),
            client.get(url_listar(2147483647), headers=c["dono"]),
        ]
        assert {r.status_code for r in respostas} == {404}
        assert len({r.text for r in respostas}) == 1


@pytest.mark.lento
def test_registro_trava_o_veiculo_antes_do_orcamento(client, cenario, registrar):
    c = cenario
    resultado = {}

    def disparar():
        try:
            resultado["status"] = registrar().status_code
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
        conexao.execute(text("SET LOCAL lock_timeout = '5s'"))
        conexao.execute(
            text("SELECT id FROM orcamentos WHERE id = :id FOR UPDATE"),
            {"id": c["alvo"]},
        )
        for comando in (
            "DELETE FROM manutencoes WHERE id_veiculo = :veiculo",
            "DELETE FROM itens_orcamento WHERE id_orcamento = :orcamento",
            "DELETE FROM orcamentos WHERE id = :orcamento",
            "DELETE FROM veiculos WHERE id = :veiculo",
        ):
            conexao.execute(
                text(comando), {"veiculo": c["veic_dono"], "orcamento": c["alvo"]}
            )
        conexao.commit()
    fio.join(timeout=30)

    assert resultado == {"status": 404}
    assert manutencoes_no_banco(c["alvo"]) == []


@pytest.mark.lento
def test_rajada_registra_uma_vez(client, fabrica, cenario, registrar):
    c = cenario
    rodadas = 10
    simultaneas = 5
    for _ in range(rodadas):
        id_orcamento = orcamento_aprovado(client, fabrica, c["dono"], c["veic_dono"])
        largada = threading.Barrier(simultaneas)
        resultados = []

        def disparar(id_orcamento=id_orcamento, largada=largada, resultados=resultados):
            largada.wait()
            resultados.append(registrar(id_orcamento=id_orcamento).status_code)

        fios = [threading.Thread(target=disparar) for _ in range(simultaneas)]
        for fio in fios:
            fio.start()
        for fio in fios:
            fio.join()
        assert sorted(resultados) == [201] + [409] * (simultaneas - 1), resultados
        assert len(manutencoes_no_banco(id_orcamento)) == 1


def test_banco_recusa_km_negativo(cenario):
    with Session(engine) as s:
        s.add(
            Manutencao(
                id_veiculo=cenario["veic_dono"],
                id_orcamento=cenario["alvo"],
                data=HOJE,
                km=-1,
                tipo=TipoManutencaoEnum.PREVENTIVA,
            )
        )
        with pytest.raises(IntegrityError, match="ck_manutencoes_km"):
            s.commit()
    assert manutencoes_no_banco(cenario["alvo"]) == []
