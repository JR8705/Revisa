import hashlib
import re
import threading
import time
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from api.config import JWT_ALGORITMO, JWT_SECRET
from api.database import engine
from api.models import Sessao, TokenRenovacao
from api.regras import prazo_sem_uso, sessao_aberta
from apoio import (
    SENHA,
    TOKENS_FORJADOS,
    apagar_usuario,
    cabecalho,
    id_do_token,
    sessao_do_token,
    tokens_forjados,
)

FORMATO = re.compile(r"^[A-Za-z0-9_-]{43}$")
INVALIDA = {"detail": "Sessão inválida."}


@pytest.fixture
def conta(fabrica):
    fabrica.usuario()
    return fabrica.emails[-1]


def entrar(client, email):
    r = client.post("/login", json={"email": email, "senha": SENHA})
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    dados = r.json()
    dados["headers"] = {"Authorization": f"Bearer {dados['access_token']}"}
    return dados


def renovar(client, token):
    return client.post("/login/renovar", json={"refresh_token": token})


def sessao(id_sessao):
    with Session(engine) as s:
        return s.get(Sessao, id_sessao)


def tokens(id_sessao):
    with Session(engine) as s:
        return s.scalars(
            select(TokenRenovacao)
            .where(TokenRenovacao.id_sessao == id_sessao)
            .order_by(TokenRenovacao.id)
        ).all()


def sessoes_do_usuario(id_usuario):
    with Session(engine) as s:
        return s.scalars(
            select(Sessao.id).where(Sessao.id_usuario == id_usuario).order_by(Sessao.id)
        ).all()


def mudar_prazos(id_sessao, **valores):
    with Session(engine) as s:
        s.execute(update(Sessao).where(Sessao.id == id_sessao).values(**valores))
        s.commit()


def perto(a, b):
    return abs(a - b) < timedelta(minutes=1)


def me(client, headers):
    return client.get("/usuarios/me", headers=headers).status_code


def test_login_devolve_os_dois_tokens_e_guarda_so_o_hash(client, conta):
    dados = entrar(client, conta)
    assert dados["token_type"] == "bearer"  # noqa: S105
    assert dados["expires_in"] == 15 * 60
    assert FORMATO.match(dados["refresh_token"])
    payload = jwt.decode(dados["access_token"], JWT_SECRET, algorithms=[JWT_ALGORITMO])
    assert perto(
        datetime.fromtimestamp(payload["exp"], UTC),
        datetime.now(UTC) + timedelta(minutes=15),
    )

    s = sessao(sessao_do_token(dados["headers"]))
    agora = datetime.now(UTC)
    assert s.id_usuario == id_do_token(dados["headers"])
    assert s.revogada_em is None
    assert perto(s.expira_em, agora + timedelta(days=30))
    assert perto(s.expira_maximo_em, agora + timedelta(days=90))

    (token,) = tokens(s.id)
    esperado = hashlib.sha256(dados["refresh_token"].encode()).hexdigest()
    assert token.hash == esperado
    assert token.usado_em is None
    with Session(engine) as banco:
        puro = select(func.count()).where(TokenRenovacao.hash == dados["refresh_token"])
        assert banco.scalar(puro) == 0


def test_renovar_devolve_par_novo_e_gasta_o_antigo(client, conta):
    dados = entrar(client, conta)
    r = renovar(client, dados["refresh_token"])
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    novo = r.json()
    assert novo["refresh_token"] != dados["refresh_token"]
    assert FORMATO.match(novo["refresh_token"])
    headers_novos = {"Authorization": f"Bearer {novo['access_token']}"}
    assert sessao_do_token(headers_novos) == sessao_do_token(dados["headers"])
    assert me(client, headers_novos) == 200

    antigo, atual = tokens(sessao_do_token(dados["headers"]))
    assert antigo.usado_em is not None
    assert atual.usado_em is None
    assert atual.hash == hashlib.sha256(novo["refresh_token"].encode()).hexdigest()


