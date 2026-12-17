import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.orm import Session

from api.config import JWT_ALGORITMO, JWT_SECRET
from api.database import engine
from api.models import ItemOrcamento, Oficina, Orcamento, Usuario

SENHA = "senhaSegura123"
OFICINA_VALIDA = {
    "nome": "Oficina Teste",
    "cidade": "Campinas",
    "telefone": "(19) 3201-1001",
}
APROVAR = {"status": "APROVADO"}
RECUSAR = {"status": "RECUSADO"}
VEICULO_VALIDO = {
    "marca": "Fiat",
    "modelo": "Argo",
    "motor": "Firefly",
    "placa": "TST1A23",
    "combustivel": "FLEX",
    "cilindrada": "1.3",
    "turbo": False,
    "ano_fabricacao": 2021,
    "ano_modelo": 2022,
    "km_atual": 30000,
}


def token_de(headers):
    return headers["Authorization"].removeprefix("Bearer ")


def payload_de(headers):
    return jwt.decode(token_de(headers), JWT_SECRET, algorithms=[JWT_ALGORITMO])


def id_do_token(headers):
    return int(payload_de(headers)["sub"])


def sessao_do_token(headers):
    return payload_de(headers)["sid"]


def cabecalho(valor):
    return {} if valor is None else {"Authorization": valor}


def apagar_usuario(headers):
    with Session(engine) as s:
        s.execute(delete(Usuario).where(Usuario.id == id_do_token(headers)))
        s.commit()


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


@contextmanager
def contar_consultas():
    consultas = []

    def anotar(conexao, cursor, comando, *args):
        consultas.append(comando)

    event.listen(engine, "before_cursor_execute", anotar)
    try:
        yield consultas
    finally:
        event.remove(engine, "before_cursor_execute", anotar)


@contextmanager
def oficina_sem_dono():
    with Session(engine) as s:
        oficina = Oficina(nome="Oficina Antiga Sem Dono")
        s.add(oficina)
        s.commit()
        id_oficina = oficina.id
    try:
        yield id_oficina
    finally:
        with Session(engine) as s:
            orcamentos = select(Orcamento.id).where(Orcamento.id_oficina == id_oficina)
            s.execute(
                delete(ItemOrcamento).where(ItemOrcamento.id_orcamento.in_(orcamentos))
            )
            s.execute(delete(Orcamento).where(Orcamento.id_oficina == id_oficina))
            s.execute(delete(Oficina).where(Oficina.id == id_oficina))
            s.commit()


def status_no_banco(id_orcamento):
    with Session(engine) as s:
        return s.get(Orcamento, id_orcamento).status.value


def contar_itens(id_orcamento):
    with Session(engine) as s:
        return s.scalar(
            select(func.count())
            .select_from(ItemOrcamento)
            .where(ItemOrcamento.id_orcamento == id_orcamento)
        )


def tokens_forjados(headers_validos):
    id_usuario = str(id_do_token(headers_validos))
    sid = sessao_do_token(headers_validos)
    validade = datetime.now(UTC) + timedelta(minutes=30)
    token = token_de(headers_validos)
    meio = len(token) // 2
    trocado = token[:meio] + ("A" if token[meio] != "A" else "B") + token[meio + 1 :]

    def assinar(payload, chave=JWT_SECRET, alg="HS256"):
        return "Bearer " + jwt.encode(payload, chave, algorithm=alg)

    return {
        "sem cabeçalho": None,
        "texto qualquer": "Bearer TOKEN",
        "sem a palavra Bearer": token,
        "um caractere trocado": "Bearer " + trocado,
        "assinatura cortada": "Bearer " + token[:-5],
        "chave errada": assinar(
            {"sub": id_usuario, "sid": sid, "exp": validade}, "x" * 40
        ),
        "alg none": assinar(
            {"sub": id_usuario, "sid": sid, "exp": validade}, None, "none"
        ),
        "sem exp": assinar({"sub": id_usuario, "sid": sid}),
        "expirado": assinar(
            {"sub": id_usuario, "sid": sid, "exp": int(time.time()) - 60}
        ),
        "sub não numérico": assinar({"sub": "abc", "sid": sid, "exp": validade}),
        "sem sub": assinar({"sid": sid, "exp": validade}),
        "sem sid": assinar({"sub": id_usuario, "exp": validade}),
        "sid em texto": assinar({"sub": id_usuario, "sid": str(sid), "exp": validade}),
        "sid inexistente": assinar(
            {"sub": id_usuario, "sid": 2147483647, "exp": validade}
        ),
        "sid gigante": assinar({"sub": id_usuario, "sid": 2**40, "exp": validade}),
        "sub gigante": assinar({"sub": str(2**40), "sid": sid, "exp": validade}),
    }


TOKENS_FORJADOS = [
    "sem cabeçalho",
    "texto qualquer",
    "sem a palavra Bearer",
    "um caractere trocado",
    "assinatura cortada",
    "chave errada",
    "alg none",
    "sem exp",
    "expirado",
    "sub não numérico",
    "sem sub",
    "sem sid",
    "sid em texto",
    "sid inexistente",
    "sid gigante",
    "sub gigante",
]
