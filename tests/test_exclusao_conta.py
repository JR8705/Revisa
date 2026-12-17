import threading
from datetime import UTC, date, datetime, timedelta

import jwt
import pytest
from sqlalchemy import column, delete, func, insert, select, table, text
from sqlalchemy.orm import Session

from api.config import JWT_ALGORITMO, JWT_SECRET
from api.database import engine
from api.main import abrir_sessao, app, sessao_atual
from api.models import (
    ItemOrcamento,
    Manutencao,
    Oficina,
    Orcamento,
    Sessao,
    TokenRenovacao,
    Usuario,
    Veiculo,
)
from apoio import (
    APROVAR,
    SENHA,
    TOKENS_FORJADOS,
    cabecalho,
    esperar_bloqueio,
    id_do_token,
    sessao_do_token,
    tokens_forjados,
)

ROTA = "/usuarios/me"
SENHA_ERRADA = "senhaErrada123"
ALERTAS = table(
    "alertas",
    column("id"),
    column("id_orcamento"),
    column("id_item"),
    column("tipo"),
    column("severidade"),
    column("mensagem"),
)


def apagar(client, headers, corpo=None):
    if corpo is None:
        corpo = {"senha": SENHA}
    return client.request("DELETE", ROTA, json=corpo, headers=headers)


def entrar(client, email):
    r = client.post("/login", json={"email": email, "senha": SENHA})
    assert r.status_code == 200, r.text
    dados = r.json()
    dados["headers"] = {"Authorization": f"Bearer {dados['access_token']}"}
    return dados


def dados_da_conta(id_usuario):
    veiculos = select(Veiculo.id).where(Veiculo.id_usuario == id_usuario)
    orcamentos = select(Orcamento.id).where(Orcamento.id_veiculo.in_(veiculos))
    sessoes = select(Sessao.id).where(Sessao.id_usuario == id_usuario)
    contagens = {
        "usuarios": (Usuario, Usuario.id == id_usuario),
        "sessoes": (Sessao, Sessao.id_usuario == id_usuario),
        "tokens": (TokenRenovacao, TokenRenovacao.id_sessao.in_(sessoes)),
        "veiculos": (Veiculo, Veiculo.id_usuario == id_usuario),
        "oficinas": (Oficina, Oficina.id_usuario == id_usuario),
        "orcamentos": (Orcamento, Orcamento.id.in_(orcamentos)),
        "itens": (ItemOrcamento, ItemOrcamento.id_orcamento.in_(orcamentos)),
        "manutencoes": (Manutencao, Manutencao.id_orcamento.in_(orcamentos)),
        "alertas": (
            ALERTAS,
            ALERTAS.c.id_orcamento.in_(orcamentos)
            | ALERTAS.c.id_item.in_(
                select(ItemOrcamento.id).where(
                    ItemOrcamento.id_orcamento.in_(orcamentos)
                )
            ),
        ),
    }
    with Session(engine) as s:
        return {
            nome: s.scalar(select(func.count()).select_from(alvo).where(condicao))
            for nome, (alvo, condicao) in contagens.items()
        }


def ids_da_conta(id_usuario):
    veiculos = select(Veiculo.id).where(Veiculo.id_usuario == id_usuario)
    orcamentos = select(Orcamento.id).where(Orcamento.id_veiculo.in_(veiculos))
    itens = select(ItemOrcamento.id).where(ItemOrcamento.id_orcamento.in_(orcamentos))
    sessoes = select(Sessao.id).where(Sessao.id_usuario == id_usuario)
    consultas = {
        "usuarios": select(Usuario.id).where(Usuario.id == id_usuario),
        "sessoes": sessoes,
        "tokens": select(TokenRenovacao.id).where(
            TokenRenovacao.id_sessao.in_(sessoes)
        ),
        "veiculos": veiculos,
        "oficinas": select(Oficina.id).where(Oficina.id_usuario == id_usuario),
        "orcamentos": orcamentos,
        "itens": itens,
        "manutencoes": select(Manutencao.id).where(
            Manutencao.id_orcamento.in_(orcamentos)
        ),
        "alertas": select(ALERTAS.c.id).where(
            ALERTAS.c.id_orcamento.in_(orcamentos) | ALERTAS.c.id_item.in_(itens)
        ),
    }
    with Session(engine) as s:
        return {nome: s.scalars(c).all() for nome, c in consultas.items()}