def test_renovar_empurra_o_prazo_sem_uso(client, conta):
    dados = entrar(client, conta)
    id_sessao = sessao_do_token(dados["headers"])
    mudar_prazos(id_sessao, expira_em=datetime.now(UTC) + timedelta(days=1))
    teto = sessao(id_sessao).expira_maximo_em
    assert renovar(client, dados["refresh_token"]).status_code == 200
    depois = sessao(id_sessao)
    assert perto(depois.expira_em, datetime.now(UTC) + timedelta(days=30))
    assert depois.expira_maximo_em == teto


def test_renovar_nao_passa_do_teto(client, conta):
    dados = entrar(client, conta)
    id_sessao = sessao_do_token(dados["headers"])
    teto = datetime.now(UTC) + timedelta(hours=1)
    mudar_prazos(id_sessao, expira_em=teto, expira_maximo_em=teto)
    assert renovar(client, dados["refresh_token"]).status_code == 200
    assert sessao(id_sessao).expira_em == teto


def test_reuso_fecha_a_sessao_inteira(client, conta):
    dados = entrar(client, conta)
    id_sessao = sessao_do_token(dados["headers"])
    novo = renovar(client, dados["refresh_token"]).json()

    r = renovar(client, dados["refresh_token"])
    assert (r.status_code, r.json()) == (401, INVALIDA)
    assert sessao(id_sessao).revogada_em is not None

    assert renovar(client, novo["refresh_token"]).status_code == 401
    headers_novos = {"Authorization": f"Bearer {novo['access_token']}"}
    assert me(client, headers_novos) == 401
    assert me(client, dados["headers"]) == 401


def test_reuso_vai_para_o_log_sem_o_token(client, conta, caplog):
    dados = entrar(client, conta)
    novo = renovar(client, dados["refresh_token"]).json()
    with caplog.at_level("WARNING", logger="revisa"):
        renovar(client, dados["refresh_token"])
    id_sessao = sessao_do_token(dados["headers"])
    assert f"sessão {id_sessao} revogada" in caplog.text
    assert dados["refresh_token"] not in caplog.text
    assert novo["refresh_token"] not in caplog.text
    assert conta not in caplog.text


def test_reuso_nao_derruba_outra_sessao(client, conta):
    roubada = entrar(client, conta)
    outra = entrar(client, conta)
    renovar(client, roubada["refresh_token"])
    renovar(client, roubada["refresh_token"])
    assert me(client, outra["headers"]) == 200
    assert renovar(client, outra["refresh_token"]).status_code == 200


def test_logout_fecha_a_sessao_na_hora(client, conta):
    dados = entrar(client, conta)
    id_sessao = sessao_do_token(dados["headers"])
    r = client.post("/logout", headers=dados["headers"])
    assert (r.status_code, r.content) == (204, b"")
    assert sessao(id_sessao).revogada_em is not None
    assert me(client, dados["headers"]) == 401
    assert renovar(client, dados["refresh_token"]).json() == INVALIDA
    assert client.post("/logout", headers=dados["headers"]).status_code == 401


def test_logout_nao_derruba_outras_sessoes(client, conta, fabrica):
    celular = entrar(client, conta)
    computador = entrar(client, conta)
    outro_usuario = fabrica.usuario()
    assert client.post("/logout", headers=celular["headers"]).status_code == 204
    assert me(client, computador["headers"]) == 200
    assert renovar(client, computador["refresh_token"]).status_code == 200
    assert me(client, outro_usuario) == 200


@pytest.mark.parametrize("nome", TOKENS_FORJADOS)
def test_logout_com_token_forjado(client, conta, nome):
    dados = entrar(client, conta)
    valor = tokens_forjados(dados["headers"])[nome]
    r = client.post("/logout", headers=cabecalho(valor))
    assert r.status_code == 401
    assert sessao(sessao_do_token(dados["headers"])).revogada_em is None


