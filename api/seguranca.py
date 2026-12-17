import datetime
import hashlib
import secrets

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from api.config import JWT_ALGORITMO, JWT_EXPIRA_EM_MINUTOS, JWT_SECRET
from api.limite import vagas_hash

ph = PasswordHasher()
MAIOR_ID = 2147483647


def gerar_hash(senha):

    with vagas_hash:
        return ph.hash(senha)


def verificar_senha(senha, senha_hash):

    try:
        with vagas_hash:
            ph.verify(senha_hash, senha)
        return True
    except (VerifyMismatchError, InvalidHashError):
        return False


def criar_token(id_usuario, id_sessao):
    payload = {
        "sub": str(id_usuario),
        "sid": id_sessao,
        "exp": datetime.datetime.now(datetime.UTC)
        + datetime.timedelta(minutes=JWT_EXPIRA_EM_MINUTOS),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITMO)
    return token


def ler_token(token: str) -> tuple[int, int] | None:

    try:
        token_decodificado = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITMO],
            options={"require": ["exp", "sub", "sid"]},
        )
        id_usuario = int(token_decodificado["sub"])
        id_sessao = token_decodificado["sid"]
    except (jwt.InvalidTokenError, ValueError, KeyError):
        return None
    if type(id_sessao) is not int:
        return None
    if not (0 < id_usuario <= MAIOR_ID and 0 < id_sessao <= MAIOR_ID):
        return None
    return id_usuario, id_sessao


def novo_token_renovacao():
    return secrets.token_urlsafe(32)


def hash_token_renovacao(token):
    return hashlib.sha256(token.encode()).hexdigest()