def restantes(ids):
    tabelas = {
        "usuarios": Usuario.id,
        "sessoes": Sessao.id,
        "tokens": TokenRenovacao.id,
        "veiculos": Veiculo.id,
        "oficinas": Oficina.id,
        "orcamentos": Orcamento.id,
        "itens": ItemOrcamento.id,
        "manutencoes": Manutencao.id,
        "alertas": ALERTAS.c.id,
    }
    with Session(engine) as s:
        return {
            nome: s.scalar(select(func.count()).where(coluna.in_(ids[nome])))
            for nome, coluna in tabelas.items()
        }


def conta_vazia():
    return {
        nome: 0
        for nome in (
            "usuarios",
            "sessoes",
            "tokens",
            "veiculos",
            "oficinas",
            "orcamentos",
            "itens",
            "manutencoes",
            "alertas",
        )
    }


def conta_completa(client, fabrica):
    headers = fabrica.usuario()
    id_veiculo = fabrica.veiculo(headers)
    fabrica.veiculo(headers, placa="TST9Z99")
    id_aprovado = fabrica.orcamento(headers, id_veiculo)
    r = client.patch(
        f"/veiculos/{id_veiculo}/orcamentos/{id_aprovado}",
        json=APROVAR,
        headers=headers,
    )
    assert r.status_code == 200, r.text
    r = client.post(
        f"/veiculos/{id_veiculo}/orcamentos/{id_aprovado}/manutencao",
        json={"data": date.today().isoformat(), "km": 31000, "tipo": "PREVENTIVA"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    fabrica.orcamento(headers, id_veiculo)
    fabrica.orcamento(headers, id_veiculo, com_item=False)
    fabrica.oficina(headers, nome="Oficina Sem Orçamento")
    return headers


def test_apaga_a_conta_e_tudo_o_que_ela_tem(client, fabrica):
    headers = conta_completa(client, fabrica)
    outra_sessao = entrar(client, fabrica.emails[-1])
    id_usuario = id_do_token(headers)
    ids = ids_da_conta(id_usuario)
    assert all(ids[nome] for nome in ids if nome != "alertas"), ids

    r = apagar(client, headers)
    assert (r.status_code, r.content) == (204, b"")
    assert restantes(ids) == conta_vazia()
    assert dados_da_conta(id_usuario) == conta_vazia()

    assert client.get(ROTA, headers=outra_sessao["headers"]).status_code == 401
    r = client.post(
        "/login/renovar", json={"refresh_token": outra_sessao["refresh_token"]}
    )
    assert r.status_code == 401
    r = client.post("/login", json={"email": fabrica.emails[-1], "senha": SENHA})
    assert r.status_code == 401


def test_nao_mexe_nos_dados_de_outra_conta(client, fabrica):
    vizinho = conta_completa(client, fabrica)
    id_vizinho = id_do_token(vizinho)
    antes = dados_da_conta(id_vizinho)
    headers = conta_completa(client, fabrica)

    assert apagar(client, headers).status_code == 204
    assert dados_da_conta(id_vizinho) == antes
    assert client.get(ROTA, headers=vizinho).status_code == 200


def test_apaga_os_alertas_antigos_da_conta(client, fabrica):
    headers = fabrica.usuario()
    id_veiculo = fabrica.veiculo(headers)
    id_orcamento = fabrica.orcamento(headers, id_veiculo)
    vizinho = fabrica.usuario()
    id_orcamento_vizinho = fabrica.orcamento(vizinho, fabrica.veiculo(vizinho))
    with Session(engine) as s:
        id_item = s.scalar(
            select(ItemOrcamento.id).where(ItemOrcamento.id_orcamento == id_orcamento)
        )
        alerta = {
            "tipo": "VALOR_ZERADO",
            "severidade": "BAIXA",
            "mensagem": "alerta gravado antes da Fase 4",
        }
        s.execute(
            insert(ALERTAS),
            [
                {**alerta, "id_orcamento": id_orcamento, "id_item": None},
                {**alerta, "id_orcamento": id_orcamento_vizinho, "id_item": id_item},
            ],
        )
        s.commit()
    ids = ids_da_conta(id_do_token(headers))
    assert len(ids["alertas"]) == 2
    try:
        r = apagar(client, headers)
        assert r.status_code == 204, r.text
        assert restantes(ids) == conta_vazia()
        assert dados_da_conta(id_do_token(vizinho))["orcamentos"] == 1
    finally:
        with Session(engine) as s:
            s.execute(delete(ALERTAS).where(ALERTAS.c.id.in_(ids["alertas"])))
            s.commit()


def test_falha_do_banco_desfaz_tudo_com_409(client, fabrica, caplog):
    headers = conta_completa(client, fabrica)
    id_usuario = id_do_token(headers)
    vizinho = fabrica.usuario()
    id_veiculo_vizinho = fabrica.veiculo(vizinho)
    with Session(engine) as s:
        orcamento_cruzado = Orcamento(
            id_veiculo=id_veiculo_vizinho,
            id_oficina=fabrica.oficina_de(headers),
            data_emissao=date.today(),
            km=1000,
        )
        s.add(orcamento_cruzado)
        s.commit()
        id_cruzado = orcamento_cruzado.id
    antes = dados_da_conta(id_usuario)
    try:
        with caplog.at_level("WARNING", logger="revisa"):
            r = apagar(client, headers)
        assert r.status_code == 409, r.text
        assert r.json() == {
            "detail": "Não foi possível apagar a conta agora. Tente de novo."
        }
        assert dados_da_conta(id_usuario) == antes
        assert "DELETE /usuarios/me" in caplog.text
        assert SENHA not in caplog.text
    finally:
        with Session(engine) as s:
            s.execute(delete(Orcamento).where(Orcamento.id == id_cruzado))
            s.commit()


def test_senha_errada_403_sem_apagar_nada(client, fabrica):
    headers = conta_completa(client, fabrica)
    id_usuario = id_do_token(headers)
    antes = dados_da_conta(id_usuario)

    r = apagar(client, headers, {"senha": SENHA_ERRADA})
    assert (r.status_code, r.json()) == (403, {"detail": "Senha incorreta."})
    assert dados_da_conta(id_usuario) == antes
    assert client.get(ROTA, headers=headers).status_code == 200


def test_limite_de_senhas_erradas_por_conta(client, fabrica, monkeypatch):
    monkeypatch.setattr("api.main.LIMITE_EXCLUSAO_CONTA", 5)
    headers = fabrica.usuario()
    outra_conta = fabrica.usuario()
    id_usuario = id_do_token(headers)

    for _ in range(5):
        assert apagar(client, headers, {"senha": SENHA_ERRADA}).status_code == 403

    r = apagar(client, headers)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert dados_da_conta(id_usuario)["usuarios"] == 1

    outra_sessao = entrar(client, fabrica.emails[0])
    assert apagar(client, outra_sessao["headers"]).status_code == 429
    assert apagar(client, outra_conta).status_code == 204


def test_bloqueio_nao_confere_a_senha(client, fabrica, monkeypatch):
    monkeypatch.setattr("api.main.LIMITE_EXCLUSAO_CONTA", 1)
    headers = fabrica.usuario()
    conferidas = []
    monkeypatch.setattr(
        "api.main.verificar_senha", lambda *args: conferidas.append(args) or False
    )
    apagar(client, headers, {"senha": SENHA_ERRADA})
    assert apagar(client, headers).status_code == 429
    assert len(conferidas) == 1


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"senha": None},
        {"senha": 12345678},
        {"senha": "a" * 129},
        {"senha": SENHA, "id_usuario": 1},
        [SENHA],
    ],
    ids=["vazio", "nulo", "número", "longa", "campo extra", "lista"],
)
def test_corpo_invalido_422_sem_apagar_nada(client, fabrica, corpo):
    headers = fabrica.usuario()
    r = apagar(client, headers, corpo)
    assert r.status_code == 422, r.text
    assert SENHA not in r.text
    assert dados_da_conta(id_do_token(headers))["usuarios"] == 1