def test_sessao_de_outro_usuario_no_token(client, conta, fabrica):
    dados = entrar(client, conta)
    intruso = fabrica.usuario()
    forjado = jwt.encode(
        {
            "sub": str(id_do_token(intruso)),
            "sid": sessao_do_token(dados["headers"]),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITMO,
    )
    headers = {"Authorization": f"Bearer {forjado}"}
    assert me(client, headers) == 401
    assert client.post("/logout", headers=headers).status_code == 401
    assert sessao(sessao_do_token(dados["headers"])).revogada_em is None


def test_sessao_vencida_por_falta_de_uso(client, conta):
    dados = entrar(client, conta)
    id_sessao = sessao_do_token(dados["headers"])
    mudar_prazos(id_sessao, expira_em=datetime.now(UTC) - timedelta(seconds=1))
    assert me(client, dados["headers"]) == 401
    r = renovar(client, dados["refresh_token"])
    assert (r.status_code, r.json()) == (401, INVALIDA)
    assert tokens(id_sessao)[0].usado_em is None


def test_usuario_apagado_leva_as_sessoes(client, conta):
    dados = entrar(client, conta)
    id_usuario = id_do_token(dados["headers"])
    id_sessao = sessao_do_token(dados["headers"])
    apagar_usuario(dados["headers"])
    assert sessoes_do_usuario(id_usuario) == []
    assert tokens(id_sessao) == []
    assert renovar(client, dados["refresh_token"]).status_code == 401


def test_limite_de_dez_sessoes_fecha_a_mais_antiga(client, conta):
    logins = [entrar(client, conta) for _ in range(11)]
    id_usuario = id_do_token(logins[0]["headers"])
    ids = [sessao_do_token(d["headers"]) for d in logins]
    assert sessoes_do_usuario(id_usuario) == ids[1:]
    assert me(client, logins[0]["headers"]) == 401
    assert renovar(client, logins[0]["refresh_token"]).status_code == 401
    assert me(client, logins[1]["headers"]) == 200
    assert me(client, logins[-1]["headers"]) == 200


def test_login_apaga_as_sessoes_fechadas(client, conta):
    saiu = entrar(client, conta)
    venceu = entrar(client, conta)
    client.post("/logout", headers=saiu["headers"])
    mudar_prazos(
        sessao_do_token(venceu["headers"]),
        expira_em=datetime.now(UTC) - timedelta(seconds=1),
    )
    nova = entrar(client, conta)
    restantes = sessoes_do_usuario(id_do_token(nova["headers"]))
    assert sessao_do_token(saiu["headers"]) not in restantes
    assert sessao_do_token(venceu["headers"]) not in restantes
    assert sessao_do_token(nova["headers"]) in restantes
    assert len(restantes) == 2


@pytest.mark.lento
def test_rajada_de_renovacao_com_o_mesmo_token(client, conta):
    duplas = 0
    rodadas = 10
    for _ in range(rodadas):
        dados = entrar(client, conta)
        largada = threading.Barrier(2)
        resultados = []

        def disparar(
            token=dados["refresh_token"], largada=largada, resultados=resultados
        ):
            largada.wait()
            resultados.append(renovar(client, token).status_code)

        fios = [threading.Thread(target=disparar) for _ in range(2)]
        for fio in fios:
            fio.start()
        for fio in fios:
            fio.join()
        assert sorted(resultados) == [200, 401], resultados
        assert sessao(sessao_do_token(dados["headers"])).revogada_em is not None
        duplas += resultados.count(200) == 2
    assert duplas == 0, f"{duplas} de {rodadas} rodadas renovaram duas vezes"


def test_token_desconhecido_tem_a_mesma_resposta_do_reusado(client, conta):
    dados = entrar(client, conta)
    renovar(client, dados["refresh_token"])
    reusado = renovar(client, dados["refresh_token"])
    desconhecido = renovar(client, "A" * 43)
    assert reusado.status_code == desconhecido.status_code == 401
    assert reusado.json() == desconhecido.json() == INVALIDA


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"refresh_token": None},
        {"refresh_token": 42},
        {"refresh_token": "A" * 42},
        {"refresh_token": "A" * 44},
        {"refresh_token": "A" * 42 + "+"},
        {"refresh_token": "A" * 42 + "\x00"},
        {"refresh_token": "A" * 42 + "ç"},
        {"refresh_token": "A" * 100_000},
        {"refresh_token": "A" * 43, "id_usuario": 1},
    ],
    ids=[
        "vazio",
        "nulo",
        "número",
        "curto",
        "longo",
        "caractere fora do formato",
        "byte nulo",
        "acento",
        "gigante",
        "campo extra",
    ],
)
def test_renovacao_com_corpo_invalido_422(client, conta, corpo):
    dados = entrar(client, conta)
    r = client.post("/login/renovar", json=corpo)
    assert r.status_code == 422, r.text
    assert tokens(sessao_do_token(dados["headers"]))[0].usado_em is None


