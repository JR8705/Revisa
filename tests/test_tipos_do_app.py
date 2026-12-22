import re
from pathlib import Path

import pytest

from api.enums import (
    GrupoItemEnum,
    SeveridadeAlertaEnum,
    StatusOrcamentoEnum,
    TipoAlertaEnum,
    TipoCombustivelEnum,
    TipoItemEnum,
)
from api.main import app
from api.schemas import ItemOrcamentoCriar, OficinaCriar

TIPOS = Path(__file__).resolve().parent.parent / "app" / "src" / "api" / "tipos.ts"
TIPO_TS = {
    "string": "string",
    "integer": "number",
    "number": "number",
    "boolean": "boolean",
    "null": "null",
}
ENUMS = {
    "TipoCombustivelEnum": ("TipoCombustivel", TipoCombustivelEnum),
    "StatusOrcamentoEnum": ("StatusOrcamento", StatusOrcamentoEnum),
    "TipoItemEnum": ("TipoItem", TipoItemEnum),
    "TipoAlertaEnum": ("TipoAlerta", TipoAlertaEnum),
    "SeveridadeAlertaEnum": ("Severidade", SeveridadeAlertaEnum),
    "GrupoItemEnum": ("GrupoItem", GrupoItemEnum),
}
LIMITES = TIPOS.parent.parent / "dados" / "limites.ts"


def tipos_do_app():
    texto = TIPOS.read_text(encoding="utf-8")
    return {
        nome: {
            campo: (opcional == "?", frozenset(t.strip() for t in tipo.split("|")))
            for campo, opcional, tipo in re.findall(
                r"^\s+(\w+)(\??): ([^;]+);$", corpo, re.M
            )
        }
        for nome, corpo in re.findall(r"export type (\w+) = \{(.*?)\};", texto, re.S)
    }


def uniao_do_app(nome):
    texto = TIPOS.read_text(encoding="utf-8")
    corpo = re.search(rf"export type {nome} =\s*([^;{{]+);", texto).group(1)
    return {v.strip().strip("'") for v in corpo.split("|") if v.strip()}


def tipo_ts(definicao):
    if "$ref" in definicao:
        nome = definicao["$ref"].rsplit("/", 1)[1]
        return {ENUMS[nome][0] if nome in ENUMS else nome}
    if "anyOf" in definicao:
        return set().union(*(tipo_ts(opcao) for opcao in definicao["anyOf"]))
    if definicao.get("type") == "array":
        (item,) = tipo_ts(definicao["items"])
        return {f"{item}[]"}
    if "enum" in definicao:
        valores = set(definicao["enum"])
        assert valores < {membro.value for membro in StatusOrcamentoEnum}
        return {"StatusOrcamento"}
    return {TIPO_TS[definicao["type"]]}


def campos_da_api(nome):
    esquema = app.openapi()["components"]["schemas"][nome]
    obrigatorios = set(esquema.get("required", []))
    return {
        campo: (campo not in obrigatorios, frozenset(tipo_ts(definicao)))
        for campo, definicao in esquema["properties"].items()
    }


def test_arquivo_tem_os_tipos_esperados():
    assert set(tipos_do_app()) == {
        "UsuarioCriar",
        "LoginEntrada",
        "RenovacaoEntrada",
        "TokenResposta",
        "UsuarioResposta",
        "VeiculoCriar",
        "VeiculoAtualizar",
        "VeiculoResposta",
        "OficinaCriar",
        "OficinaResposta",
        "CategoriaResposta",
        "OrcamentoCriar",
        "OrcamentoAtualizar",
        "OrcamentoResposta",
        "OrcamentoResumoResposta",
        "OrcamentoDetalheResposta",
        "ItemOrcamentoCriar",
        "ItemOrcamentoAtualizar",
        "ItemOrcamentoResposta",
        "AlertaResposta",
        "ReferenciaComunidade",
        "ReferenciaMercado",
        "ComparacaoItemResposta",
    }


@pytest.mark.parametrize("nome", sorted(tipos_do_app()))
def test_tipo_do_app_igual_ao_da_api(nome):
    assert tipos_do_app()[nome] == campos_da_api(nome)


@pytest.mark.parametrize("nome_api", sorted(ENUMS))
def test_enum_do_app_igual_ao_da_api(nome_api):
    nome_app, enum = ENUMS[nome_api]
    assert uniao_do_app(nome_app) == {membro.value for membro in enum}


def limites_do_app():
    texto = LIMITES.read_text(encoding="utf-8")
    corpo = re.search(r"export const LIMITES = \{(.*?)\};", texto, re.S).group(1)
    padrao = re.search(r"export const PADRAO_TELEFONE = /(.+)/;", texto).group(1)
    return {
        nome: int(valor) for nome, valor in re.findall(r"(\w+): (\d+),", corpo)
    }, padrao


def restricoes(esquema, campo):
    definicao = app.openapi()["components"]["schemas"][esquema]["properties"][campo]
    for opcao in definicao.get("anyOf", [definicao]):
        if opcao.get("type") != "null":
            return opcao
    raise AssertionError(campo)


def test_limites_do_app_iguais_aos_da_api():
    limites, _ = limites_do_app()
    ano = restricoes("VeiculoCriar", "ano_fabricacao")
    ano_modelo = restricoes("VeiculoCriar", "ano_modelo")
    assert (ano_modelo["minimum"], ano_modelo["maximum"]) == (
        ano["minimum"],
        ano["maximum"],
    )
    assert limites == {
        "marca": restricoes("VeiculoCriar", "marca")["maxLength"],
        "modelo": restricoes("VeiculoCriar", "modelo")["maxLength"],
        "motor": restricoes("VeiculoCriar", "motor")["maxLength"],
        "placa": restricoes("VeiculoCriar", "placa")["maxLength"],
        "anoMinimo": ano["minimum"],
        "anoMaximo": ano["maximum"],
        "kmMaximo": restricoes("VeiculoCriar", "km_atual")["maximum"],
        "nomeOficina": restricoes("OficinaCriar", "nome")["maxLength"],
        "cidade": restricoes("OficinaCriar", "cidade")["maxLength"],
        "telefoneMinimo": restricoes("OficinaCriar", "telefone")["minLength"],
        "telefone": restricoes("OficinaCriar", "telefone")["maxLength"],
        "descricao": restricoes("ItemOrcamentoCriar", "descricao")["maxLength"],
        "digitosValor": 10,
        "casasValor": 2,
    }


@pytest.mark.parametrize("campo", ["quantidade", "valor_unitario"])
def test_digitos_dos_valores_iguais_aos_da_api(campo):
    limites, _ = limites_do_app()
    metadados = ItemOrcamentoCriar.model_fields[campo].metadata
    for chave, atributo in (
        ("digitosValor", "max_digits"),
        ("casasValor", "decimal_places"),
    ):
        assert limites[chave] in {getattr(m, atributo, None) for m in metadados}
    assert restricoes("OrcamentoCriar", "km")["maximum"] == limites["kmMaximo"]


def test_padrao_do_telefone_igual_ao_da_api():
    _, padrao = limites_do_app()
    metadados = OficinaCriar.model_fields["telefone"].metadata
    assert padrao in {getattr(m, "pattern", None) for m in metadados}