def test_sem_corpo_422(client, fabrica):
    headers = fabrica.usuario()
    r = client.request("DELETE", ROTA, headers=headers)
    assert r.status_code == 422
    assert dados_da_conta(id_do_token(headers))["usuarios"] == 1


@pytest.mark.parametrize("nome", TOKENS_FORJADOS)
def test_token_forjado_401_sem_apagar_nada(client, fabrica, nome):
    headers = fabrica.usuario()
    valor = tokens_forjados(headers)[nome]
    assert apagar(client, cabecalho(valor)).status_code == 401
    assert dados_da_conta(id_do_token(headers))["usuarios"] == 1


def test_token_com_a_sessao_de_outra_conta(client, fabrica):
    vitima = fabrica.usuario()
    intruso = fabrica.usuario()
    forjado = jwt.encode(
        {
            "sub": str(id_do_token(intruso)),
            "sid": sessao_do_token(vitima),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITMO,
    )
    assert apagar(client, {"Authorization": f"Bearer {forjado}"}).status_code == 401
    assert dados_da_conta(id_do_token(vitima))["usuarios"] == 1
    assert dados_da_conta(id_do_token(intruso))["usuarios"] == 1


def test_sessao_fechada_nao_apaga(client, fabrica):
    headers = fabrica.usuario()
    assert client.post("/logout", headers=headers).status_code == 204
    assert apagar(client, headers).status_code == 401
    assert dados_da_conta(id_do_token(headers))["usuarios"] == 1


def test_segunda_exclusao_com_o_mesmo_token(client, fabrica):
    headers = fabrica.usuario()
    assert apagar(client, headers).status_code == 204
    assert apagar(client, headers).status_code == 401


def test_email_volta_a_ficar_livre(client, fabrica):
    headers = fabrica.usuario()
    email = fabrica.emails[-1]
    assert apagar(client, headers).status_code == 204
    r = client.post("/usuarios", json={"nome": "Teste", "email": email, "senha": SENHA})
    assert r.status_code == 201, r.text
    assert r.json()["id"] != id_do_token(headers)


def apagar_em_paralelo(client, headers):
    resultado = {}

    def disparar():
        try:
            resultado["status"] = apagar(client, headers).status_code
        except Exception as erro:  # noqa: BLE001
            resultado["erro"] = type(erro).__name__

    return threading.Thread(target=disparar), resultado


def test_exclusao_espera_veiculo_sendo_cadastrado(client, fabrica):
    headers = fabrica.usuario()
    id_usuario = id_do_token(headers)
    fio, resultado = apagar_em_paralelo(client, headers)

    with engine.connect() as conexao:
        conexao.execute(
            text(
                "INSERT INTO veiculos (id_usuario, marca, modelo, combustivel, "
                "cilindrada, ano_fabricacao, ano_modelo, km_atual) "
                "VALUES (:id, 'Fiat', 'Argo', 'FLEX', 1.3, 2021, 2022, 0)"
            ),
            {"id": id_usuario},
        )
        fio.start()
        assert esperar_bloqueio()
        conexao.commit()
    fio.join(timeout=30)

    assert resultado == {"status": 204}
    assert dados_da_conta(id_usuario) == conta_vazia()


def test_exclusao_espera_orcamento_sendo_criado(client, fabrica):
    headers = fabrica.usuario()
    id_usuario = id_do_token(headers)
    id_veiculo = fabrica.veiculo(headers)
    id_oficina = fabrica.oficina_de(headers)
    fio, resultado = apagar_em_paralelo(client, headers)

    with engine.connect() as conexao:
        conexao.execute(
            text(
                "INSERT INTO orcamentos (id_veiculo, id_oficina, data_emissao, km) "
                "VALUES (:veiculo, :oficina, CURRENT_DATE, 1000)"
            ),
            {"veiculo": id_veiculo, "oficina": id_oficina},
        )
        fio.start()
        assert esperar_bloqueio()
        conexao.commit()
    fio.join(timeout=30)

    assert resultado == {"status": 204}
    assert dados_da_conta(id_usuario) == conta_vazia()


def test_orcamento_trava_o_veiculo_antes_da_oficina(client, fabrica):
    headers = fabrica.usuario()
    id_veiculo = fabrica.veiculo(headers)
    corpo = {
        "id_oficina": fabrica.oficina_de(headers),
        "data_emissao": date.today().isoformat(),
        "km": 1000,
    }
    resultado = {}

    def disparar():
        try:
            resultado["status"] = client.post(
                f"/veiculos/{id_veiculo}/orcamentos", json=corpo, headers=headers
            ).status_code
        except Exception as erro:  # noqa: BLE001
            resultado["erro"] = type(erro).__name__

    with engine.connect() as conexao:
        conexao.execute(
            text("SELECT id FROM veiculos WHERE id = :id FOR UPDATE"),
            {"id": id_veiculo},
        )
        fio = threading.Thread(target=disparar)
        fio.start()
        assert esperar_bloqueio()
        conexao.execute(text("DELETE FROM veiculos WHERE id = :id"), {"id": id_veiculo})
        conexao.commit()
    fio.join(timeout=30)

    assert resultado == {"status": 404}


def test_exclusao_espera_item_sendo_lancado(client, fabrica):
    headers = fabrica.usuario()
    id_usuario = id_do_token(headers)
    id_veiculo = fabrica.veiculo(headers)
    id_orcamento = fabrica.orcamento(headers, id_veiculo, com_item=False)
    fio, resultado = apagar_em_paralelo(client, headers)

    with engine.connect() as conexao:
        conexao.execute(
            text("SELECT id FROM orcamentos WHERE id = :id FOR UPDATE"),
            {"id": id_orcamento},
        )
        conexao.execute(
            text(
                "INSERT INTO itens_orcamento (id_orcamento, id_categoria, descricao, "
                "tipo, quantidade, valor_unitario) "
                "VALUES (:id, :categoria, 'Pastilha', 'PECA', 1, 10)"
            ),
            {"id": id_orcamento, "categoria": fabrica.id_categoria},
        )
        fio.start()
        assert esperar_bloqueio()
        conexao.commit()
    fio.join(timeout=30)

    assert resultado == {"status": 204}
    assert dados_da_conta(id_usuario) == conta_vazia()


def test_login_durante_a_exclusao_da_conta(client, fabrica):
    headers = fabrica.usuario()
    email = fabrica.emails[-1]
    id_usuario = id_do_token(headers)
    resultado = {}

    def disparar():
        try:
            resultado["status"] = client.post(
                "/login", json={"email": email, "senha": SENHA}
            ).status_code
        except Exception as erro:  # noqa: BLE001
            resultado["erro"] = type(erro).__name__

    with engine.connect() as conexao:
        conexao.execute(
            text("SELECT id FROM usuarios WHERE id = :id FOR UPDATE"),
            {"id": id_usuario},
        )
        fio = threading.Thread(target=disparar)
        fio.start()
        assert esperar_bloqueio()
        conexao.execute(text("DELETE FROM usuarios WHERE id = :id"), {"id": id_usuario})
        conexao.commit()
    fio.join(timeout=30)

    assert resultado == {"status": 401}
    assert dados_da_conta(id_usuario) == conta_vazia()


def test_exclusao_simultanea_da_mesma_conta(client, fabrica):
    headers = fabrica.usuario()
    id_usuario = id_do_token(headers)
    fio, resultado = apagar_em_paralelo(client, headers)

    with engine.connect() as conexao:
        conexao.execute(
            text("SELECT id FROM usuarios WHERE id = :id FOR UPDATE"),
            {"id": id_usuario},
        )
        fio.start()
        assert esperar_bloqueio()
        conexao.execute(text("DELETE FROM usuarios WHERE id = :id"), {"id": id_usuario})
        conexao.commit()
    fio.join(timeout=30)

    assert resultado == {"status": 401}


def test_conta_que_sumiu_depois_da_checagem_do_token(client):
    app.dependency_overrides[sessao_atual] = lambda: (2147483647, 2147483647)
    try:
        r = apagar(client, {"Authorization": "Bearer qualquer"})
    finally:
        app.dependency_overrides.pop(sessao_atual)
    assert (r.status_code, r.json()) == (401, {"detail": "Token inválido."})


def test_abrir_sessao_de_usuario_que_nao_existe():
    with Session(engine) as s:
        assert abrir_sessao(s, 2147483647) is None
        s.rollback()
