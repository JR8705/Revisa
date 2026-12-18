import re
from pathlib import Path

import pytest

from api.main import app

TIPOS = Path(__file__).resolve().parent.parent / "app" / "src" / "api" / "tipos.ts"
TIPO_TS = {
    "string": "string",
    "integer": "number",
    "number": "number",
    "boolean": "boolean",
}


def tipos_do_app():
    texto = TIPOS.read_text(encoding="utf-8")
    return {
        nome: dict(re.findall(r"^\s+(\w+): (\w+);$", corpo, re.M))
        for nome, corpo in re.findall(r"export type (\w+) = \{(.*?)\};", texto, re.S)
    }


def campos_da_api(nome):
    esquema = app.openapi()["components"]["schemas"][nome]
    return {
        campo: TIPO_TS[definicao["type"]]
        for campo, definicao in esquema["properties"].items()
    }


def test_arquivo_tem_os_tipos_esperados():
    assert set(tipos_do_app()) == {
        "UsuarioCriar",
        "LoginEntrada",
        "RenovacaoEntrada",
        "TokenResposta",
        "UsuarioResposta",
    }


@pytest.mark.parametrize("nome", sorted(tipos_do_app()))
def test_tipo_do_app_igual_ao_da_api(nome):
    assert tipos_do_app()[nome] == campos_da_api(nome)
