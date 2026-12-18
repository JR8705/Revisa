import os
import re

from dotenv import load_dotenv

load_dotenv()
NOME_API = "Revisa API"
VERSAO_API = "0.1.0"
JWT_SECRET = os.getenv("JWT_SECRET")
JWT_ALGORITMO = "HS256"
JWT_EXPIRA_EM_MINUTOS = 15
SESSAO_DIAS_SEM_USO = 30
SESSAO_DIAS_MAXIMO = 90
SESSOES_POR_USUARIO = 10
if not JWT_SECRET:
    raise RuntimeError("ERRO! Está faltando a variável JWT_SECRET. Configure no .env.")

if len(JWT_SECRET) < 32:
    raise RuntimeError(
        "ERRO! O segredo deve ter pelo menos 32 caracteres. Configure no .env."
    )

LIMITE_LOGIN_EMAIL = 5
LIMITE_LOGIN_IP = 20
JANELA_LOGIN = 15 * 60
LIMITE_CADASTRO_IP = 5
JANELA_CADASTRO = 60 * 60
LIMITE_RENOVACAO_IP = 20
JANELA_RENOVACAO = 15 * 60
LIMITE_EXCLUSAO_CONTA = 5
JANELA_EXCLUSAO = 15 * 60

PAGINA_PADRAO = 50
PAGINA_MAXIMA = 100
DESLOCAMENTO_MAXIMO = 10_000

MINIMO_USUARIOS_COMUNIDADE = 5
MESES_COMUNIDADE = 24
DIAS_CONTA_COMUNIDADE = 30
CATEGORIAS_SEM_COMPARACAO = (28, 29)

PROXIES_CONFIAVEIS = int(os.getenv("PROXIES_CONFIAVEIS", "0"))
if PROXIES_CONFIAVEIS < 0:
    raise RuntimeError("ERRO! PROXIES_CONFIAVEIS não pode ser negativo.")


def ler_origens_cors(valor: str) -> tuple[str, ...]:
    origens = tuple(o.strip() for o in valor.split(",") if o.strip())
    for origem in origens:
        if not re.fullmatch(r"https?://[a-z0-9.-]+(:[0-9]{1,5})?", origem):
            raise RuntimeError(
                f"ERRO! Origem inválida em CORS_ORIGENS: {origem!r}. "
                "Use esquema://host[:porta], em minúsculas e sem barra no fim."
            )
    return origens


CORS_ORIGENS = ler_origens_cors(os.getenv("CORS_ORIGENS", ""))
