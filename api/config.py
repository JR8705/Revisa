import os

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

MINIMO_USUARIOS_COMUNIDADE = 5
MESES_COMUNIDADE = 24
DIAS_CONTA_COMUNIDADE = 30
CATEGORIAS_SEM_COMPARACAO = (28, 29)

PROXIES_CONFIAVEIS = int(os.getenv("PROXIES_CONFIAVEIS", "0"))
if PROXIES_CONFIAVEIS < 0:
    raise RuntimeError("ERRO! PROXIES_CONFIAVEIS não pode ser negativo.")