def test_token_de_acesso_nao_serve_para_renovar(client, conta):
    dados = entrar(client, conta)
    assert renovar(client, dados["access_token"]).status_code == 422


def test_token_de_renovacao_nao_serve_como_acesso(client, conta):
    dados = entrar(client, conta)
    headers = {"Authorization": f"Bearer {dados['refresh_token']}"}
    assert me(client, headers) == 401


def test_limite_de_tentativas_na_renovacao(client, conta, monkeypatch):
    monkeypatch.setattr("api.main.LIMITE_RENOVACAO_IP", 3)
    dados = entrar(client, conta)
    token = dados["refresh_token"]
    for _ in range(5):
        r = renovar(client, token)
        assert r.status_code == 200, r.text
        token = r.json()["refresh_token"]
    for _ in range(3):
        assert renovar(client, "B" * 43).status_code == 401
    r = renovar(client, token)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert tokens(sessao_do_token(dados["headers"]))[-1].usado_em is None


def test_sessao_aberta():
    agora = datetime.now(UTC)
    depois = agora + timedelta(seconds=1)
    assert sessao_aberta(None, depois, agora)
    assert not sessao_aberta(None, agora, agora)
    assert not sessao_aberta(agora, depois, agora)


def test_prazo_sem_uso():
    agora = datetime.now(UTC)
    longe = agora + timedelta(days=90)
    perto_do_teto = agora + timedelta(days=2)
    assert prazo_sem_uso(agora, longe, 30) == agora + timedelta(days=30)
    assert prazo_sem_uso(agora, perto_do_teto, 30) == perto_do_teto


def esperar_bloqueio():
    with engine.connect() as conexao:
        for _ in range(100):
            esperando = conexao.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            )
            conexao.rollback()
            if esperando:
                return True
            time.sleep(0.05)
    return False


def test_renovacao_enquanto_o_login_apaga_a_sessao(client, conta):
    dados = entrar(client, conta)
    id_sessao = sessao_do_token(dados["headers"])
    resultado = {}

    def disparar():
        try:
            resultado["status"] = renovar(client, dados["refresh_token"]).status_code
        except Exception as erro:  # noqa: BLE001
            resultado["erro"] = type(erro).__name__

    with engine.connect() as conexao:
        conexao.execute(
            text("SELECT id FROM sessoes WHERE id = :id FOR UPDATE"), {"id": id_sessao}
        )
        fio = threading.Thread(target=disparar)
        fio.start()
        assert esperar_bloqueio()
        conexao.execute(text("DELETE FROM sessoes WHERE id = :id"), {"id": id_sessao})
        conexao.commit()
    fio.join(timeout=30)
    assert resultado == {"status": 401}
    assert sessao(id_sessao) is None


def test_login_espera_outro_login_da_mesma_conta(client, conta):
    id_usuario = id_do_token(entrar(client, conta)["headers"])
    resultado = {}

    def disparar():
        resultado["status"] = client.post(
            "/login", json={"email": conta, "senha": SENHA}
        ).status_code

    with engine.connect() as conexao:
        conexao.execute(
            text("SELECT id FROM usuarios WHERE id = :id FOR NO KEY UPDATE"),
            {"id": id_usuario},
        )
        fio = threading.Thread(target=disparar)
        fio.start()
        bloqueou = esperar_bloqueio()
        conexao.commit()
    fio.join(timeout=30)
    assert bloqueou
    assert resultado == {"status": 200}
